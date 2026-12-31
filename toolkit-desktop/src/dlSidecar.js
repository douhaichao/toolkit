// 全能下载工作台：本机后端（wechat-mp-tools sidecar）的前端封装。
//
// 生产（Tauri）：调 Rust 命令按需拉起子进程，返回本机可内嵌地址（http://127.0.0.1:<port>/）。
// 预览（npm run dev:web，无 invoke）：回落到用户手动启动的后端地址（config.getDlBackendUrl）。

import { invoke } from '@tauri-apps/api/core'
import { listen } from '@tauri-apps/api/event'
import { fetch as tauriFetch } from '@tauri-apps/plugin-http'
import { getDlSidecarPath, getDlBackendUrl, getDlDownloadDir, getBaseUrl, getToken } from './config'

// 是否运行在 Tauri 容器内（有 invoke 能力）。纯浏览器预览下 __TAURI_INTERNALS__ 不存在。
function inTauri() {
  return typeof window !== 'undefined' && !!window.__TAURI_INTERNALS__
}

function trimSlash(u) { return String(u || '').replace(/\/+$/, '') }

// 与后端（sidecar）直接通信：Tauri 下走 plugin-http（绕过 CORS），预览下用 window.fetch
// （后端已开 flask_cors）。仅用于本机 127.0.0.1，capabilities 已放行。
async function httpJson(method, url, body, headers = {}) {
  const f = inTauri() ? tauriFetch : window.fetch
  const opts = { method, headers }
  if (body !== undefined) {
    opts.headers = { ...headers, 'Content-Type': 'application/json' }
    opts.body = JSON.stringify(body)
  }
  const res = await f(url, opts)
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  const ct = res.headers.get('content-type') || ''
  return ct.includes('json') ? res.json() : res.text()
}

// 读取后端设置（含 download_dir 等）。
export async function getBackendSettings(url) {
  return httpJson('GET', trimSlash(url) + '/api/settings')
}

// 局部更新后端设置。
export async function saveBackendSettings(url, patch) {
  return httpJson('POST', trimSlash(url) + '/api/settings', patch)
}

// 各平台登录态查询端点。auth 类读对应 /status 接口的 logged_in；settings 类读 /api/settings 的字段。
const LOGIN_ENDPOINTS = [
  { key: 'wechat', name: '公众号', loginView: 'login', kind: 'auth', path: '/api/auth/status' },
  { key: 'douyin', name: '抖音', loginView: 'dy_login', kind: 'auth', path: '/api/douyin-auth/status' },
  { key: 'kuaishou', name: '快手', loginView: 'ks_login', kind: 'auth', path: '/api/kuaishou/auth/status' },
  { key: 'xhs', name: '小红书', loginView: 'xhs_login', kind: 'auth', path: '/api/xhs-auth/status' },
  { key: 'bili', name: 'B站', loginView: 'bili_login', kind: 'auth', path: '/api/bilibili-auth/status' },
]

// 批量查询各平台登录/Cookie 状态。返回 [{ key, name, loginView, ok, unknown }]。best-effort，
// 单个失败标记 unknown 而不影响其它。
export async function fetchLoginStatus(url, { channels = false, info = null } = {}) {
  const base = trimSlash(url)
  let settings = null
  const endpoints = channels && info?.channelsCapability
    ? [{ key: 'channels', name: '视频号', loginView: 'channels_login', kind: 'settings', field: 'yuanbao_cookie' }]
    : LOGIN_ENDPOINTS
  return Promise.all(endpoints.map(async (e) => {
    try {
      if (e.kind === 'settings') {
        if (!settings) settings = await httpJson('GET', base + '/api/settings', undefined, { 'X-Toolkit-Channels': info.channelsCapability })
        return { key: e.key, name: e.name, loginView: e.loginView, ok: !!(settings && settings[e.field]) }
      }
      const d = await httpJson('GET', base + e.path)
      // 后端各平台的 /status 返回体不统一：公众号/小红书/B站/抖音给 logged_in，
      // 快手那套给 { status: 'success' }。只认前者的话，快手会被永久锁住。
      const ok = !!(d && (d.logged_in || d.loggedIn || d.cookie_set || d.valid
        || d.status === 'success'))
      return { key: e.key, name: e.name, loginView: e.loginView, ok }
    } catch (_) {
      return { key: e.key, name: e.name, loginView: e.loginView, ok: false, unknown: true }
    }
  }))
}

// 把本地保存的下载目录下发给后端，保证各平台下载都落到用户指定目录。best-effort。
async function applyLocalDownloadDir(url) {
  const dir = getDlDownloadDir()
  if (!dir) return
  try { await saveBackendSettings(url, { download_dir: dir }) } catch (_) { /* 忽略 */ }
}

