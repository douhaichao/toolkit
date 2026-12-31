"""Bounded, durable account worker. Browser lifetime has no bearing on execution."""

import asyncio
import json
import logging
import time
from datetime import datetime
from sqlmodel import select
from sqlalchemy import text
from app.core.db import (
    VideoInsightJob as Job,
    VideoInsightStage as Stage,
    VideoInsightQuote as Quote,
    VideoInsightMediaPreparation as Preparation,
    WalletTransaction,
    EphemeralMediaRef,
)
from app.core import wallet
from . import repository as repo, billing, media, config, artifacts
from .media_preparation import (
    prepare_source,
    run_preparation,
    recover_preparations,
    recover_attachment,
)
from .models import ProviderResult, normalize_transcript_result
from .visual import collect_visual, collect_visual_artifacts
from .evidence import collect_asr, collect_ocr, collect_ocr_artifacts
from .analysis import generate_report, generate_selected_report
from .remote_media import prepare_remote_source, RemoteMediaError
from .cloud_analysis import collect_cloud_insight
from .selection import stage_plan, selected_outputs, terminal_status, validate_bundle_selection

log = logging.getLogger("video_insight")
stage_log = logging.getLogger("uvicorn.error.video_insight")
_worker = None
_children = set()
WORKER_RETRY_SECONDS = 2


def prepared_reference(job):
    if not job.get("media_url"):
        return None
    with repo.get_session() as s:
        return s.exec(
            select(EphemeralMediaRef).where(
                EphemeralMediaRef.user_id == job["user_id"],
                EphemeralMediaRef.media_url == job["media_url"],
                EphemeralMediaRef.deleted == False,
                EphemeralMediaRef.expires_at > datetime.utcnow(),
                EphemeralMediaRef.duration_ms > 0,
            )
        ).first()


def job_budget(job):
    with repo.get_session() as s:
        q = s.get(Quote, json.loads(job["source_json"])["_quote_id"])
    data = json.loads(q.snapshot_json)
    return {
        **data["budget"],
        **{x["stage"] + "_model": x["model"] for x in data["stages"]},
    }


def error_code(exc, stage=None):
    if isinstance(exc, RemoteMediaError):
        return str(exc)[:250]
    code = getattr(exc, "code", "")
    messages = {
        'timeout': '模型响应超时，本阶段未完成；请查看已完成阶段后重试',
        'output_truncated': '模型输出被截断，未形成完整结果；请重试或先使用快速模式',
        'transport_error': '连接模型服务失败，请稍后重试',
        'authentication': '模型服务认证失败，请检查后台百炼配置',
        'not_configured': '未配置百炼服务，请检查后台设置',
        'provider_http_error': '模型服务拒绝本次请求，请检查模型配置或额度',
        'modified_upstream_evidence': '生成结果改写了原始证据，校验未通过',
        'shot_mismatch': '生成结果的分镜时间与画面证据不一致，校验未通过',
        'dialogue_outside_shot': '对白与镜头时间不匹配，未生成有效提示词',
        'dialogue_not_preserved': '生成结果遗漏原文对白，校验未通过',
        'wrong_prompt_language': '生成结果语言与所选语言不一致',
        'invalid_fusion_draft': '模型返回的提示词草稿不完整，请重试本阶段',
        'invalid_visual_draft': '模型返回的关键帧观察不完整，请重试本阶段',
        'visual_frame_count_mismatch': '模型返回的关键帧数量不完整，请重试本阶段',
        'invalid_cloud_result': '模型未返回所选功能的有效内容；已完成的对白仍可查看',
    }
    if code == 'invalid_json':
        target = {
            'visual': '分镜分析',
            'asr': '对白转写',
            'ocr': '画面文字',
            'analysis': '视频提示词与创作方案',
        }.get(stage, '本阶段')
        return f'{target}模型返回格式不完整，未生成有效结果；请重试本阶段'
    if code in messages:
        return messages[code]
    allowed = {
        "unsupported_input",
        "media_read_failed",
        "authentication_failed",
        "invalid_contract",
        "unknown_evidence",
        "provider_timeout",
        "invalid_response",
        "insufficient_balance",
    }
    return code if code in allowed else "阶段调用失败或结果无效，请查看证据后重试"


