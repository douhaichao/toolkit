// 一键成片 · 本地 FFmpeg 封装（invoke Rust 命令）。
// 项目当前不打包 FFmpeg（见 docs/P2 长视频拼接方案），采用「方案 A：调用系统已装 ffmpeg」——
// 先探测，缺失时前端引导用户安装
// （Windows：winget install Gyan.FFmpeg，或从 github.com/BtbN/FFmpeg-Builds/releases 下载；mac：brew install ffmpeg）。
// invoke 为运行时字符串调用：旧版客户端（未含这些 Rust 命令）会在调用时报错，由页面降级为「请更新到最新版」。

import { invoke } from '@tauri-apps/api/core'
import { getFfmpegPath } from './config'

function ffPath() { return getFfmpegPath() || null }

// 探测 ffmpeg 是否可用。返回 { available, version, path }；旧版客户端无此命令时返回 needUpdate。
export async function ffmpegProbe() {
  try {
    return await invoke('ffmpeg_probe', { customPath: ffPath() })
  } catch (_) {
    return { available: false, version: '', path: '', needUpdate: true }
  }
}

// 无损拼接多段视频（顺序即成片顺序）→ 返回成片路径。
export async function ffmpegConcat(inputs, output) {
  return invoke('ffmpeg_concat', { ffmpegPath: ffPath(), inputs, output })
}

// 成片合成：把配音音轨叠到（无声）视频上，可选烧录 SRT 字幕 → 返回成片路径。
export async function ffmpegCompose({ video, audio, subtitle, output }) {
  return invoke('ffmpeg_compose', {
    ffmpegPath: ffPath(), video, audio, subtitle: subtitle || null, output,
  })
}
