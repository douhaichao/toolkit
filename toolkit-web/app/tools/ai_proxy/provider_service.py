"""Bounded, unbilled DashScope calls. Caller owns validation and settlement."""
from __future__ import annotations
from app.core.secret_guard import model_url, safe_json

import base64
import json
import logging
import time
from urllib.parse import urlparse
import httpx
from app.core import settings_store as store
from app.core.config import settings
from app.tools.video_insight.models import ProviderResult, TimedFrame

COMPAT_BASE = 'https://dashscope.aliyuncs.com/compatible-mode/v1'
DASHSCOPE_BASE = 'https://dashscope.aliyuncs.com/api/v1'
TIMEOUT = 120.0
ASR_TIMEOUT = 600.0
log = logging.getLogger('uvicorn.error.video_insight')


class ProviderError(RuntimeError):
    def __init__(self, code, *, provider_task_id=None, usage=None):
        self.code = code
        self.provider_task_id = provider_task_id
        self.usage = usage or {}
        super().__init__(code)


def official_key():
    if not store.feature_enabled("proxy_enabled"):
        raise ProviderError("not_configured")
    key = store.get_str('builtin_dashscope_key', settings.builtin_dashscope_key)
    if not key:
        raise ProviderError('not_configured')
    return key


def _request(method, url, **kwargs):
    try:
        response = getattr(httpx, method)(model_url(url), timeout=TIMEOUT, **kwargs)
        data = safe_json(response)
    except httpx.TimeoutException:
        raise ProviderError('timeout') from None
    except Exception:
        raise ProviderError('transport_error') from None
    if response.status_code in (401,403):
        raise ProviderError('authentication')
    if response.status_code >= 400:
        code = str(data.get('code') or (data.get('error') or {}).get('code') or '') if isinstance(data,dict) else ''
        safe = {'InvalidParameter.UnsupportedInput':'unsupported_input','InvalidParameter.UnsupportedFormat':'unsupported_input','InvalidParameter.DownloadError':'media_read_failed'}
        raise ProviderError(safe.get(code,'provider_http_error'))
    if not isinstance(data,dict):
        raise ProviderError('invalid_response')
    return data


def _message_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [item.get("text", "") for item in content if isinstance(item, dict)]
        return "".join(part for part in parts if isinstance(part, str))
    raise ValueError()


def _json_object(content):
    raw = _message_text(content).strip()
    if not raw or len(raw) > 200000:
        raise ValueError()
    if raw.startswith("```"):
        lines = raw.splitlines()
        raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()
    # Parse only the outer object. Searching every '{' can mistake one frame for
    # the entire report when the provider omits the final root brace.
    if raw.startswith("[") or "{" not in raw:
        raise ValueError()
    candidate = raw[raw.index("{"):]
    try:
        payload, _ = json.JSONDecoder().raw_decode(candidate)
        return payload
    except ValueError:
        pass
    stack, quoted, escaped = [], False, False
    for character in candidate:
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
        elif character == '"':
            quoted = True
        elif character in "{[":
            stack.append("}" if character == "{" else "]")
        elif character in "}]":
            if not stack or stack.pop() != character:
                raise ValueError()
    # Repair only missing closing containers after a complete object/array.
    # Never invent string contents, values, fields, commas or nested observations.
    if quoted or not stack or candidate.rstrip()[-1:] not in ("}", "]"):
        raise ValueError()
    payload = json.loads(candidate.rstrip() + "".join(reversed(stack)))
    log.info("event=model_json_closers_repaired count=%s", len(stack))
    return payload


def _chat(content, *, prompt, model, json_mode=True, max_tokens=12000, enable_thinking=None):
    if type(max_tokens) is not int or not 1 <= max_tokens <= 12000:
        raise ProviderError("invalid_output_budget")
    body={
        'model':model, 'temperature':0.2, 'max_tokens':max_tokens,
        'messages':[{'role':'system','content':prompt}, {'role':'user','content':content}]}
    if enable_thinking is not None:
        body['enable_thinking'] = enable_thinking
    if json_mode:
        body['response_format']={'type':'json_object'}
    else:
        body['messages']=[{'role':'user','content':content+[{'type':'text','text':prompt}]}]
    data = _request('post', COMPAT_BASE+'/chat/completions', headers={'Authorization':'Bearer '+official_key()}, json=body)
    choice = None
    try:
        choice=data['choices'][0]
        if choice.get('finish_reason') == 'length':
            raise ProviderError('output_truncated', usage=data.get('usage'))
        payload=_json_object(choice['message']['content'])
    except (KeyError,IndexError,TypeError,ValueError):
        raw_content = (choice.get('message') or {}).get('content') if isinstance(choice, dict) else None
        try:
            content_chars = len(_message_text(raw_content))
        except (TypeError, ValueError):
            content_chars = 0
        finish_reason = choice.get('finish_reason') if isinstance(choice, dict) else None
        log.warning(
            'event=model_json_invalid model=%s finish_reason=%s content_type=%s content_chars=%s',
            model,
            finish_reason if isinstance(finish_reason, str) else 'missing',
            type(raw_content).__name__,
            content_chars,
        )
        raise ProviderError('invalid_json', usage=data.get('usage')) from None
    return ProviderResult(payload, data.get('usage') or {}, model)