async def run_stage(job, name, callback):
    stage_id = billing.start_stage(job["id"], job["attempt_no"], name)
    with repo.get_session() as s:
        row = s.get(Stage, stage_id)
    if row.status == "success":
        return ProviderResult(
            json.loads(row.result_json),
            json.loads(row.usage_json),
            row.model,
            row.provider_task_id or None,
        )
    if row.status == "failed":
        raise ValueError("阶段已失败")
    started = time.monotonic()
    stage_log.info("event=stage_started job_id=%s stage=%s model=%s", job["id"], name, row.model)
    try:
        result = await callback(stage_id, row.provider_task_id)
        billing.finish_stage(stage_id, result=result)
        stage_log.info("event=stage_completed job_id=%s stage=%s elapsed_ms=%s",
                       job["id"], name, round((time.monotonic() - started) * 1000))
        return result
    except BaseException as exc:
        code = getattr(exc, "code", "")
        # Only internal classifications, never exception/provider text or media URLs.
        safe_code = code if isinstance(code, str) and code.isascii() and code.replace("_", "").isalnum() and len(code) <= 64 else "stage_error"
        stage_log.warning("event=stage_failed job_id=%s stage=%s code=%s elapsed_ms=%s",
                          job["id"], name, safe_code, round((time.monotonic() - started) * 1000))
        billing.fail_stage(stage_id, error_code=error_code(exc, stage=name))
        raise


async def run_full_prompt_artifact_job(job: dict, source: dict, budget: dict):
    bundle = artifacts.signed_bundle(job["user_id"], source["artifact_session_id"])
    repo.update_job(
        job["id"],
        duration_ms=bundle["duration_ms"],
        title="视频理解",
        media_url="",
    )

    async def evidence_stage(name):
        repo.update_job(job["id"], **{name + "_status": "running"})

        async def call(stage_id, task_id):
            if name == "visual":
                return await collect_visual_artifacts(
                    bundle, budget={**budget, "model": budget.get("visual_model")}
                )
            if name == "ocr":
                return await collect_ocr_artifacts(bundle, budget=budget)
            return await collect_asr(
                {
                    "media_url": bundle["asr_url"],
                    "duration_ms": bundle["duration_ms"],
                    "asr_model": budget.get("asr_model", "fun-asr"),
                    "provider_task_id": task_id or None,
                    "on_provider_task": lambda task: billing.save_provider_task(
                        stage_id, task
                    ),
                }
            )

        try:
            result = await run_stage(job, name, call)
            column = {
                "visual": "visual_json",
                "asr": "transcript_json",
                "ocr": "ocr_json",
            }[name]
            repo.update_job(
                job["id"],
                **{name + "_status": "success", column: repo.dump(result.payload)},
            )
            return result.payload
        except Exception as exc:
            repo.update_job(job["id"], **{name + "_status": "failed"})
            return exc

    names = ["visual"]
    if bundle.get("asr_url"):
        names.append("asr")
    else:
        repo.update_job(job["id"], asr_status="skipped")
    if source.get("with_ocr", True):
        names.append("ocr")
    results = await asyncio.gather(*(evidence_stage(name) for name in names))
    evidence = dict(zip(names, results))
    if isinstance(evidence["visual"], Exception):
        raise evidence["visual"]

    repo.update_job(job["id"], status="analyzing", analysis_status="running")

    async def analyze(stage_id, task_id):
        return await generate_report(
            {
                "visual": evidence["visual"],
                "asr": (
                    evidence.get("asr")
                    if isinstance(evidence.get("asr"), dict)
                    else {}
                ),
                "ocr": (
                    evidence.get("ocr")
                    if isinstance(evidence.get("ocr"), dict)
                    else {}
                ),
                "analysis_model": budget.get("analysis_model", "qwen-turbo"),
                "analysis_max_tokens": budget.get("analysis_max_tokens", 3500),
                "analysis_depth": budget.get("analysis_depth", "standard"),
                "limitations": [
                    name + " 证据不可用"
                    for name, item in evidence.items()
                    if isinstance(item, Exception)
                ],
            },
            analysis_goal=source.get("analysis_goal", "content_strategy"),
            prompt_language=source.get("prompt_language", "zh"),
            duration_ms=bundle["duration_ms"],
        )

    report = await run_stage(job, "analysis", analyze)
    repo.update_job(
        job["id"],
        status="success",
        analysis_status="success",
        analysis_json=repo.dump(report.payload),
        cost=billing.total_cost(job["id"]),
        error="",
    )


