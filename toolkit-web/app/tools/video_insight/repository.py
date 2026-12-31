"""Short lived DB sessions; all externally visible reads are owner scoped."""

import hashlib
import json
import threading
from contextlib import contextmanager
from datetime import datetime
from sqlalchemy import update, text
from sqlmodel import select
from app.core.i18n import translate
from app.core.db import (
    get_session,
    VideoInsightJob as Job,
    VideoInsightAttempt as Attempt,
    VideoInsightStage as Stage,
)
from .selection import stage_plan, selected_outputs, output_states

_locks = {}
_guard = threading.Lock()


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint(value):
    return hashlib.sha256(dump(value).encode()).hexdigest()


def wire(value):
    if isinstance(value, datetime):
        return value.isoformat() + "Z"
    if isinstance(value, dict):
        return {key: wire(item) for key, item in value.items()}
    if isinstance(value, list):
        return [wire(item) for item in value]
    return value


@contextmanager
def locked(name, timeout=10):
    """Named MySQL locks survive wallet's internal commits; SQLite locks support unit tests."""
    with _guard:
        local = _locks.setdefault(name, threading.RLock())
    with local, get_session() as session:
        bind = session.get_bind()
        if bind.dialect.name != "mysql":
            yield
            return
        with bind.connect() as connection:
            lock_name = "vi:" + hashlib.sha256(name.encode()).hexdigest()[:50]
            if (
                connection.execute(
                    text("SELECT GET_LOCK(:name, :timeout)"),
                    {"name": lock_name, "timeout": max(0, int(timeout))},
                ).scalar()
                != 1
            ):
                raise ValueError("operation_busy")
            try:
                yield connection
            finally:
                connection.execute(
                    text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name}
                )


def create_job(user_id: int, request_id: str, source: dict) -> int:
    with locked(f"user:{user_id}"), get_session() as s:
        old = s.exec(
            select(Attempt).where(
                Attempt.user_id == user_id, Attempt.request_id == request_id
            )
        ).first()
        if old:
            if old.source_json != dump(source):
                raise ValueError("request_conflict")
            return old.job_id
        job = Job(
            user_id=user_id,
            request_id=request_id,
            task_kind=source.get("task_kind", "full_prompt_legacy"),
            source_json=dump(source),
            visual_status=(
                "skipped" if source.get("task_kind") == "transcript" else "pending"
            ),
            ocr_status=(
                "skipped"
                if source.get("task_kind") == "transcript"
                or not source.get("with_ocr", True)
                else "pending"
            ),
            analysis_status=(
                "skipped" if source.get("task_kind") == "transcript" else "pending"
            ),
        )
        if source.get("requested_outputs") is not None:
            planned = stage_plan(source)
            for stage in ("visual", "asr", "ocr", "analysis"):
                setattr(job, stage + "_status", "pending" if stage in planned else "skipped")
        s.add(job)
        s.flush()
        if source.get("task_kind") == "full_prompt":
            from .artifacts import consume_artifact_session

            consume_artifact_session(
                s, user_id, source.get("artifact_session_id", ""), job.id
            )
        s.add(
            Attempt(
                job_id=job.id,
                user_id=user_id,
                attempt_no=1,
                request_id=request_id,
                source_json=dump(source),
            )
        )
        s.commit()
        s.refresh(job)
        return job.id


def begin_attempt(user_id: int, job_id: int, request_id: str, source: dict) -> int:
    with locked(f"user:{user_id}"), get_session() as s:
        old = s.exec(
            select(Attempt).where(
                Attempt.user_id == user_id, Attempt.request_id == request_id
            )
        ).first()
        if old:
            if old.job_id != job_id or old.source_json != dump(source):
                raise ValueError("request_conflict")
            return old.attempt_no
        job = s.get(Job, job_id)
        if not job or job.user_id != user_id:
            raise LookupError("not_found")
        if job.status not in ("failed", "partial_success"):
            raise ValueError("retry_failed_only")
        old_source = json.loads(job.source_json)
        comparable = lambda value: {key:item for key,item in value.items() if key != '_quote_id'}
        preserve = {}
        same_cloud_source = source.get('task_kind') == 'cloud_insight' and comparable(old_source) == comparable(source)
        if same_cloud_source:
            for stage, column in [('visual','analysis_json'),('asr','transcript_json')]:
                if getattr(job, stage+'_status') == 'success':
                    preserve[stage+'_status'] = 'success'
                    preserve[column] = getattr(job,column)
        elif source.get('task_kind') == 'cloud_insight':
            job.media_url = ''
            job.duration_ms = 0
            job.expires_at = None
            job.title = ''
        job.attempt_no += 1
        job.task_kind = source.get("task_kind", "full_prompt_legacy")
        job.source_json = dump(source)
        job.status = "pending"
        job.error = ""
        job.updated_at = datetime.utcnow()
        for field in ("visual_json", "transcript_json", "ocr_json", "analysis_json"):
            setattr(job, field, "{}")
        is_transcript = job.task_kind == "transcript"
        job.visual_status = "skipped" if is_transcript else "pending"
        job.asr_status = "pending"
        job.analysis_status = "skipped" if is_transcript else "pending"
        job.ocr_status = (
            "skipped"
            if is_transcript or not source.get("with_ocr", True)
            else "pending"
        )
        if source.get("requested_outputs") is not None:
            planned = stage_plan(source)
            for stage in ("visual", "asr", "ocr", "analysis"):
                setattr(job, stage + "_status", "pending" if stage in planned else "skipped")
        for field, value in preserve.items():
            setattr(job, field, value)
        s.add(job)
        if source.get("task_kind") == "full_prompt":
            from .artifacts import consume_artifact_session

            consume_artifact_session(
                s, user_id, source.get("artifact_session_id", ""), job.id
            )
        s.add(
            Attempt(
                job_id=job.id,
                user_id=user_id,
                attempt_no=job.attempt_no,
                request_id=request_id,
                source_json=dump(source),
            )
        )
        s.commit()
        return job.attempt_no


