import asyncio
import logging
from app.tools.ai_proxy import provider_service as provider
from app.tools.media_evidence import sample_representative_frames
from .models import ProviderResult


log = logging.getLogger("uvicorn.error.video_insight")


def _merge_usage(total, extra):
    for key, value in (extra or {}).items():
        if isinstance(value, (int, float)) and isinstance(total.get(key, 0), (int, float)):
            total[key] = total.get(key, 0) + value
        elif isinstance(value, dict):
            child = total.setdefault(key, {})
            if isinstance(child, dict):
                _merge_usage(child, value)
        elif key not in total:
            total[key] = value


async def _collect_ocr_with_retry(call, frames, *, timestamps, duration_ms, model, max_tokens):
    usage = {}
    for attempt in range(2):
        try:
            result = await asyncio.to_thread(
                call, frames, model=model, max_tokens=max_tokens
            )
        except provider.ProviderError as exc:
            _merge_usage(usage, exc.usage)
            if attempt == 0 and exc.code == "invalid_json":
                log.warning(
                    "event=ocr_invalid_json_retry model=%s attempt=%s",
                    model,
                    attempt + 1,
                )
                continue
            raise
        _merge_usage(usage, result.usage)
        combined = ProviderResult(
            result.payload, usage, result.model, result.provider_task_id
        )
        return _normalize_ocr_result(
            combined, timestamps=timestamps, duration_ms=duration_ms
        )
    raise RuntimeError("unreachable")


def normalize_transcript(payload: dict, *, duration_ms: int) -> dict:
    segments = []
    evidence = []
    for sentence in payload.get("sentences", []):
        text = str(sentence.get("text") or "").strip()
        if not text:
            continue
        start, end = sentence.get("begin_time"), sentence.get("end_time")
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start < end <= duration_ms + 500
        ):
            raise ValueError("invalid_asr_time")
        sid = f"a{len(segments) + 1}"
        segments.append(
            {
                "segment_id": sid,
                "start_ms": start,
                "end_ms": end,
                "text": text,
                "speaker_id": sentence.get("speaker_id"),
                "character_id": None,
                "attribution": "unknown",
                "source": "asr",
                "precision": "approximate",
                "confidence": sentence.get("confidence"),
            }
        )
        evidence.append(
            {
                "evidence_id": sid,
                "source": "asr",
                "start_ms": start,
                "end_ms": end,
                "text": text,
                "precision": "approximate",
            }
        )
    if not segments and str(payload.get("text") or "").strip():
        raise ValueError("asr_timestamps_missing")
    return {
        "segments": segments,
        "evidence": evidence,
        "text": "".join(s["text"] for s in segments),
        "duration_ms": duration_ms,
        "no_speech": not segments,
        "audio_cues": [],
    }


async def collect_asr(media: dict) -> ProviderResult:
    result = await asyncio.to_thread(
        provider.transcribe,
        media["media_url"],
        model=media.get("asr_model", "fun-asr"),
        provider_task_id=media.get("provider_task_id"),
        on_provider_task=media.get("on_provider_task"),
    )
    return ProviderResult(
        normalize_transcript(result.payload, duration_ms=media["duration_ms"]),
        result.usage,
        result.model,
        result.provider_task_id,
    )


async def collect_ocr(media: dict, *, budget: dict) -> ProviderResult:
    frames = await asyncio.to_thread(
        sample_representative_frames,
        media["local_path"],
        duration_ms=media["duration_ms"],
        count=budget.get("ocr_frames", 4),
        max_edge=budget.get("ocr_max_edge", 1280),
    )
    return await _collect_ocr_with_retry(
        provider.ocr_frames,
        frames,
        timestamps=[frame.timestamp_ms for frame in frames],
        duration_ms=media["duration_ms"],
        model=budget.get("ocr_model", "qwen-vl-ocr"),
        max_tokens=budget.get("ocr_max_tokens", 2000),
    )


def _normalize_ocr_result(result: ProviderResult, *, timestamps, duration_ms):
    actual = set(timestamps)
    rows = result.payload.get("frames")
    if (
        not isinstance(rows, list)
        or len(rows) != len(timestamps)
        or any(
            not isinstance(row, dict) or not isinstance(row.get("text"), str)
            for row in rows
        )
        or {row.get("timestamp_ms") for row in rows} != actual
    ):
        raise ValueError("invalid_ocr_response")
    rows = sorted(rows, key=lambda row: row["timestamp_ms"])
    segments = []
    for row in rows:
        timestamp = row.get("timestamp_ms")
        if timestamp not in actual:
            raise ValueError("invented_ocr_timestamp")
        text = str(row.get("text") or "").strip()
        if not text:
            continue
        if segments and segments[-1]["text"] == text:
            segments[-1]["end_ms"] = min(timestamp + 1, duration_ms + 500)
            continue
        segments.append(
            {
                "segment_id": f"o{len(segments) + 1}",
                "start_ms": timestamp,
                "end_ms": timestamp + 1,
                "text": text,
                "source": "ocr",
                "precision": "approximate",
                "confidence": None,
            }
        )
    evidence = [
        {
            "evidence_id": s["segment_id"],
            **{k: s[k] for k in ("start_ms", "end_ms", "text", "source", "precision")},
        }
        for s in segments
    ]
    return ProviderResult(
        {"segments": segments, "evidence": evidence, "no_text": not segments},
        result.usage,
        result.model,
        result.provider_task_id,
    )


async def collect_ocr_artifacts(bundle: dict, *, budget: dict) -> ProviderResult:
    frames = bundle["visual_frames"][: budget.get("ocr_frames", 4)]
    return await _collect_ocr_with_retry(
        provider.ocr_frame_urls,
        frames,
        timestamps=[frame["timestamp_ms"] for frame in frames],
        duration_ms=bundle["duration_ms"],
        model=budget.get("ocr_model", "qwen-vl-ocr"),
        max_tokens=budget.get("ocr_max_tokens", 2000),
    )