async def run_selected_job(job, source, budget):
    """Cloud uses the original URL; Desktop uses its verified derived bundle."""
    cloud = source.get('task_kind') == 'cloud_insight'
    if cloud:
        if job.get('media_url') and job.get('duration_ms') and job.get('expires_at') and job['expires_at'] > datetime.utcnow():
            prepared = {key:job[key] for key in ('media_url','duration_ms','expires_at','title')}
        else:
            prepared = await prepare_remote_source(job['user_id'], source, f"vi-job:{job['id']}:{job['attempt_no']}")
        bundle = None
    else:
        bundle = artifacts.signed_bundle(job['user_id'], source['artifact_session_id'])
        validate_bundle_selection(source, bundle)
        prepared = dict(duration_ms=bundle['duration_ms'], media_url='', title='视频理解')
    repo.update_job(job['id'], duration_ms=prepared['duration_ms'],
                    media_url=prepared.get('media_url',''), expires_at=prepared.get('expires_at'),
                    title=prepared.get('title','视频理解'))
    plan = stage_plan(source, bundle.get('audio_state') if bundle else None)
    selected = selected_outputs(source)
    for name in ('visual','asr','ocr','analysis'):
        if name not in plan:
            repo.update_job(job['id'], **{name+'_status':'skipped'})
    if bundle and bundle.get('audio_state') == 'no_audio' and 'transcript' in selected:
        # A silent video is a successful, free empty result; there is no ASR call.
        repo.update_job(job['id'],asr_status='success',transcript_json=repo.dump(
            normalize_transcript_result({'segments':[],'text':'','no_speech':True})))
    errors = []

    async def stage(name):
        column = {'visual':'analysis_json' if cloud else 'visual_json',
                  'asr':'transcript_json','ocr':'ocr_json','analysis':'analysis_json'}[name]
        current = repo.load_job(job['id'])
        if current.get(name+'_status') == 'success':
            return json.loads(current.get(column) or '{}')
        repo.update_job(job['id'], **{name+'_status':'running'})
        async def call(stage_id, task_id):
            if name == 'visual':
                if cloud:
                    return await collect_cloud_insight(prepared,source=source,budget=budget)
                return await collect_visual_artifacts(bundle,budget={**budget,'model':budget.get('visual_model')})
            if name == 'ocr':
                return await collect_ocr_artifacts(bundle,budget=budget)
            if name == 'analysis':
                return await generate_selected_report({**evidence,**budget},source=source,duration_ms=prepared['duration_ms'])
            asr_model=budget.get('asr_model','fun-asr')
            try:
                return await collect_asr(dict(media_url=prepared['media_url'] if cloud else bundle['asr_url'],
                    duration_ms=prepared['duration_ms'],asr_model=asr_model,provider_task_id=task_id or None,
                    on_provider_task=lambda task:billing.save_provider_task(stage_id,task)))
            except Exception as exc:
                if getattr(exc,'code','') != 'no_speech':
                    raise
                return ProviderResult({'segments':[],'text':'','no_speech':True},getattr(exc,'usage',None) or {'duration_seconds':0},asr_model,getattr(exc,'provider_task_id',None))
        try:
            result = await run_stage(job,name,call)
            payload = normalize_transcript_result(result.payload) if cloud and name=='asr' else result.payload
            repo.update_job(job['id'], **{name+'_status':'success',column:repo.dump(payload)})
            return result.payload
        except Exception as exc:
            repo.update_job(job['id'], **{name+'_status':'failed'})
            errors.append(error_code(exc, stage=name))
            return {}

    names = [name for name in plan if name != 'analysis']
    if cloud and 'asr' in names and 'visual' in names:
        # Reuse selected ASR as grounding for the single visual request. A VL
        # model cannot hear video audio; guessing relationships from frames is unsafe.
        speech = await stage('asr')
        prepared['transcript_text'] = speech.get('text') or speech.get('full_text') or ''
        evidence = {'asr':speech, 'visual':await stage('visual')}
    else:
        evidence = dict(zip(names, await asyncio.gather(*(stage(name) for name in names))))
    if 'analysis' in plan:
        if repo.load_job(job['id']).get('visual_status') == 'success':
            repo.update_job(job['id'],status='analyzing')
            await stage('analysis')
        else:
            repo.update_job(job['id'],analysis_status='skipped')
    status = terminal_status(source, repo.load_job(job['id']))
    repo.update_job(job['id'],status=status,error='；'.join(dict.fromkeys(errors))[:500],cost=billing.total_cost(job['id']))