def _chat_text(content, *, prompt, model, max_tokens=12000):
    if type(max_tokens) is not int or not 1 <= max_tokens <= 12000:
        raise ProviderError("invalid_output_budget")
    data = _request(
        'post',
        COMPAT_BASE + '/chat/completions',
        headers={'Authorization': 'Bearer ' + official_key()},
        json={
            'model': model,
            'temperature': 0.0,
            'max_tokens': max_tokens,
            'messages': [
                {
                    'role': 'user',
                    'content': content + [{'type': 'text', 'text': prompt}],
                }
            ],
        },
    )
    try:
        choice = data['choices'][0]
        if choice.get('finish_reason') == 'length':
            raise ProviderError('output_truncated', usage=data.get('usage'))
        text = _message_text(choice['message']['content']).strip()
    except (KeyError, IndexError, TypeError, ValueError):
        raise ProviderError('invalid_response', usage=data.get('usage')) from None
    return ProviderResult({'text': text}, data.get('usage') or {}, model)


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


OCR_TEXT_PROMPT = (
    'Transcribe only visible text verbatim. Preserve reading order. '
    'If there is no visible text, return exactly <NO_TEXT>. '
    'Do not add descriptions, explanations, Markdown, timestamps, or confidence.'
)


def _ocr_each(frames, *, image_content, timestamp, model, max_tokens):
    if not frames or len(frames) > 18:
        raise ProviderError('frame_budget_exceeded')
    rows, usage = [], {}
    per_frame_max_tokens = max(1, max_tokens // len(frames))
    for frame in frames:
        result = _chat_text(
            [image_content(frame)],
            prompt=OCR_TEXT_PROMPT,
            model=model,
            max_tokens=per_frame_max_tokens,
        )
        _merge_usage(usage, result.usage)
        text = result.payload['text']
        if text.upper() == '<NO_TEXT>':
            text = ''
        rows.append({'timestamp_ms': timestamp(frame), 'text': text})
    return ProviderResult({'frames': rows}, usage, model)


def understand_video(media_url: str, *, prompt: str, model: str, max_tokens=12000, fps=0.1, max_pixels=None, enable_thinking=None):
    if not isinstance(fps, (int, float)) or not 0.1 <= fps <= 1:
        raise ProviderError("invalid_video_sampling")
    video = {'type':'video_url','video_url':{'url':media_url},'fps':fps}
    if max_pixels is not None:
        if type(max_pixels) is not int or not 65536 <= max_pixels <= 1048576:
            raise ProviderError('invalid_video_sampling')
        video['max_pixels'] = max_pixels
    return _chat([video],prompt=prompt,model=model,max_tokens=max_tokens,enable_thinking=enable_thinking)


def _frame_content(frames):
    if not frames or len(frames)>18:
        raise ProviderError('frame_budget_exceeded')
    content=[]
    for frame in frames:
        if len(frame.jpeg)>2000000:
            raise ProviderError('frame_too_large')
        content.extend([{'type':'text','text':f'timestamp_ms={frame.timestamp_ms}'},
                        {'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(frame.jpeg).decode('ascii')}}])
    return content


def _frame_url_content(frames):
    if not frames or len(frames) > 18:
        raise ProviderError("frame_budget_exceeded")
    content = []
    for frame in frames:
        timestamp = frame.get("timestamp_ms")
        image_url = str(frame.get("image_url") or "")
        parsed = urlparse(image_url)
        if type(timestamp) is not int or timestamp < 0 or parsed.scheme != "https":
            raise ProviderError("unsupported_input")
        content.extend(
            [
                {"type": "text", "text": f"timestamp_ms={timestamp}"},
                {"type": "image_url", "image_url": {"url": image_url}},
            ]
        )
    return content


def understand_frames(frames: list[TimedFrame], *, prompt: str, model: str, max_tokens=12000):
    return _chat(_frame_content(frames),prompt=prompt,model=model,max_tokens=max_tokens)


def understand_frame_urls(frames: list[dict], *, prompt: str, model: str, max_tokens=12000):
    return _chat(
        _frame_url_content(frames), prompt=prompt, model=model, max_tokens=max_tokens
    )


def ocr_frames(frames: list[TimedFrame], *, model: str, max_tokens=12000):
    return _ocr_each(
        frames,
        image_content=lambda frame: {
            'type': 'image_url',
            'image_url': {
                'url': 'data:image/jpeg;base64,'
                + base64.b64encode(frame.jpeg).decode('ascii')
            },
        },
        timestamp=lambda frame: frame.timestamp_ms,
        model=model,
        max_tokens=max_tokens,
    )


def ocr_frame_urls(frames: list[dict], *, model: str, max_tokens=12000):
    validated = _frame_url_content(frames)
    images = iter(item for item in validated if item['type'] == 'image_url')
    image_by_id = {id(frame): next(images) for frame in frames}
    return _ocr_each(
        frames,
        image_content=lambda frame: image_by_id[id(frame)],
        timestamp=lambda frame: frame['timestamp_ms'],
        model=model,
        max_tokens=max_tokens,
    )


def fuse_report(payload: dict, *, prompt: str, model: str, max_tokens=12000):
    content=json.dumps(payload,ensure_ascii=False)
    if len(content)>100000:
        raise ProviderError('input_too_large')
    return _chat(content,prompt=prompt,model=model,max_tokens=max_tokens)


def _asr_failure_code(output):
    # Classify documented codes only; provider messages can contain signed media URLs.
    codes = {
        'FILE_DOWNLOAD_FAILED': 'media_read_failed',
        'InvalidFile.DownloadFailed': 'media_read_failed',
        'FILE_CHECK_FAILED': 'unsupported_input',
        'InvalidParameter.UnsupportedFormat': 'unsupported_input',
        'SUCCESS_WITH_NO_VALID_FRAGMENT': 'no_speech',
        'ASR_RESPONSE_HAVE_NO_WORDS': 'no_speech',
    }
    records = [output] + [r for r in output.get('results') or [] if isinstance(r, dict)]
    for record in records:
        code = codes.get(str(record.get('code') or ''))
        if code:
            return code
    return 'asr_failed'


def transcribe(media_url: str, *, model: str, hints=None, provider_task_id=None, on_provider_task=None):
    headers={'Authorization':'Bearer '+official_key()}
    task_id=provider_task_id
    if not task_id:
        body={'model':model,'input':{'file_urls':[media_url]}}
        if hints:
            body['parameters']={'language_hints':hints}
        submitted=_request('post',DASHSCOPE_BASE+'/services/audio/asr/transcription',headers={**headers,'X-DashScope-Async':'enable'},json=body)
        task_id=(submitted.get('output') or {}).get('task_id')
        if not task_id:
            raise ProviderError('invalid_response')
        if on_provider_task:
            try:
                on_provider_task(task_id)
            except Exception:
                raise ProviderError('task_persistence_failed',provider_task_id=task_id) from None
    deadline=time.monotonic()+ASR_TIMEOUT
    try:
        while time.monotonic()<deadline:
            data=_request('get',DASHSCOPE_BASE+'/tasks/'+task_id,headers=headers)
            out=data.get('output') or {}
            status=out.get('task_status')
            if status=='SUCCEEDED':
                if not out.get('results'):
                    raise ProviderError('missing_transcript')
                sentences=[]
                texts=[]
                duration_ms=0
                for result in out.get('results') or []:
                    if not isinstance(result, dict):
                        raise ProviderError('invalid_response')
                    if result.get('subtask_status') in ('FAILED', 'CANCELED') or result.get('code'):
                        raise ProviderError(_asr_failure_code({'results': [result]}), usage=data.get('usage'))
                    url=result.get('transcription_url','')
                    parsed=urlparse(url)
                    # Provider result URLs are public OSS objects; never forward API credentials.
                    if parsed.scheme!='https' or not (parsed.hostname or '').endswith('.aliyuncs.com'):
                        raise ProviderError('invalid_transcription_url')
                    transcript=_request('get',url)
                    duration_ms=max(duration_ms,int((transcript.get('properties') or {}).get('original_duration_in_milliseconds') or 0))
                    for track in transcript.get('transcripts') or []:
                        sentences.extend(track.get('sentences') or [])
                        texts.append(track.get('text') or '')
                return ProviderResult({'sentences':sentences,'text':''.join(texts),'duration_ms':duration_ms},data.get('usage') or {},model,task_id)
            if status not in ('PENDING','RUNNING'):
                raise ProviderError(_asr_failure_code(out), usage=data.get('usage'))
            time.sleep(3)
        raise ProviderError('timeout')
    except ProviderError as exc:
        exc.provider_task_id=task_id
        raise
