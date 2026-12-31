// 统一 API 客户端。
// - JSON 接口：走 tauri-plugin-http 的 fetch（Rust 侧发请求，无浏览器 CORS 限制）。
// - 预览/播放：拉字节生成 blob URL。
// - 本地大文件下载/上传：走 Rust 命令（download_file / upload_file），高效且不经 IPC 传大数组。

import { fetch } from '@tauri-apps/plugin-http'
import { invoke } from '@tauri-apps/api/core'
import { save } from '@tauri-apps/plugin-dialog'
import { join, downloadDir, appDataDir } from '@tauri-apps/api/path'
import { getBaseUrl, getToken, setToken, getDownloadDir } from './config'
import { locale, t as translate } from './i18n/index.js'

export class ApiError extends Error {
  constructor(message, status) {
    super(translate(message))
    this.status = status
  }
}

function authHeaders(extra = {}) {
  const t = getToken()
  const h = { 'Accept-Language': locale.value, ...extra }
  if (t) h.Authorization = 'Bearer ' + t
  return h
}

function onUnauthorized() {
  setToken('')
  window.dispatchEvent(new Event('tk-unauthorized'))
}

// 解析后端错误：FastAPI 统一用 {detail: "..."}。
async function toError(res) {
  let detail = ''
  try {
    const data = await res.json()
    detail = data && data.detail
    if (Array.isArray(detail)) detail = detail.map((d) => d.msg || '').join('; ')
  } catch (_) {
    /* ignore */
  }
  return new ApiError(detail || `请求失败（HTTP ${res.status}）`, res.status)
}

async function request(method, path, { json, query } = {}) {
  let url = getBaseUrl() + path
  if (query) {
    const qs = new URLSearchParams(query).toString()
    if (qs) url += (url.includes('?') ? '&' : '?') + qs
  }
  const opts = { method, headers: authHeaders() }
  if (json !== undefined) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(json)
  }
  let res
  try {
    res = await fetch(url, opts)
  } catch (e) {
    throw new ApiError(`无法连接后端（${getBaseUrl()}）：${e}`, 0)
  }
  if (res.status === 401) {
    onUnauthorized()
    throw await toError(res)
  }
  if (!res.ok) throw await toError(res)
  const ct = res.headers.get('content-type') || ''
  return ct.includes('application/json') ? res.json() : res.text()
}

export const api = {
  get: (path, query) => request('GET', path, { query }),
  post: (path, json) => request('POST', path, { json }),
  put: (path, json) => request('PUT', path, { json }),
  patch: (path, json) => request('PATCH', path, { json }),
  del: (path) => request('DELETE', path),
}

// 健康检查 / 连通性测试（不带鉴权）
export async function ping(baseUrl) {
  const url = (baseUrl || getBaseUrl()).replace(/\/+$/, '') + '/health'
  const res = await fetch(url, { method: 'GET' })
  if (!res.ok) throw new ApiError(`HTTP ${res.status}`, res.status)
  return res.json()
}

// 拉字节生成 blob URL，用于 <video>/<img> 预览。调用方负责 revokeObjectURL。
export async function blobUrl(path, query) {
  let url = getBaseUrl() + path
  if (query) {
    const qs = new URLSearchParams(query).toString()
    if (qs) url += (url.includes('?') ? '&' : '?') + qs
  }
  const res = await fetch(url, { method: 'GET', headers: authHeaders() })
  if (!res.ok) throw await toError(res)
  const blob = await res.blob()
  return URL.createObjectURL(blob)
}

// 抓取外部绝对 URL（如支付二维码图片）生成 blob URL——不带我方 token、不加 baseURL。
// 失败时由调用方回退到原始 URL 直连。调用方负责 revokeObjectURL。
export async function externalBlobUrl(absUrl) {
  const res = await fetch(absUrl, { method: 'GET' })
  if (!res.ok) throw new ApiError(`HTTP ${res.status}`, res.status)
  const blob = await res.blob()
  return URL.createObjectURL(blob)
}

// 用系统默认浏览器打开外部链接（网页端套餐开通 / 支付页）。
// 支付、开通等敏感流程一律在网页完成，桌面端不承载计费逻辑。
export async function openExternal(url) {
  await invoke('open_external', { url })
}

