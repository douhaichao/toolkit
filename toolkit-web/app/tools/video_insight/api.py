"""Account scoped HTTP boundary. Model execution never runs inside a request."""

import json
import logging
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from app.core.auth import get_current_user
from app.core.db import User
from app.core import billing as membership
from app.core.billing import BillingError
from app.core.sk_usage import is_banned
from . import repository as repo, billing, config, artifacts
from .artifact_models import ArtifactSessionCreateIn, ArtifactSessionCompleteIn
from .media import validate_source
from .requests import SourceIn, CreateIn, PrepareIn, source_payload
from .uploads import UploadCreateIn
from .selection import validate_bundle_selection

router = APIRouter(prefix="/api/video-insights", tags=["video-insights"])
log = logging.getLogger("uvicorn.error.video_insight")


def log_event(event: str, user_id: int, **facts):
    suffix = " ".join(f"{key}={value}" for key, value in facts.items())
    log.info("event=%s user_id=%s%s", event, user_id, f" {suffix}" if suffix else "")


def validate_task_source(user_id: int, source: dict):
    task_kind = source.get("task_kind")
    if task_kind == "full_prompt_legacy" and not config.value(
        "legacy_server_full_enabled"
    ):
        raise HTTPException(
            426,
            "旧版服务器完整视频分析已关闭，请升级 Desktop 后在本机预处理",
        )
    if task_kind != "full_prompt":
        return None
    try:
        bundle = artifacts.load_completed_bundle(
            user_id, source.get("artifact_session_id", "")
        )
    except LookupError as exc:
        raise HTTPException(404, "Desktop 素材会话不存在") from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if bundle["purpose"] != "official_full":
        raise HTTPException(409, "该素材会话不能创建官方完整任务")
    if bundle["analysis_depth"] != source.get("analysis_depth", "standard"):
        raise HTTPException(409, "分析力度与本地素材不一致，请重新预处理")
    try:
        validate_bundle_selection(source, bundle)
    except ValueError as exc:
        raise HTTPException(409, "功能选择与本地素材不一致，请重新预处理") from exc
    return bundle


def guard_user(user, mode="official"):
    with repo.get_session() as s:
        if not user.is_admin and (
            is_banned(s, user.id) or not membership.has_all_vip(s, user.id)
        ):
            raise HTTPException(403, "视频理解需要有效会员且账号可用")
    caps = config.capabilities()
    if mode == "official" and not caps["official_enabled"]:
        raise HTTPException(503, caps["official_reason"])
    if mode == "media" and not caps["media_preparation_enabled"]:
        raise HTTPException(503, "媒体准备暂未开放")


@router.get("/capabilities")
def capabilities(user: User = Depends(get_current_user)):
    result = config.capabilities()
    log_event("capabilities_read", user.id, official=result["official_enabled"])
    return result


@router.post("/quotes")
def quote(body: SourceIn, user: User = Depends(get_current_user), retry_job_id: int | None = None):
    guard_user(user)
    source = source_payload(body)
    validate_task_source(user.id, source)
    if source.get("task_kind") != "full_prompt":
        validate_source(user, source)
    try:
        result = billing.create_quote(user.id, source, retry_job_id=retry_job_id)
        log_event("quote_created", user.id, task_kind=source.get("task_kind"))
        return result
    except LookupError as e:
        raise HTTPException(404, '重试任务不存在') from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


def _create(body, user, job_id=None):
    guard_user(user)
    source = source_payload(body)
    validate_task_source(user.id, source)
    previous = repo.find_request(user.id, body.request_id)
    if previous:
        old = json.loads(previous["source_json"])
        old.pop("_quote_id", None)
        if old != source or (job_id is not None and previous["job_id"] != job_id):
            raise HTTPException(409, "请求标识已用于不同输入")
        result = repo.get_owned_job(user.id, previous["job_id"])
        log_event("job_reused", user.id, job_id=result["id"], status=result["status"])
        return {"id": result["id"], "status": result["status"]}
    if source.get("task_kind") != "full_prompt":
        validate_source(user, source)
    try:
        snapshot = billing.validate_quote(user.id, body.quote_id, source, retry_job_id=job_id)
        if user.balance + user.commission_balance < snapshot.get(
            "max_total", 0
        ) + snapshot.get("attachment_max", 0):
            raise HTTPException(402, "余额不足，请充值后重试")
        source["_quote_id"] = body.quote_id
        if job_id is None:
            job_id = repo.create_job(user.id, body.request_id, source)
        else:
            repo.begin_attempt(user.id, job_id, body.request_id, source)
    except LookupError as e:
        raise HTTPException(404, "任务不存在") from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    except BillingError as e:
        raise HTTPException(e.code, e.message) from e
    log_event("job_created", user.id, job_id=job_id, status="pending")
    return {"id": job_id, "status": "pending"}


