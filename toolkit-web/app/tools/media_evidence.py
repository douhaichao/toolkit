"""Shared bounded sampling with presentation timestamps from decoded frames."""
import io
import re
import shutil
import subprocess
import time
from app.tools.video_insight.models import TimedFrame


def representative_timestamps(
    duration_ms: int, *, count: int, scene_timestamps_ms: list[int]
) -> list[int]:
    if (
        type(duration_ms) is not int
        or duration_ms <= 0
        or type(count) is not int
        or not 1 <= count <= 18
    ):
        raise ValueError("invalid_sampling_budget")
    tail_margin = min(250, max(50, duration_ms // 100))
    last = max(0, duration_ms - tail_margin)
    if count == 1 or last == 0:
        return [0]
    selected = {0, last}

    def add_farthest(candidates):
        remaining = {
            int(value)
            for value in candidates
            if type(value) is int and 0 < value < last
        }
        while remaining and len(selected) < count:
            value = max(
                remaining,
                key=lambda candidate: (
                    min(abs(candidate - chosen) for chosen in selected),
                    -candidate,
                ),
            )
            selected.add(value)
            remaining.remove(value)

    add_farthest(scene_timestamps_ms)
    uniform = [round(i * last / (count - 1)) for i in range(count)]
    add_farthest(uniform)
    return sorted(selected)[:count]


def _ffmpeg_bin():
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return None


def detect_scene_changes(local_path: str, duration_ms: int) -> list[int]:
    """Best-effort scene candidates; failure deliberately falls back to coverage points."""
    binary = _ffmpeg_bin()
    if not binary:
        return []
    timeout = min(90.0, max(15.0, duration_ms / 2500))
    try:
        completed = subprocess.run(
            [
                binary,
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "info",
                "-i",
                local_path,
                "-an",
                "-vf",
                "scale=w='min(320,iw)':h=-2,select='gt(scene,0.30)',showinfo",
                "-f",
                "null",
                "-",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if completed.returncode != 0:
        return []
    last = max(0, duration_ms - 1)
    return sorted(
        {
            round(float(match) * 1000)
            for match in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", completed.stderr)
            if 0 < round(float(match) * 1000) < last
        }
    )


def sample_frames(
    local_path: str, *, timestamps_ms: list[int], max_edge: int = 1280
) -> list[TimedFrame]:
    if len(timestamps_ms)>18 or any(type(t) is not int or t<0 for t in timestamps_ms):
        raise ValueError('invalid_sampling_budget')
    if type(max_edge) is not int or not 256 <= max_edge <= 2048:
        raise ValueError("invalid_frame_size")
    targets=sorted(set(timestamps_ms))
    if not targets:
        return []
    import av
    result=[]
    cursor=0
    deadline=time.monotonic()+120
    with av.open(local_path) as container:
        if not container.streams.video:
            raise ValueError('no_video_stream')
        for frame in container.decode(video=0):
            if time.monotonic()>deadline:
                raise ValueError('sampling_timeout')
            if frame.pts is None or frame.time_base is None:
                continue
            actual=round(float(frame.pts*frame.time_base)*1000)
            if actual<targets[cursor]:
                continue
            image=frame.to_image()
            image.thumbnail((max_edge, max_edge))
            out=io.BytesIO()
            image.save(out,format='JPEG',quality=82)
            result.append(TimedFrame(actual,out.getvalue()))
            while cursor<len(targets) and targets[cursor]<=actual:
                cursor+=1
            if cursor==len(targets):
                break
    if not result:
        raise ValueError('no_decodable_frames')
    return result


def sample_representative_frames(
    local_path: str, *, duration_ms: int, count: int, max_edge: int
) -> list[TimedFrame]:
    candidates = detect_scene_changes(local_path, duration_ms)
    timestamps = representative_timestamps(
        duration_ms, count=count, scene_timestamps_ms=candidates
    )
    return sample_frames(local_path, timestamps_ms=timestamps, max_edge=max_edge)