// 列举某本地目录下的视频文件（供「从下载导入」读取下载目录）。返回 [{ name, path, size, mtime }]。
export async function listVideosInDir(dir) {
  if (!dir) return []
  return invoke('list_videos', { dir })
}

// 有效下载目录：优先「设置」里的默认目录，其次系统「下载」文件夹，都没有返回 ''。
export async function resolveDownloadDir() {
  const custom = getDownloadDir()
  if (custom) return custom
  try {
    return await downloadDir()
  } catch (_) {
    return ''
  }
}

// 数字人工作区：在下载目录下按用途分三个子目录，避免视频 / 音频 / 成片混在一起——
//   video   → 源 / 出镜视频（「从下载导入」只读这里）
//   audio   → 录制的用户原声
//   output  → 合成后的成片（可随时另存 / 下载，见页面底部列表）
export const WORKSPACE_SUBDIRS = { video: 'video', audio: 'audio', image: 'image', output: '合成后' }

// 解析某类工作区子目录的绝对路径（下载目录未设置时返回 ''）。
export async function resolveWorkspaceDir(kind) {
  const sub = WORKSPACE_SUBDIRS[kind]
  const base = await resolveDownloadDir()
  if (!base || !sub) return base || ''
  try {
    return await join(base, sub)
  } catch (_) {
    return base
  }
}

// 一次性取三个子目录路径。
export async function resolveWorkspaceDirs() {
  const [base, video, audio, output] = await Promise.all([
    resolveDownloadDir(),
    resolveWorkspaceDir('video'),
    resolveWorkspaceDir('audio'),
    resolveWorkspaceDir('output'),
  ])
  return { base, video, audio, output }
}

// 预建三个工作区子目录（进数字人页时调一次，保证「打开目录」可用）。
export async function ensureWorkspaceDirs() {
  const dirs = await resolveWorkspaceDirs()
  await Promise.all(
    [dirs.video, dirs.audio, dirs.output]
      .filter(Boolean)
      .map((path) => invoke('ensure_dir', { path }).catch(() => {})),
  )
  return dirs
}

// 文件选择框的默认起始目录：以「设置」里的下载目录为起点，按素材类型落到对应子目录
//   video → <下载目录>/video、audio → <下载目录>/audio、image → <下载目录>/image。
// 先建好目录（否则部分平台的对话框会忽略不存在的 defaultPath）。下载目录未设置时返回 undefined，
// 对话框自行回落到系统默认位置。所有「上传/选择本地文件」入口统一用它做 open() 的 defaultPath。
export async function pickerDir(kind = 'video') {
  const dir = await resolveWorkspaceDir(kind)
  if (!dir) return undefined
  try {
    await invoke('ensure_dir', { path: dir })
  } catch (_) {
    /* 目录不可建：忽略，交给对话框自行回落 */
  }
  return dir
}

// 解析保存路径：能确定下载目录就直接拼 目录[/子目录]/文件名（不弹框）；否则回落「另存为」对话框。
// subKind 为 WORKSPACE_SUBDIRS 的键（video/audio/output）时，落到对应子目录。
async function resolveDest(suggestedName, subKind = '') {
  const dir = subKind && WORKSPACE_SUBDIRS[subKind]
    ? await resolveWorkspaceDir(subKind)
    : await resolveDownloadDir()
  if (dir) {
    try {
      return await join(dir, suggestedName)
    } catch (_) {
      /* 拼接失败则回落对话框 */
    }
  }
  return save({ defaultPath: suggestedName })
}

// 下载后端文件到默认下载目录（或另存为）。subKind 指定工作区子目录（video/audio/output）。
// 返回保存路径或 null（用户取消）。
export async function downloadToFile(path, suggestedName, subKind = '', { assertCurrent = () => {} } = {}) {
  const base = getBaseUrl(), token = getToken()
  const guard = () => {
    assertCurrent()
    if (base !== getBaseUrl() || token !== getToken()) throw Error('账号或服务已变化，下载已停止')
  }
  guard()
  const dest = await resolveDest(suggestedName, subKind)
  guard()
  if (!dest) return null
  await invoke('download_file', { url: base + path, token, dest })
  guard()
  return dest
}