@router.post("/jobs")
def create(body: CreateIn, user: User = Depends(get_current_user)):
    return _create(body, user)


@router.get("/jobs")
def list_jobs(
    limit: int = Query(30, ge=1, le=100),
    task_kind: Literal["transcript", "full_prompt", "full_prompt_legacy", "cloud_insight"] | None = Query(
        None
    ),
    user: User = Depends(get_current_user),
):
    rows = repo.list_owned_jobs(user.id, limit, task_kind)
    log_event("jobs_listed", user.id, count=len(rows))
    return {"rows": rows}


@router.get("/jobs/{job_id}")
def detail(job_id: int, user: User = Depends(get_current_user)):
    result = repo.get_owned_job(user.id, job_id)
    if result is None:
        raise HTTPException(404, "任务不存在")
    log_event("job_read", user.id, job_id=job_id, status=result["status"])
    return result


@router.post("/jobs/{job_id}/retry")
def retry(job_id: int, body: CreateIn, user: User = Depends(get_current_user)):
    if repo.get_owned_job(user.id, job_id) is None:
        raise HTTPException(404, "任务不存在")
    return _create(body, user, job_id)


@router.post("/media-quotes")
def media_quote(body: SourceIn, user: User = Depends(get_current_user)):
    guard_user(user)
    source = source_payload(body)
    if source.get('task_kind') == 'cloud_insight':
        raise HTTPException(422, '云端视频理解无需单独媒体准备，请直接获取任务报价')
    validate_source(user, source)
    result = billing.create_quote(user.id, source, "media")
    log_event("media_quote_created", user.id, source_kind=source.get("source_kind"))
    return result


@router.post("/media-preparations")
def prepare(body: PrepareIn, user: User = Depends(get_current_user)):
    from .media_preparation import create_preparation

    guard_user(user)
    source = source_payload(body)
    if source.get('task_kind') == 'cloud_insight':
        raise HTTPException(422, '云端视频理解无需单独媒体准备，请直接创建任务')
    validate_source(user, source)
    try:
        result = create_preparation(user.id, body.request_id, source, body.media_quote_id)
        log_event("media_preparation_created", user.id, preparation_id=result["id"])
        return result
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


@router.get("/media-preparations/{preparation_id}")
def preparation_detail(preparation_id: int, user: User = Depends(get_current_user)):
    from .media_preparation import get_preparation

    result = get_preparation(user.id, preparation_id)
    if result is None:
        raise HTTPException(404, "媒体准备不存在")
    return result


@router.post("/uploads")
def create_upload(body: UploadCreateIn, user: User = Depends(get_current_user)):
    from app.core.oss import OSSNotConfigured
    from .uploads import create_upload as issue_upload

    guard_user(user, "media")
    try:
        return issue_upload(user.id, body)
    except OSSNotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/uploads/{file_id}/complete")
def complete_upload(file_id: str, user: User = Depends(get_current_user)):
    from app.core.oss import OSSNotConfigured
    from .uploads import complete_upload as finish_upload

    guard_user(user, "media")
    try:
        return finish_upload(user.id, file_id)
    except LookupError as exc:
        raise HTTPException(404, "上传记录不存在") from exc
    except OSSNotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/artifact-sessions")
def create_artifact_session(
    body: ArtifactSessionCreateIn, user: User = Depends(get_current_user)
):
    from app.core.oss import OSSNotConfigured

    guard_user(user, "media")
    try:
        return artifacts.create_artifact_session(user.id, body)
    except OSSNotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/artifact-sessions/{session_id}/complete")
def complete_artifact_session(
    session_id: str,
    body: ArtifactSessionCompleteIn,
    user: User = Depends(get_current_user),
):
    from app.core.oss import OSSNotConfigured

    guard_user(user, "media")
    try:
        return artifacts.complete_artifact_session(user.id, session_id)
    except LookupError as exc:
        raise HTTPException(404, "Desktop 素材会话不存在") from exc
    except OSSNotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/artifact-sessions/{session_id}/asr-source")
def artifact_asr_source(session_id: str, user: User = Depends(get_current_user)):
    from app.core.oss import OSSNotConfigured

    guard_user(user, "media")
    try:
        return artifacts.cyok_asr_source(user.id, session_id)
    except LookupError as exc:
        raise HTTPException(404, "Desktop 素材会话不存在") from exc
    except OSSNotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/artifact-sessions/{session_id}/cancel")
def cancel_artifact_session(session_id: str, user: User = Depends(get_current_user)):
    from app.core.oss import OSSNotConfigured

    guard_user(user, "media")
    try:
        return artifacts.cancel_artifact_session(user.id, session_id)
    except LookupError as exc:
        raise HTTPException(404, "Desktop 素材会话不存在") from exc
    except OSSNotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
