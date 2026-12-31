// 本地配置：本软件无自有数据库，仅在本地保存少量配置（API 地址、登录 token）。
// 用 localStorage 持久化（WebView 内持久，随应用数据目录保留）。

const KEY_BASE = 'tk_api_base'
const KEY_TOKEN = 'tk_token'
const KEY_DLDIR = 'tk_download_dir'
const KEY_MEDIA_ROOT = 'tk_media_root'
const KEY_ASR_MODEL = 'tk_asr_model'

// 客户端当前数值版本号（越大越新），用于「检查更新」比对：
// 服务端逻辑是 has_update = 最新版.version_code > 本值。所以每次发版打包前必须把它 +1，
// 且【必须与后台『应用管理』里为该版本填的 version_code 完全一致】，否则会出现
// 「装了新版仍一直提示升级」（本值 < 后台 version_code）或「装了新版收不到后续更新」。
// 约定：与语义版本对齐，1.0.7→107、1.0.8→108、1.0.9→109 …（发版三件套一起改：
//   package.json / src-tauri/tauri.conf.json / src-tauri/Cargo.toml 的 version + 本 APP_VERSION_CODE）。
export const APP_VERSION_CODE = 158

// 构建时可显式关闭“全能下载工作台”；当前 Windows 与 Apple M 系列包默认开启。
export const DL_WORKBENCH_ENABLED = import.meta.env.VITE_DISABLE_DL_WORKBENCH !== '1'

// 两套后端环境：开发（本机）/ 正式（线上）。末尾一律不带 /。
export const ENVIRONMENTS = [
  { id: 'dev', label: '开发环境', base: 'http://localhost:8000' },
  { id: 'prod', label: '正式环境', base: 'https://site.example.invalid' },
]

// 默认环境按构建模式决定：`vite dev`（开发）→ 本机；`vite build`（打包分发）→ 正式。
// 用户在「设置」里可手动切换/自定义，覆盖此默认。
const DEFAULT_BASE = (import.meta.env.PROD ? ENVIRONMENTS[1] : ENVIRONMENTS[0]).base

function normalize(url) {
  // 去掉所有空白字符（用户粘贴地址常带首尾空格/换行，否则会拼成 "http://host:port /api/xxx" 解析失败），再去尾部斜杠。
  const cleaned = String(url || '').replace(/\s+/g, '').replace(/\/+$/, '')
  return cleaned || DEFAULT_BASE
}

export function getBaseUrl() {
  // 正式包固定连接线上 API。开发时遗留在 WebView localStorage 里的 localhost
  // 会跨版本保留，不能让它覆盖生产地址。
  if (import.meta.env.PROD) return DEFAULT_BASE
  return normalize(localStorage.getItem(KEY_BASE) || DEFAULT_BASE)
}
export function setBaseUrl(url) {
  const previous = getBaseUrl()
  localStorage.setItem(KEY_BASE, normalize(url))
  if (getBaseUrl() !== previous) window.dispatchEvent(new CustomEvent('tk-api-origin-changed', { detail: { previous } }))
}

// 当前地址对应的环境 id（dev/prod/custom），供 UI 高亮。
export function currentEnvId() {
  const base = getBaseUrl()
  const hit = ENVIRONMENTS.find((e) => e.base === base)
  return hit ? hit.id : 'custom'
}

export function getToken() {
  return localStorage.getItem(KEY_TOKEN) || ''
}
export function setToken(t) {
  if (t) localStorage.setItem(KEY_TOKEN, t)
  else localStorage.removeItem(KEY_TOKEN)
}

// 默认下载目录（视频保存位置）。空 = 未自定义，下载时回落系统「下载」文件夹。
export function getDownloadDir() {
  return localStorage.getItem(KEY_DLDIR) || ''
}
export function setDownloadDir(dir) {
  if (dir) localStorage.setItem(KEY_DLDIR, dir)
  else localStorage.removeItem(KEY_DLDIR)
}

// 二创附件根目录（本机结构化存储：源视频/录音/出镜视频/成片）。
// 空 = 未自定义，回落应用数据目录下的 attachments（由 Rust default_media_root 提供）。
export function getMediaRoot() {
  return localStorage.getItem(KEY_MEDIA_ROOT) || ''
}
export function setMediaRoot(dir) {
  if (dir) localStorage.setItem(KEY_MEDIA_ROOT, dir)
  else localStorage.removeItem(KEY_MEDIA_ROOT)
}

// 文字解析引擎选择：'local:<whisper模型>'（本机）或 'cloud:<provider>'（线上 BYOK）。
export function getAsrModel() {
  return localStorage.getItem(KEY_ASR_MODEL) || 'local:Xenova/whisper-base'
}
export function setAsrModel(m) {
  if (m) localStorage.setItem(KEY_ASR_MODEL, m)
  else localStorage.removeItem(KEY_ASR_MODEL)
}

// 文案优化：各平台使用时选用的模型 id（{provider: modelId}；火山方舟存 ep-id）。
const KEY_LLM_MODEL = 'tk_llm_model'
export function getLlmModels() {
  try { return JSON.parse(localStorage.getItem(KEY_LLM_MODEL) || '{}') } catch (_) { return {} }
}
export function setLlmModelId(provider, model) {
  const m = getLlmModels(); m[provider] = model
  localStorage.setItem(KEY_LLM_MODEL, JSON.stringify(m))
}

