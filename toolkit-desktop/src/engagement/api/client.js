import { locale } from '../../i18n/index.js'

// This client is deliberately separate from both the SaaS and download clients.
let connection = null
let generation = 0
const requests = new Set()

export function resetLocalApi() {
  generation++
  connection = null
  for (const controller of requests) controller.abort()
  requests.clear()
}

export function configureLocalApi(info) {
  if (!info?.baseUrl || !info?.sessionToken) { resetLocalApi(); return }
  const base = new URL(info.baseUrl)
  if (base.protocol !== 'http:' || base.hostname !== '127.0.0.1' || !base.port || base.username || base.password || base.pathname !== '/' || base.search || base.hash) {
    throw new Error('互动服务必须使用本机独立端口')
  }
  if (connection?.baseUrl === base.href && connection?.sessionToken === info.sessionToken) return
  resetLocalApi()
  connection = { baseUrl: base.href, sessionToken: info.sessionToken }
}

async function request(method, path, body) {
  if (!connection) throw new Error('互动服务尚未启动，请重试连接')
  const current = generation
  const url = new URL(path, connection.baseUrl)
  if (typeof path !== 'string' || !path.startsWith('/api/') || !url.pathname.startsWith('/api/') || url.origin !== new URL(connection.baseUrl).origin || url.hash) {
    throw new Error('互动服务请求路径无效')
  }
  const controller = new AbortController()
  requests.add(controller)
  try {
    const response = await fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json', 'X-Local-Session': connection.sessionToken, 'Accept-Language': locale.value },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
      redirect: 'error',
      credentials: 'omit',
    })
    if (current !== generation) throw new Error('互动会话已失效，请重新进入工作台')
    const payload = await response.json().catch(() => null)
    if (current !== generation) throw new Error('互动会话已失效，请重新进入工作台')
    if (!response.ok) {
      const error = new Error(payload?.message ?? `互动服务请求失败 (${response.status})`)
      error.code = payload?.code
      error.status = response.status
      throw error
    }
    if (payload === null) throw new Error('互动服务返回了无效响应')
    return payload
  } catch (error) {
    if (current !== generation) throw new Error('互动会话已失效，请重新进入工作台')
    throw error
  } finally { requests.delete(controller) }
}

export const api = {
  get: path => request('GET', path),
  post: (path, body) => request('POST', path, body),
}
