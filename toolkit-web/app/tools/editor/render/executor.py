"""命令计划执行器：把 plan 的占位符解析成真实路径，逐步跑 ffmpeg。

云端用它渲染；桌面端拉同一份计划后走自己的 Rust/JS 执行层，但**语义以本文件为准**
（占位符怎么解析、产物怎么命名、进度怎么算），两端行为不一致时以这里为准绳。

进度用 ffmpeg 的 `-progress` 输出解析 `out_time_ms`，换算成 0~1。**不做假进度条**。
"""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from app.tools.editor.render.plan import CommandPlan

log = logging.getLogger("editor.render")

_PLACEHOLDER = re.compile(r"\{(asset|out|file|filterfile):([^}]+)\}")
_OUT_TIME = re.compile(rb"out_time_ms=(\d+)")

# 单步超时 = max(底数, 预估时长 × 系数)。编码通常快于实时，给 20 倍余量已很宽松；
# 底数保证极短片段也有足够启动时间。
STEP_TIMEOUT_MIN = 120.0
STEP_TIMEOUT_FACTOR = 20.0


def _escape_filter_path(path: Path) -> str:
    """把路径转成能安全嵌进 ffmpeg 滤镜参数的形式。

    滤镜参数里 `:` 是选项分隔符、`\\` 是转义符，Windows 的 `<local path>` 直接写进去
    必然报 "Unable to parse option value"。规范写法：反斜杠转正斜杠、冒号转义，
    整体单引号包裹（桌面端执行层也必须照此处理，语义以本函数为准）。
    """
    p = str(path).replace("\\", "/").replace(":", r"\:")
    return f"'{p}'"


class RenderError(RuntimeError):
    """渲染失败。retryable 决定调度层是否自动重试（design §5）。"""

    def __init__(self, message: str, *, retryable: bool = False, step: str = ""):
        super().__init__(message)
        self.retryable = retryable
        self.step = step


def ffmpeg_bin() -> str:
    """ffmpeg 可执行文件。生产镜像里在 PATH；本地开发回落到 imageio-ffmpeg 自带的。"""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        raise RenderError("服务器未安装 ffmpeg，无法渲染（部署镜像需预装 ffmpeg ≥6）")


