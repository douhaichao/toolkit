"""Measured media facts; missing probes remain unknown, never requested settings."""
import hashlib
import json
import math
import os
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path


def _probe(path):
    try:
        result = subprocess.run(['ffprobe','-v','error','-protocol_whitelist','file,pipe',
                                 '-show_entries','format=duration,format_name:stream=codec_type,width,height,codec_name',
                                 '-of','json',str(path)], capture_output=True, timeout=8, check=True)
        if len(result.stdout) > 128 * 1024:
            return {}
        data = json.loads(result.stdout)
        video = next((s for s in data.get('streams',[]) if s.get('codec_type') == 'video'), {})
        facts = {k:video[k] for k in ('width','height') if isinstance(video.get(k),int) and video[k] > 0}
        duration = float(data.get('format',{}).get('duration',0))
        if math.isfinite(duration) and duration > 0:
            facts['durationSeconds'] = duration
        if video.get('codec_name'):
            facts['codec'] = video['codec_name']
        if data.get('format',{}).get('format_name'):
            facts['format'] = data['format']['format_name']
        return facts
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return {}


def inspect_bytes(data, kind, *, extension='', path=None):
    facts = {'fingerprint':'sha256:'+hashlib.sha256(data).hexdigest(), 'byteLength':len(data), 'trust':'server_bytes'}
    if kind == 'image':
        try:
            from PIL import Image
            with Image.open(BytesIO(data)) as image:
                image.verify()
                facts.update(width=image.width,height=image.height,format=image.format.lower())
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
    elif kind in ('video','audio'):
        if path is not None:
            facts.update(_probe(path))
        else:
            # Only owned bytes enter a private local temp file; never probe URLs.
            suffix='.'+extension if extension in {'mp4','mov','webm','m4v','mp3','wav','m4a','aac','flac','ogg'} else '.bin'
            name = None
            try:
                with tempfile.NamedTemporaryFile(suffix=suffix,delete=False) as stream:
                    name=stream.name;stream.write(data)
                facts.update(_probe(name))
            finally:
                if name:
                    try: os.unlink(name)
                    except OSError: pass
    return facts


def inspect_path(path, kind, fingerprint, size):
    facts = {'fingerprint':fingerprint,'byteLength':size,'trust':'server_bytes'}
    facts.update(_probe(Path(path)))
    return facts
