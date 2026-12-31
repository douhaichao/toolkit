"""Only owner of model-stage wallet effects; providers never charge the wallet."""

import json
import secrets
from datetime import datetime, timedelta
from sqlmodel import select
from app.core import wallet, oss_billing
from app.core.db import (
    WalletTransaction,
    VideoInsightQuote as Quote,
    VideoInsightStage as Stage,
)
from app.tools.ai_proxy import pricing
from . import repository as repo, config, artifacts
from .models import ProviderResult
from .depth import profile
from .selection import stage_plan, selected_outputs, validate_bundle_selection, CLOUD_BUDGET


def retry_reuse(user_id, job_id, source):
    job=repo.load_job(job_id)
    if job['user_id'] != user_id:
        raise ValueError('重试任务不存在')
    same = lambda value:{k:v for k,v in value.items() if k != '_quote_id'}
    if (source.get('task_kind') != 'cloud_insight' or job['status'] not in ('failed','partial_success')
            or same(json.loads(job['source_json'])) != same(source)):
        raise ValueError('重试输入已变化，请按新任务重新报价')
    stages=[name for name in stage_plan(source) if job.get(name+'_status')=='success']
    media_valid=bool(job.get('media_url') and job.get('duration_ms') and job.get('expires_at') and job['expires_at']>datetime.utcnow())
    return stages,media_valid


def create_quote(user_id, source, kind="model", *, retry_job_id=None):
    task_kind = source.get("task_kind", "full_prompt_legacy")
    selected = profile(source.get("analysis_depth", "standard"))
    if task_kind == "cloud_insight":
        selected.update(CLOUD_BUDGET)
    artifact_bundle = None
    if kind == "model" and task_kind == "full_prompt":
        artifact_bundle = artifacts.load_completed_bundle(
            user_id, source.get("artifact_session_id", "")
        )
        if artifact_bundle["purpose"] != "official_full":
            raise ValueError("artifact_session_wrong_purpose")
        if artifact_bundle["analysis_depth"] != selected["analysis_depth"]:
            raise ValueError("artifact_depth_mismatch")
        validate_bundle_selection(source, artifact_bundle)
    stages = []
    reused, media_reused = retry_reuse(user_id,retry_job_id,source) if retry_job_id is not None else ([],False)
    if kind == "model":
        table = pricing.price_table()
        stage_names = stage_plan(source, artifact_bundle["audio_state"] if artifact_bundle else None)
        for stage in stage_names:
            if stage in reused:
                continue
            model = selected.get(stage + "_model", config.value(stage + "_model"))
            key = "asr-transcribe" if stage == "asr" else model
            entry = table.get(key)
            if not entry:
                raise ValueError("模型尚未配置价格")
            price = float(entry["price"])
            if stage == "asr":
                max_seconds = (
                    artifact_bundle["duration_ms"] / 1000
                    if artifact_bundle
                    else config.value("max_seconds")
                )
                units = max_seconds / 3600
            else:
                units = selected[stage + "_ktokens"]
            hold = max(0.10, pricing.yuan_ceil(units * price))
            stages.append(
                {
                    "stage": stage,
                    "model": model,
                    "unit_price": price,
                    "unit": entry["unit"],
                    "hold": hold,
                    "max_cost": hold,
                }
            )
    max_attachment = (
        oss_billing.price_per_use() if source.get("source_kind") == "link" and not media_reused else 0
    )
    budget = (
        {"max_seconds": config.value("max_seconds")}
        if task_kind == "transcript"
        else {
            "max_frames": min(
                selected["max_frames"], config.value("visual_max_frames")
            ),
            "ocr_frames": min(selected["ocr_frames"], config.value("ocr_frames")),
            "visual_max_edge": selected["visual_max_edge"],
            "ocr_max_edge": selected["ocr_max_edge"],
            "visual_max_tokens": selected["visual_max_tokens"],
            "analysis_max_tokens": selected["analysis_max_tokens"],
            "analysis_depth": selected["analysis_depth"],
        }
    )
    data = {
        "task_kind": task_kind,
        "result_kind": task_kind if task_kind in ("transcript", "cloud_insight") else "full_prompt",
        "requested_outputs": selected_outputs(source),
        "planned_stages": [row["stage"] for row in stages],
        "analysis_depth": selected["analysis_depth"],
        "analysis_depth_label": selected["label"],
        "stages": stages,
        "max_total": round(sum(x["hold"] for x in stages), 2),
        "attachment_max": max_attachment,
        "attachment_notice": "已上传文件不重复收取上传费；链接准备另按附件额度计费，上限 ¥"
        + str(max_attachment),
        "budget": budget,
    }
    if task_kind == "cloud_insight":
        data["budget"] = dict(CLOUD_BUDGET)
    if retry_job_id is not None:
        data['retry_job_id']=retry_job_id
        data['reused_stages']=reused
    if artifact_bundle:
        data["artifact"] = {
            "session_hash": repo.fingerprint(artifact_bundle["session_id"]),
            "manifest_fingerprint": artifact_bundle["manifest_fingerprint"],
            "duration_ms": artifact_bundle["duration_ms"],
            "frame_count": len(artifact_bundle["visual_frames"]),
            "audio_state": artifact_bundle["audio_state"],
            "total_bytes": artifact_bundle["total_bytes"],
        }
    q = Quote(
        quote_id=secrets.token_hex(16),
        user_id=user_id,
        kind=kind,
        task_kind=task_kind,
        fingerprint=repo.fingerprint(source),
        snapshot_json=repo.dump(data),
        expires_at=datetime.utcnow() + timedelta(minutes=10),
    )
    with repo.get_session() as s:
        s.add(q)
        s.commit()
        s.refresh(q)
    return repo.wire({**data, "quote_id": q.quote_id, "expires_at": q.expires_at})