async def run_job(job_id):
    if not repo.claim_job(job_id):
        return
    job = repo.load_job(job_id)
    source = json.loads(job["source_json"])
    prepared = None
    try:
        budget = job_budget(job)
        if source.get('requested_outputs') is not None:
            await run_selected_job(job, source, budget)
            return
        if source.get("task_kind") == "full_prompt":
            await run_full_prompt_artifact_job(job, source, budget)
            return
        checkpoint = prepared_reference(job)
        if checkpoint:
            prepared = await media.prepare_file(job["user_id"], checkpoint.file_id)
        else:
            prepared = await prepare_source(
                job["user_id"], source, f"vi-job:{job_id}:{job['attempt_no']}"
            )
        repo.update_job(
            job_id,
            media_url=prepared.get("media_url", ""),
            duration_ms=prepared["duration_ms"],
            expires_at=prepared.get("expires_at"),
            title=prepared.get("title", "视频理解"),
        )

        if source.get("task_kind") == "transcript":
            repo.update_job(job_id, asr_status="running")

            async def transcribe(stage_id, task_id):
                asr_model = budget.get("asr_model", "fun-asr")
                try:
                    return await collect_asr(
                        {
                            **prepared,
                            "asr_model": asr_model,
                            "provider_task_id": task_id or None,
                            "on_provider_task": lambda task: billing.save_provider_task(
                                stage_id, task
                            ),
                        }
                    )
                except Exception as exc:
                    if getattr(exc, "code", "") != "no_speech":
                        raise
                    return ProviderResult(
                        {"segments": [], "text": "", "no_speech": True},
                        getattr(exc,'usage',None) or {'duration_seconds':0},
                        asr_model,
                        getattr(exc, "provider_task_id", None),
                    )

            transcript = await run_stage(job, "asr", transcribe)
            transcript_payload = normalize_transcript_result(transcript.payload)
            repo.update_job(
                job_id,
                status="success",
                asr_status="success",
                transcript_json=repo.dump(transcript_payload),
                cost=billing.total_cost(job_id),
                error="",
            )
            return

        async def evidence_stage(name):
            repo.update_job(job_id, **{name + "_status": "running"})

            async def call(stage_id, task_id):
                if name == "visual":
                    return await collect_visual(
                        prepared, budget={**budget, "model": budget.get("visual_model")}
                    )
                if name == "ocr":
                    return await collect_ocr(prepared, budget=budget)
                return await collect_asr(
                    {
                        **prepared,
                        "asr_model": budget.get("asr_model", "fun-asr"),
                        "provider_task_id": task_id or None,
                        "on_provider_task": lambda task: billing.save_provider_task(
                            stage_id, task
                        ),
                    }
                )

            try:
                result = await run_stage(job, name, call)
                column = {
                    "visual": "visual_json",
                    "asr": "transcript_json",
                    "ocr": "ocr_json",
                }[name]
                repo.update_job(
                    job_id,
                    **{name + "_status": "success", column: repo.dump(result.payload)},
                )
                return result.payload
            except Exception as exc:
                repo.update_job(job_id, **{name + "_status": "failed"})
                return exc

        names = ["visual", "asr"] + (["ocr"] if source.get("with_ocr", True) else [])
        results = await asyncio.gather(*(evidence_stage(name) for name in names))
        evidence = dict(zip(names, results))
        if isinstance(evidence["visual"], Exception):
            raise evidence["visual"]
        repo.update_job(job_id, status="analyzing", analysis_status="running")

        async def analyze(stage_id, task_id):
            return await generate_report(
                {
                    "visual": evidence["visual"],
                    "asr": evidence.get("asr")
                    if isinstance(evidence.get("asr"), dict)
                    else {},
                    "ocr": evidence.get("ocr")
                    if isinstance(evidence.get("ocr"), dict)
                    else {},
                    "analysis_model": budget.get("analysis_model", "qwen-turbo"),
                    "analysis_max_tokens": budget.get("analysis_max_tokens", 3500),
                    "analysis_depth": budget.get("analysis_depth", "standard"),
                    "limitations": [
                        name + " 证据不可用"
                        for name, item in evidence.items()
                        if isinstance(item, Exception)
                    ],
                },
                analysis_goal=source.get("analysis_goal", "content_strategy"),
                prompt_language=source.get("prompt_language", "zh"),
                duration_ms=prepared["duration_ms"],
            )

        report = await run_stage(job, "analysis", analyze)
        repo.update_job(
            job_id,
            status="success",
            analysis_status="success",
            analysis_json=repo.dump(report.payload),
            cost=billing.total_cost(job_id),
            error="",
        )
    except BaseException as exc:
        current = repo.load_job(job_id)
        updates = {
            "status": "failed",
            "error": error_code(exc),
            "cost": billing.total_cost(job_id),
        }
        for key in ("visual_status", "asr_status", "ocr_status", "analysis_status"):
            if current[key] in ("pending", "running"):
                updates[key] = "failed" if current[key] == "running" else "skipped"
        if source.get('requested_outputs') is not None:
            updates['status'] = terminal_status(source,{**current,**updates})
        repo.update_job(job_id, **updates)
        if isinstance(exc, asyncio.CancelledError):
            raise
    finally:
        if prepared and prepared.get('local_path'):
            media.release_local_copy(prepared["local_path"])