// 对口型合成：使用时填的视频接入点 ep-id。
const KEY_SYNTH_MODEL = 'tk_synth_model'
export function getSynthModel() { return localStorage.getItem(KEY_SYNTH_MODEL) || '' }
export function setSynthModel(v) {
  if (v) localStorage.setItem(KEY_SYNTH_MODEL, v); else localStorage.removeItem(KEY_SYNTH_MODEL)
}

// 网络语音识别：各服务商选用的识别模型 id（{provider: modelId}）。
const KEY_ASR_CLOUD_MODEL = 'tk_asr_cloud_model'
export function getAsrCloudModels() {
  try { return JSON.parse(localStorage.getItem(KEY_ASR_CLOUD_MODEL) || '{}') } catch (_) { return {} }
}
export function setAsrCloudModelId(provider, model) {
  const m = getAsrCloudModels()
  m[provider] = model
  localStorage.setItem(KEY_ASR_CLOUD_MODEL, JSON.stringify(m))
}

// 视频转文本「自定义档位」手工填写的 model id（{provider: modelId}），与预设档位分开记忆。
const KEY_VIDEO_CUSTOM_MODEL = 'tk_video_custom_model'
export function getVideoCustomModels() {
  try { return JSON.parse(localStorage.getItem(KEY_VIDEO_CUSTOM_MODEL) || '{}') } catch (_) { return {} }
}
export function setVideoCustomModelId(provider, model) {
  const m = getVideoCustomModels(); m[provider] = model
  localStorage.setItem(KEY_VIDEO_CUSTOM_MODEL, JSON.stringify(m))
}

// 数字人合并（DashScope 视频编辑）：记忆用户上次选择的 模型 / 分辨率 / 字幕样式。
const KEY_VIDEO_EDIT = 'tk_video_edit'
export function getVideoEditPrefs() {
  try { return JSON.parse(localStorage.getItem(KEY_VIDEO_EDIT) || '{}') } catch (_) { return {} }
}
export function setVideoEditPrefs(prefs) {
  localStorage.setItem(KEY_VIDEO_EDIT, JSON.stringify(prefs || {}))
}

// 数字人合成：记忆用户复刻出的专属音色 voice_id（声音复刻一次、后续复用）。
const KEY_CLONE_VOICE = 'tk_clone_voice'
export function getCloneVoice() { return localStorage.getItem(KEY_CLONE_VOICE) || '' }
export function setCloneVoice(v) {
  if (v) localStorage.setItem(KEY_CLONE_VOICE, v); else localStorage.removeItem(KEY_CLONE_VOICE)
}

// 全能下载工作台：本机后端（wechat-mp-tools sidecar）可执行文件路径。
// 空 = 由 Rust 自动解析（打包资源目录 / 环境变量 / 开发态源码）。用户可在设置里手填以覆盖。
const KEY_DL_SIDECAR = 'tk_dl_sidecar'
export function getDlSidecarPath() { return localStorage.getItem(KEY_DL_SIDECAR) || '' }
export function setDlSidecarPath(p) {
  if (p) localStorage.setItem(KEY_DL_SIDECAR, p); else localStorage.removeItem(KEY_DL_SIDECAR)
}

// 全能下载工作台：下载保存目录。以此为准，后端（sidecar）每次启动时会被下发到其
// /api/settings 的 download_dir，保证各平台下载都落到用户指定目录。空 = 用后端默认目录。
const KEY_DL_DOWNLOAD_DIR = 'tk_dl_download_dir'
export function getDlDownloadDir() { return localStorage.getItem(KEY_DL_DOWNLOAD_DIR) || '' }
export function setDlDownloadDir(dir) {
  if (dir) localStorage.setItem(KEY_DL_DOWNLOAD_DIR, dir); else localStorage.removeItem(KEY_DL_DOWNLOAD_DIR)
}

// 全能下载工作台：非 Tauri 预览（npm run dev:web）下无法托管子进程，
// 此时回落到手动启动的后端地址（默认本机 5200，见 wechat-mp-tools/sidecar.py）。
const KEY_DL_BACKEND_URL = 'tk_dl_backend_url'
export function getDlBackendUrl() {
  return normalize(localStorage.getItem(KEY_DL_BACKEND_URL) || 'http://127.0.0.1:5200')
}
export function setDlBackendUrl(url) {
  if (url) localStorage.setItem(KEY_DL_BACKEND_URL, normalize(url))
  else localStorage.removeItem(KEY_DL_BACKEND_URL)
}

// 一键成片：可选的自定义 FFmpeg 可执行路径（系统未装 / 不在 PATH 时手填）。
// 空 = 用系统 PATH 里的 ffmpeg（方案 A：调系统已装 FFmpeg，见 docs/P2 长视频拼接方案）。
const KEY_FFMPEG = 'tk_ffmpeg_path'
export function getFfmpegPath() { return localStorage.getItem(KEY_FFMPEG) || '' }
export function setFfmpegPath(p) {
  if (p) localStorage.setItem(KEY_FFMPEG, p); else localStorage.removeItem(KEY_FFMPEG)
}

export { DEFAULT_BASE }