// 查询「下载工作台」后端组件是否已安装（按需下载方案）。
// 预览态（无 invoke）：走用户手动后端，视为无需下载。
export async function sidecarInstalled() {
  if (!inTauri()) return { installed: true, version: '', need_version: '', has_local_source: true }
  try {
    return await invoke('dl_sidecar_installed')
  } catch (_) {
    return { installed: false, version: '', need_version: '', has_local_source: false }
  }
}

// 下载并安装组件包。onProgress 接收 { phase, downloaded, total }，
// phase ∈ download | verify | extract | done。
export async function downloadSidecar(onProgress) {
  if (!inTauri()) return
  let un = null
  if (onProgress) {
    un = await listen('wmt-sidecar-progress', (e) => { try { onProgress(e.payload) } catch (_) { /* 忽略 */ } })
  }
  try {
    await invoke('dl_sidecar_download')
  } finally {
    if (un) un()
  }
}

// 确保后端就绪，返回 { running, port, url, mode }。首启会等待较久（加载重依赖）。
export async function ensureBackend({ channels = false } = {}) {
  const accountToken = channels ? getToken() : ''
  const apiBase = channels ? getBaseUrl() : ''
  const requestId = channels ? ++grantRequest : 0
  if (channels && !inTauri()) throw new Error('此工作区需要桌面原生会话，请在桌面应用下载工作台进入')
  if (!inTauri()) {
    const url = getDlBackendUrl()
    const protocol = await httpJson('GET', trimSlash(url) + '/_toolkit/protocol')
    if (protocol?.protocol !== 'toolkit-channels-svip-v1') throw new Error('本机下载组件需要更新后才能安全使用')
    const info = { running: true, port: 0, url: url.endsWith('/') ? url : url + '/', mode: '手动后端(预览)' }
    await applyLocalDownloadDir(info.url)
    return info
  }
  const explicit = getDlSidecarPath() || null
  const raw = await invoke('dl_sidecar_ensure', {
    explicitPath: explicit, channels, apiBase: channels ? apiBase : null,
    token: channels ? accountToken : null, revokeCapability: null,
  })
  const info = { ...raw, channelsUrl: raw.channels_url, channelsCapability: raw.channels_capability }
  if (channels) {
    if (!info.channelsCapability || !info.channelsUrl) throw new Error('本机组件需要更新')
    if (accountToken !== getToken() || apiBase !== getBaseUrl() || requestId !== grantRequest) {
      await revokeChannelsSession(info)
      throw new Error('登录会话已变化，请重新进入下载工作台')
    }
    activeGrant = { info, token: accountToken, base: apiBase }
    watchAccount()
  }
  // 后端就绪后下发用户设定的下载目录
  await applyLocalDownloadDir(info.url)
  return info
}

// 查询状态（不主动启动）。
export async function backendStatus() {
  if (!inTauri()) {
    const url = getDlBackendUrl()
    return { running: false, port: 0, url: url.endsWith('/') ? url : url + '/', mode: '手动后端(预览)' }
  }
  return await invoke('dl_sidecar_status')
}

// 停止后端子进程。
export async function stopBackend() {
  if (!inTauri()) return
  try { await invoke('dl_sidecar_stop') } catch (_) { /* 忽略 */ }
}


// The iframe receives only a random loopback capability; never the Toolkit bearer.
let activeGrant = null
let grantRequest = 0
let accountTimer = null

export function authorizeChannelsFrame(frame, info) {
  if (!frame?.contentWindow || !info?.channelsCapability || !info?.channelsUrl) return
  const target = new URL(info.channelsUrl)
  if (target.hostname !== '127.0.0.1' || target.protocol !== 'http:' || new URL(frame.src).origin !== target.origin) {
    throw new Error('本机工作区地址无效')
  }
  frame.contentWindow.postMessage({ type: 'toolkit-channels-session', capability: info.channelsCapability }, target.origin)
}

export async function revokeChannelsSession(info = activeGrant?.info) {
  if (!info?.channelsCapability || !inTauri()) return
  if (activeGrant?.info.channelsCapability === info.channelsCapability) activeGrant = null
  await invoke('dl_sidecar_ensure', {
    explicitPath: null, channels: false, apiBase: null, token: null,
    revokeCapability: info.channelsCapability,
  })
}

function watchAccount() {
  if (accountTimer || typeof window === 'undefined') return
  const check = () => {
    const grant = activeGrant
    if (grant && (grant.token !== getToken() || grant.base !== getBaseUrl())) {
      revokeChannelsSession(grant.info).catch(() => stopBackend())
    }
  }
  accountTimer = window.setInterval(check, 500)
  window.addEventListener('storage', check)
  window.addEventListener('tk-api-origin-changed', check)
  window.addEventListener('tk-auth-changed', check)
}