class PlanExecutor:
    """在 workdir 内执行一份命令计划。

    asset_resolver: assetId -> 本地可读路径（云端先下载到临时目录，桌面直接给本机路径）。
    on_progress:    (ratio 0~1, stage 文案) 回调，用于把真实进度写进任务表。
    """

    def __init__(self, plan: CommandPlan, workdir: Path,
                 asset_resolver: Callable[[int], str],
                 on_progress: Optional[Callable[[float, str], None]] = None,
                 cache_lookup: Optional[Callable[[str], Optional[Path]]] = None,
                 cache_store: Optional[Callable[[str, Path], None]] = None):
        self.plan = plan
        # 必须绝对路径：concat demuxer 把列表里的相对路径按**列表文件所在目录**再解析一次，
        # 工作目录是相对路径时会被拼成 `workdir/workdir/out_0.mp4` 而找不到文件。
        self.workdir = Path(workdir).resolve()
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.asset_resolver = asset_resolver
        self.on_progress = on_progress or (lambda r, s: None)
        self.cache_lookup = cache_lookup
        self.cache_store = cache_store
        self._outputs: dict[str, Path] = {}
        self._assets: dict[int, str] = {}

    # ---- 占位符解析 ----

    def _out_path(self, key: str) -> Path:
        return self.workdir / f"out_{key}.mp4"

    def _resolve_asset(self, aid: int) -> str:
        if aid not in self._assets:
            path = self.asset_resolver(aid)
            if not path or not Path(path).exists():
                raise RenderError(f"素材 {aid} 不可用（未下载或已失效）",
                                  retryable=True)
            self._assets[aid] = str(path)
        return self._assets[aid]

    def _resolve(self, token: str) -> str:
        def sub(m: re.Match) -> str:
            kind, key = m.group(1), m.group(2)
            if kind == "asset":
                return self._resolve_asset(int(key))
            if kind == "out":
                p = self._outputs.get(key)
                if p is None:
                    raise RenderError(f"命令计划有误：引用了尚未产出的 {key}")
                return str(p)
            path = self.workdir / self._artifact_name(key)
            return _escape_filter_path(path) if kind == "filterfile" else str(path)
        return _PLACEHOLDER.sub(sub, token)

    def _artifact_name(self, key: str) -> str:
        for a in self.plan.artifacts:
            if a.key == key:
                return a.filename
        raise RenderError(f"命令计划有误：缺少辅助文件 {key}")

    def _write_artifacts_for(self, step_args: list[str]) -> None:
        """把**本步骤引用到的**辅助文件落盘。

        必须按步骤按需写，不能一次性全写：concat 列表引用了每一段的产物，
        而第一段刚开始跑时后面的段还不存在，提前解析必然失败。
        ffmpeg 的 concat demuxer 对反斜杠敏感——Windows 路径要转正斜杠，否则被当转义符。
        """
        # file 与 filterfile 指向同一批辅助文件，只是用法不同（后者要转义），两者都要落盘
        needed = {m.group(2) for a in step_args for m in _PLACEHOLDER.finditer(a)
                  if m.group(1) in ("file", "filterfile")}
        for a in self.plan.artifacts:
            if a.key not in needed:
                continue
            content = _PLACEHOLDER.sub(
                lambda m: self._resolve(m.group(0)).replace("\\", "/"), a.content)
            (self.workdir / a.filename).write_text(content, encoding="utf-8")

    # ---- 执行 ----

    def run(self) -> Path:
        if not self.plan.steps:
            raise RenderError("空的命令计划：时间轴上没有任何内容")
        exe = ffmpeg_bin()
        total = max(sum(s.estSeconds for s in self.plan.steps), 0.001)
        done_est = 0.0

        for step in self.plan.steps:
            # 段缓存：命中直接复用，跳过这一步（design §4）
            if step.cacheKey and self.cache_lookup:
                hit = self.cache_lookup(step.cacheKey)
                if hit is not None and Path(hit).exists():
                    # 绝对化兜底：命中路径会进 concat 列表，相对路径会被二次解析而失效
                    self._outputs[step.produces] = Path(hit).resolve()
                    done_est += step.estSeconds
                    self.on_progress(min(done_est / total, 1.0), f"{step.stage}（命中缓存）")
                    continue

            out = self._out_path(step.produces)
            self._write_artifacts_for(step.args)      # 此刻前序产物已就绪
            self._outputs[step.produces] = out

            args = [exe] + [self._resolve(a) for a in step.args]
            self._run_one(args, step.id, step.stage, step.estSeconds, done_est, total)
            done_est += step.estSeconds

            if not out.exists() or out.stat().st_size == 0:
                raise RenderError(f"步骤 {step.id} 未产出文件", step=step.id)
            if step.cacheKey and self.cache_store:
                self.cache_store(step.cacheKey, out)

        final = self._outputs.get(self.plan.output)
        if final is None or not final.exists():
            raise RenderError("渲染结束但没有成片产出")
        self.on_progress(1.0, "完成")
        return final

    def _run_one(self, args: list[str], step_id: str, stage: str,
                 est: float, done: float, total: float) -> None:
        """跑一条 ffmpeg，实时解析 out_time_ms 上报真实进度。

        必须有超时：ffmpeg 遇到损坏素材/异常输入时会卡死不退出，没有超时的话
        这条渲染会永久占用线程池的一个位置，最终把整个服务的后台任务拖垮。
        超时按「预估时长 × 系数 + 底数」给，长片自动放宽。
        """
        args = args[:1] + ["-hide_banner", "-nostdin", "-progress", "pipe:2",
                           "-loglevel", "error"] + args[1:]
        try:
            proc = subprocess.Popen(args, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.PIPE)
        except OSError as e:
            raise RenderError(f"无法启动 ffmpeg：{e}", step=step_id) from e

        budget = max(STEP_TIMEOUT_MIN, est * STEP_TIMEOUT_FACTOR)
        deadline = time.monotonic() + budget
        tail: list[bytes] = []
        assert proc.stderr is not None

        # stderr 必须在独立线程里读：在主线程 `for line in proc.stderr` 的话，
        # 一个**完全静默**的 ffmpeg（不输出任何行）会让循环永久阻塞在读取上，
        # deadline 根本没机会被检查 —— 超时保护形同虚设。
        def _pump() -> None:
            try:
                for line in proc.stderr:            # type: ignore[union-attr]
                    tail.append(line)
                    if len(tail) > 40:
                        tail.pop(0)                 # 只留尾部，避免长输出吃内存
                    m = _OUT_TIME.search(line)
                    if m and est > 0:
                        cur = int(m.group(1)) / 1_000_000.0
                        ratio = (done + min(cur, est)) / total
                        self.on_progress(min(max(ratio, 0.0), 0.999), stage)
            except Exception:  # noqa: BLE001  管道被 kill 关闭时的读错误忽略
                pass

        pump = threading.Thread(target=_pump, daemon=True)
        pump.start()
        try:
            while True:
                try:
                    code = proc.wait(timeout=1.0)
                    break
                except subprocess.TimeoutExpired:
                    if time.monotonic() > deadline:
                        self._kill(proc)
                        raise RenderError(
                            f"{stage}超时（超过 {int(budget)} 秒仍未完成），已终止",
                            step=step_id, retryable=True)
        finally:
            if proc.poll() is None:      # 任何异常路径都不留下孤儿进程
                self._kill(proc)
            pump.join(timeout=5)
        if code != 0:
            msg = b"".join(tail).decode("utf-8", "replace").strip()[-500:]
            raise RenderError(f"{stage}失败：{msg or f'ffmpeg 退出码 {code}'}",
                              step=step_id)

    @staticmethod
    def _kill(proc: subprocess.Popen) -> None:
        try:
            proc.kill()
            proc.wait(timeout=10)
        except Exception:  # noqa: BLE001  杀进程失败不该掩盖原始错误
            pass