// 下载任意绝对 URL 到本地（如第三方云合成的成片，非我方后端路径，不带我方 token）。
// subKind 指定工作区子目录（video/audio/output）。返回保存路径或 null（用户取消）。
export async function downloadAbsoluteToFile(absUrl, suggestedName, subKind = '', { assertCurrent = () => {} } = {}) {
  const base = getBaseUrl(), token = getToken()
  const guard = () => {
    assertCurrent()
    if (base !== getBaseUrl() || token !== getToken()) throw Error('账号或服务已变化，下载已停止')
  }
  guard()
  const dest = await resolveDest(suggestedName, subKind)
  guard()
  if (!dest) return null
  await invoke('download_file', { url: absUrl, token: '', dest })
  guard()
  return dest
}

// 把内存里的 blob / ArrayBuffer / Uint8Array 存到本地（WebView2 原生下载在桌面壳内不可用，
// 录音等 blob 走此通道）。subKind 指定工作区子目录（video/audio/output）。
// 返回保存路径或 null（用户取消）。
export async function saveBytesToFile(bytes, suggestedName, subKind = '') {
  const dest = await resolveDest(suggestedName, subKind)
  if (!dest) return null
  let buf = bytes
  if (bytes instanceof Blob) buf = await bytes.arrayBuffer()
  const u8 = buf instanceof Uint8Array ? buf : new Uint8Array(buf)
  await invoke('save_bytes_as', { dest, data: Array.from(u8) })
  return dest
}

// 把本机已有文件另存到用户选定位置（成片列表的「另存 / 下载」）。总是弹「另存为」框，
// 让用户自选目标。返回目标路径或 null（用户取消）。
export async function saveLocalFileAs(srcPath, suggestedName) {
  const dest = await save({ defaultPath: suggestedName })
  if (!dest) return null
  await invoke('copy_file', { src: srcPath, dest })
  return dest
}

// 取本机文件字节大小（上传前大小预校验）。
export async function statFile(path) {
  return invoke('stat_file', { path })
}

// 把本机文件以 HTTP PUT 流式直传到指定 URL（如 OSS 预签名直传，不经我方后端）。
// 返回 { status, ok, body }。调用方据 ok/status 判断成败。
export async function putFileToUrl(url, filePath) {
  return invoke('put_file', { url, filePath })
}

// 从本地文件路径上传（multipart，字段名 file）。返回解析后的 JSON。
export async function uploadLocalFile(path, filePath) {
  const resp = await invoke('upload_file', {
    url: getBaseUrl() + path,
    token: getToken(),
    filePath,
  })
  let data = {}
  try {
    data = JSON.parse(resp.body || '{}')
  } catch (_) {
    /* ignore */
  }
  if (resp.status === 401) onUnauthorized()
  if (!resp.ok) throw new ApiError(data.detail || `上传失败（HTTP ${resp.status}）`, resp.status)
  return data
}

// 图片编辑、粘贴得到的 File 仍经原生 HTTP 上传；鉴权不随素材公开直链发出。
export async function uploadBrowserFile(path, file) {
  const form = new FormData()
  form.append('file', file, file.name || 'image.png')
  const res = await fetch(getBaseUrl() + path, { method: 'POST', headers: authHeaders(), body: form })
  if (res.status === 401) onUnauthorized()
  if (!res.ok) throw await toError(res)
  return res.json()
}

// ——— 应用升级 ———
// 把升级安装包下载到应用数据目录的 updates/ 下（与用户下载目录隔离，不污染），返回本机路径。
// download_url 为后端/OSS 的绝对直链，不带我方 token。
export async function downloadUpdate(absUrl, fileName) {
  const dir = await join(await appDataDir(), 'updates')
  const dest = await join(dir, fileName || 'setup.exe')
  await invoke('download_file', { url: absUrl, token: '', dest })
  return dest
}

// 运行已下载好的安装包并退出当前应用（由 Rust 侧覆盖安装）。调用后本应用即退出。
export async function runInstaller(path) {
  return invoke('run_installer', { path })
}

// 本包的发布平台标识（windows / mac-M），由 Rust 按编译期目标返回。
// 检查更新时按它匹配后台『应用管理』的版本记录。
export async function appPlatform() {
  return invoke('app_platform')
}