async def recover_jobs():
    recover_preparations()
    with repo.get_session() as s:
        ids = s.exec(
            select(Job.id).where(Job.status.in_(["understanding", "analyzing"]))
        ).all()
    for job_id in ids:
        job = repo.load_job(job_id)
        source = json.loads(job['source_json'])
        if source["source_kind"] == "link":
            recover_attachment(
                job["user_id"],
                f"vi-job:{job_id}:{job['attempt_no']}",
                completed=(bool(job.get('media_url') and job.get('duration_ms')) if source.get('task_kind')=='cloud_insight' else prepared_reference(job) is not None),
            )
        unsafe = False
        with repo.get_session() as s:
            rows = s.exec(
                select(Stage).where(
                    Stage.job_id == job_id, Stage.attempt_no == job["attempt_no"]
                )
            ).all()
        for row in rows:
            if row.status == "validated":
                billing.fail_stage(
                    row.id, error_code="recovery"
                )  # finalizes the already validated result
            elif row.status == "running" and not (
                row.stage == "asr" and row.provider_task_id
            ):
                billing.fail_stage(row.id, error_code="调用中断，结果未知，未自动重发")
                unsafe = True
            elif row.status == "failed":
                unsafe = True
        # A crash can occur after the wallet commits but before its stage row exists.
        # These internal references must never be queried as provider task IDs.
        with repo.get_session() as s:
            holds = s.exec(
                select(WalletTransaction).where(
                    WalletTransaction.user_id == job["user_id"],
                    WalletTransaction.biz == "video-insight",
                    WalletTransaction.status == "pending",
                    WalletTransaction.task_ref.in_(
                        [
                            f"vi:{job_id}:{job['attempt_no']}:{name}"
                            for name in ("visual", "asr", "ocr", "analysis")
                        ]
                    ),
                )
            ).all()
            linked = {row.wallet_txn_id for row in rows}
            for hold in holds:
                if hold.id not in linked:
                    wallet.refund(s, hold.id, reason="阶段记录写入前中断，自动退回")
                    unsafe = True
        if unsafe:
            for row in rows:
                if row.status == "running":
                    billing.fail_stage(
                        row.id, error_code="任务中断，未完成阶段自动退回"
                    )
        if source.get('requested_outputs') is not None:
            # A restart can occur between stage settlement and the job update.
            # Restore saved results without issuing or billing another model call.
            with repo.get_session() as s:
                settled = s.exec(select(Stage).where(Stage.job_id==job_id,Stage.attempt_no==job['attempt_no'])).all()
            for row in settled:
                fields = {row.stage+'_status':row.status if row.status in ('success','failed') else 'pending'}
                if row.status == 'success':
                    column = {'visual':'analysis_json' if source.get('task_kind')=='cloud_insight' else 'visual_json',
                              'asr':'transcript_json','ocr':'ocr_json','analysis':'analysis_json'}[row.stage]
                    payload = json.loads(row.result_json)
                    if row.stage=='asr' and source.get('task_kind')=='cloud_insight':
                        payload=normalize_transcript_result(payload)
                    fields[column]=repo.dump(payload)
                repo.update_job(job_id,**fields)
        recovered_status = 'failed' if unsafe else 'pending'
        if unsafe and source.get('requested_outputs') is not None:
            recovered_status = terminal_status(source,repo.load_job(job_id))
        repo.update_job(
            job_id,
            status=recovered_status,
            error="调用中断，请重新报价后重试；已完成阶段费用保留" if unsafe else "",
            cost=billing.total_cost(job_id),
        )