def validate_quote(user_id, quote_id, source, kind="model", *, retry_job_id=None):
    with repo.get_session() as s:
        q = s.get(Quote, quote_id)
    if (
        not q
        or q.user_id != user_id
        or q.kind != kind
        or q.task_kind != source.get("task_kind", "full_prompt_legacy")
        or q.expires_at <= datetime.utcnow()
        or q.fingerprint != repo.fingerprint(source)
    ):
        raise ValueError("报价已失效或输入已变更，请重新报价")
    snapshot = json.loads(q.snapshot_json)
    if snapshot.get('retry_job_id') is not None:
        if snapshot['retry_job_id'] != retry_job_id:
            raise ValueError('重试报价只能用于对应任务')
        reused, media_reused=retry_reuse(user_id,retry_job_id,source)
        if reused != snapshot.get('reused_stages') or (source.get('source_kind')=='link' and snapshot.get('attachment_max')==0 and not media_reused):
            raise ValueError('任务状态或素材已变化，请重新报价')
    if source.get("task_kind") == "full_prompt":
        bundle = artifacts.load_completed_bundle(
            user_id, source.get("artifact_session_id", "")
        )
        validate_bundle_selection(source, bundle)
        expected = snapshot.get("artifact") or {}
        if (
            expected.get("session_hash") != repo.fingerprint(bundle["session_id"])
            or expected.get("manifest_fingerprint")
            != bundle["manifest_fingerprint"]
        ):
            raise ValueError("素材会话与报价不一致，请重新报价")
    return snapshot


def stage_snapshot(job, stage):
    source = json.loads(job["source_json"])
    with repo.get_session() as s:
        q = s.get(Quote, source["_quote_id"])
    if not q:
        raise ValueError("报价快照缺失")
    snapshot = json.loads(q.snapshot_json)
    return next(x for x in snapshot["stages"] if x["stage"] == stage)


def start_stage(job_id, attempt_no, stage):
    with repo.locked(f"stage:{job_id}:{attempt_no}:{stage}"), repo.get_session() as s:
        job = repo.load_job(job_id)
        row = s.exec(
            select(Stage).where(
                Stage.job_id == job_id,
                Stage.attempt_no == attempt_no,
                Stage.stage == stage,
            )
        ).first()
        if row:
            return row.id
        snap = stage_snapshot(job, stage)
        ref = f"vi:{job_id}:{attempt_no}:{stage}"
        existing = s.exec(
            select(WalletTransaction).where(
                WalletTransaction.user_id == job["user_id"],
                WalletTransaction.task_ref == ref,
            )
        ).first()
        txn = existing or wallet.pre_consume(
            s,
            job["user_id"],
            biz="video-insight",
            model=snap["model"],
            title="视频理解 · " + stage,
            amount=snap["hold"],
            task_ref=ref,
            channel=json.loads(job["source_json"]).get("origin_client", "web"),
        )
        row = Stage(
            job_id=job_id,
            attempt_no=attempt_no,
            stage=stage,
            wallet_txn_id=txn.id,
            status="running",
            model=snap["model"],
        )
        s.add(row)
        s.commit()
        s.refresh(row)
        return row.id


def save_provider_task(stage_id, task_id):
    with repo.get_session() as s:
        row = s.get(Stage, stage_id)
        row.provider_task_id = task_id
        s.add(row)
        s.commit()


def finish_stage(stage_id, *, result: ProviderResult):
    with repo.locked(f"stage-id:{stage_id}"), repo.get_session() as s:
        row = s.get(Stage, stage_id)
        if row.status == "success":
            return
        if row.status == "failed":
            raise ValueError("阶段已失败")
        snap = stage_snapshot(repo.load_job(row.job_id), row.stage)
        usage = result.usage or {}
        if row.stage == "asr":
            # DashScope async Fun-ASR reports usage.duration in seconds.
            seconds = usage.get("duration_seconds", usage.get('duration'))
            cost = (
                float(seconds) / 3600 * snap["unit_price"]
                if seconds is not None
                else snap["hold"]
            )
        else:
            tokens = usage.get("total_tokens")
            cost = (
                float(tokens) / 1000 * snap["unit_price"]
                if tokens is not None
                else snap["hold"]
            )
        minimum = 0 if row.stage == 'asr' and result.payload.get('no_speech') and cost == 0 else 0.01
        row.cost = min(snap["hold"], max(minimum, pricing.yuan_ceil(cost)))
        row.result_json = repo.dump(result.payload)
        row.usage_json = repo.dump(usage)
        # Persist validated result before settlement, so recovery can finish without another model call.
        row.status = "validated"
        s.add(row)
        s.commit()
        wallet.settle(s, row.wallet_txn_id, final_cost=row.cost)
        row.status = "success"
        row.finished_at = datetime.utcnow()
        s.add(row)
        s.commit()


def fail_stage(stage_id, *, error_code):
    with repo.locked(f"stage-id:{stage_id}"), repo.get_session() as s:
        row = s.get(Stage, stage_id)
        if not row or row.status in ("success", "failed"):
            return
        if row.status == "validated":
            wallet.settle(s, row.wallet_txn_id, final_cost=row.cost)
            row.status = "success"
        else:
            wallet.refund(s, row.wallet_txn_id, reason=error_code[:180])
            row.status = "failed"
            row.error = error_code[:250]
        row.finished_at = datetime.utcnow()
        s.add(row)
        s.commit()


def total_cost(job_id):
    with repo.get_session() as s:
        rows = s.exec(
            select(Stage).where(Stage.job_id == job_id, Stage.status == "success")
        ).all()
        return round(sum(r.cost for r in rows), 2)