def claim_job(job_id: int) -> bool:
    with get_session() as s:
        result = s.execute(
            update(Job)
            .where(Job.id == job_id, Job.status == "pending")
            .values(status="understanding", updated_at=datetime.utcnow())
        )
        s.commit()
        return result.rowcount == 1


def update_job(job_id: int, **fields):
    fields["updated_at"] = datetime.utcnow()
    with get_session() as s:
        s.execute(update(Job).where(Job.id == job_id).values(**fields))
        s.commit()


def load_job(job_id: int) -> dict:
    with get_session() as s:
        job = s.get(Job, job_id)
        if not job:
            raise LookupError("not_found")
        return job.model_dump()


def find_request(user_id: int, request_id: str):
    with get_session() as s:
        a = s.exec(
            select(Attempt).where(
                Attempt.user_id == user_id, Attempt.request_id == request_id
            )
        ).first()
        return a.model_dump() if a else None


def get_owned_job(user_id: int, job_id: int) -> dict | None:
    with get_session() as s:
        job = s.get(Job, job_id)
        if not job or job.user_id != user_id:
            return None
        result = job.model_dump()
        result["error"] = translate(result["error"])
        source = json.loads(result.pop("source_json"))
        source.pop("_quote_id", None)
        result.update(
            task_kind=job.task_kind,
            result_kind=(
                job.task_kind if job.task_kind in ("transcript", "cloud_insight") else "full_prompt"
            ),
            schema_version=1 if job.task_kind in ("transcript", "cloud_insight") else 2,
            legacy_full_report=job.task_kind == "full_prompt_legacy",
            preprocess_origin=("desktop" if job.task_kind == "full_prompt" else "provider" if job.task_kind == "cloud_insight" else "server"),
            execution_mode="official",
            report_scope="account",
            origin_client=source.get("origin_client", "web"),
            source=source,
            requested_outputs=selected_outputs(source),
            output_statuses=output_states(source, result),
        )
        for field, public in (
            ("visual_json", "visual_evidence"),
            ("transcript_json", "transcript"),
            ("ocr_json", "ocr"),
            ("analysis_json", "analysis"),
        ):
            result[public] = json.loads(result.pop(field))
        stages = s.exec(
            select(Stage).where(Stage.job_id == job_id).order_by(Stage.id)
        ).all()
        attempts = s.exec(
            select(Attempt).where(Attempt.job_id == job_id).order_by(Attempt.attempt_no)
        ).all()
        result["attempts"] = [
            {
                "attempt_no": a.attempt_no,
                "created_at": a.created_at,
                "stages": [
                    {
                        "stage": x.stage,
                        "status": x.status,
                        "cost": x.cost,
                        "error": translate(x.error),
                        "result": json.loads(x.result_json),
                        "model": x.model,
                        "usage": json.loads(x.usage_json),
                    }
                    for x in stages
                    if x.attempt_no == a.attempt_no
                ],
            }
            for a in attempts
        ]
        if job.expires_at and job.expires_at <= datetime.utcnow():
            result["media_url"] = ""
        return wire(result)


def list_owned_jobs(user_id: int, limit: int = 30, task_kind: str | None = None):
    with get_session() as s:
        statement = select(Job.id).where(Job.user_id == user_id)
        if task_kind:
            statement = statement.where(Job.task_kind == task_kind)
        ids = s.exec(
            statement.order_by(Job.created_at.desc(), Job.id.desc()).limit(min(100, max(1, limit)))
        ).all()
    return [get_owned_job(user_id, job_id) for job_id in ids]
