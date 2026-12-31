"""User-provided timed text, kept verbatim in its immutable delivery package."""
import hashlib
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_BYTES = 256 * 1024


class SubtitleFile(BaseModel):
    model_config = ConfigDict(extra='forbid')
    format: Literal['srt', 'vtt']
    content: str = Field(min_length=1, max_length=MAX_BYTES)

    @model_validator(mode='after')
    def real_timed_text(self):
        if len(self.content.encode('utf-8')) > MAX_BYTES or '\x00' in self.content:
            raise ValueError('字幕仅支持不超过 256 KiB 的 UTF-8 文本')
        text = self.content.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
        if self.format == 'vtt' and not re.match(r'^WEBVTT(?:[ \t].*)?\n', text):
            raise ValueError('VTT 缺少 WEBVTT 文件头')
        if self.format == 'srt':
            stamp = r'\d{2,}:[0-5]\d:[0-5]\d,\d{3}'
        else:
            stamp = r'(?:\d{2,}:)?[0-5]\d:[0-5]\d\.\d{3}'
        cue = re.compile(rf'^({stamp})[ \t]+-->[ \t]+({stamp})(?:[ \t]+[^\n]*)?$', re.M)
        matches = list(cue.finditer(text))
        if not matches or len(matches) != text.count('-->'):
            raise ValueError('字幕必须含有效时间轴；不会从正文自动生成时间信息')
        def seconds(value):
            parts = [float(v) for v in value.replace(',', '.').split(':')]
            return sum(v * 60 ** i for i, v in enumerate(reversed(parts)))
        for match in matches:
            if seconds(match[1]) >= seconds(match[2]):
                raise ValueError('字幕结束时间必须晚于开始时间')
            following = text[match.end():].lstrip('\n').split('\n\n', 1)[0]
            if not following.strip():
                raise ValueError('字幕时间段缺少正文')
        return self


def subtitle_evidence(subtitle: SubtitleFile, output_id: int):
    data = subtitle.content.encode('utf-8')
    return {**subtitle.model_dump(), 'fingerprint': 'sha256:' + hashlib.sha256(data).hexdigest(),
            'outputRevisionId': output_id, 'byteLength': len(data), 'source': 'user_provided_file',
            'timingVerifiedAgainstMedia': False}