async def worker_loop():
    # Only the primary instance starts this worker. Named DB lock prevents accidental duplicate primaries.
    while True:
        try:
            with repo.locked("worker-leader", timeout=0) as leader:
                await recover_jobs()
                maintenance_at = 0
                while True:
                    if leader is not None:
                        leader.execute(
                            text("SELECT 1")
                        )  # Detect lost connection/leadership; never silently reconnect.
                    if asyncio.get_running_loop().time() >= maintenance_at:
                        from .operations import (
                            cleanup_media,
                            cleanup_reports,
                            cleanup_artifacts,
                        )

                        try:
                            await asyncio.to_thread(cleanup_media)
                            await asyncio.to_thread(cleanup_reports)
                            await asyncio.to_thread(cleanup_artifacts)
                        except Exception:
                            log.warning("视频理解保留期清理失败，稍后重试")
                        maintenance_at = asyncio.get_running_loop().time() + 60
                    limit = min(4, config.value("worker_concurrency"))
                    with repo.get_session() as s:
                        jobs = s.exec(
                            select(Job.id)
                            .where(Job.status == "pending")
                            .order_by(Job.id)
                            .limit(limit)
                        ).all()
                        preps = s.exec(
                            select(Preparation.id)
                            .where(Preparation.status == "pending")
                            .order_by(Preparation.id)
                            .limit(limit)
                        ).all()
                    for kind, item in [("job", x) for x in jobs] + [
                        ("prep", x) for x in preps
                    ]:
                        if len(_children) >= limit:
                            break
                        # Mark active keys before scheduling so an in-flight pending row cannot be scheduled twice.
                        key = (kind, item)
                        if any(getattr(t, "vi_key", None) == key for t in _children):
                            continue
                        task = asyncio.create_task(
                            run_job(item) if kind == "job" else run_preparation(item)
                        )
                        task.vi_key = key
                        _children.add(task)
                        task.add_done_callback(_children.discard)
                    await asyncio.sleep(2)
        except asyncio.CancelledError:
            raise
        except ValueError as exc:
            if str(exc) != "operation_busy":
                log.exception("video insight worker failed; retrying")
        except Exception:
            log.exception("video insight worker failed; retrying")
        await asyncio.sleep(WORKER_RETRY_SECONDS)


async def start_worker():
    global _worker
    if _worker is None or _worker.done():
        _worker = asyncio.create_task(worker_loop())


async def stop_worker():
    global _worker
    if _worker:
        _worker.cancel()
        await asyncio.gather(_worker, return_exceptions=True)
    children = list(_children)
    for task in children:
        task.cancel()
    if children:
        await asyncio.gather(*children, return_exceptions=True)
    _worker = None
