// 数字人素材台 / 合成计划 / 产品图写文案（/api/dh/*）—— 与网页端 dhClient.js 同协议。
//
// 这里没有任何「执行」逻辑：ops 的执行在 dhRunner.js，扣费仍在各 /api/proxy/* 端点。
// 也没有任何「该跑哪几步」的判断 —— 那是服务端 /api/dh/plan 的职责。
//
// 仅代理模式（官方 Key 服务端签名）。CYOK 用户走旧的 /rewrite 页，那条链路用自己的 Key。
import { api, uploadLocalFile, uploadBrowserFile } from './api'

export const DH_ACCEPT = { image: '.jpg,.jpeg,.png,.webp,.bmp' }

export const DH_KINDS = [
  { kind: 'portrait', label: '人物图', accept: 'image', hint: '出镜形象来源。成片里就是这张脸。' },
  { kind: 'product', label: '产品图', accept: 'image', hint: 'AI 看图写口播文案，也会拼进画面提示词。' },
  { kind: 'audio', label: '现成录音', accept: 'audio', hint: '已录好的口播，选它就跳过配音、省一次扣费。' },
  { kind: 'actor', label: '出镜视频', accept: 'video', hint: '真人出镜小视频，保真度最高。宽高需在 640~2048 之间。' },
  { kind: 'reference', label: '参考视频', accept: 'video', hint: '想学它的说法与节奏，可一键提取其中文案。' },
]

export const DH_LABEL = Object.fromEntries(DH_KINDS.map((k) => [k.kind, k.label]))

export function listSources() {
  return api.get('/api/dh/sources')
}

// 服务端固定目录；客户端只提交 ID/版本，不把 URL 当作可信素材提交给计划接口。
export function listPresets() {
  return api.get('/api/dh/presets')
}

/**
 * 上传本机文件到素材台（永久区）。
 *
 * kind/name/meta 走 query 而不是表单字段 —— Tauri 的 upload_file 命令在 Rust 那边只拼了
 * file 一个 multipart 字段，加字段要改原生层并让所有存量客户端升级，不值当。
 */
export function uploadAsset(filePath, kind, { name = '', meta = null } = {}) {
  const q = new URLSearchParams({ kind })
  if (name) q.set('name', name)
  if (meta) q.set('meta', JSON.stringify(meta))
  return typeof filePath === 'string'
    ? uploadLocalFile(`/api/dh/assets?${q}`, filePath)
    : uploadBrowserFile(`/api/dh/assets?${q}`, filePath)
}

export function deleteAsset(id) {
  return api.del(`/api/dh/assets/${id}`)
}

// 素材组合 → { ops, estimate, warnings }。只读，不扣费，可随用户改动反复调。
export function makePlan(body) {
  return api.post('/api/dh/plan', body)
}

export function analyzePrompt(prompt, attachments = []) {
  return api.post('/api/llm/analyze', { task: 'digital_human_prompt', prompt,
    attachments: attachments.map(a => ({ role: a.role, note: a.note || '' })) })
}

export const startCompose = input => api.post('/api/dh/compose', input)
export const composeStatus = id => api.get(`/api/dh/compose/${id}`)
export const recompose = (id, items = null) => api.post(`/api/dh/compose/${id}/recompose`, items ? { items } : {})
export function listImages(beforeId = 0, limit = 40) {
  return api.get('/api/dh/assets', { kind: 'image', limit, ...(beforeId ? { before_id: beforeId } : {}) })
}

export async function probeMedia(file, accept) {
  const url = URL.createObjectURL(file)
  try { return await probeLocalMedia(url, accept) }
  finally { URL.revokeObjectURL(url) }
}

// 数字人成片与 Web 共用账号级历史，不依赖本机 localStorage。
export async function createDigitalHumanHistory(payload) {
  const result = await api.post('/api/gen-history', { ...payload, inputs: JSON.stringify(payload.inputs || {}) })
  return result.id
}

export async function updateDigitalHumanHistory(id, patch) {
  if (!id) return
  const body = { ...patch }
  if (patch.outputs !== undefined) body.outputs = JSON.stringify(patch.outputs)
  await api.patch(`/api/gen-history/${id}`, body)
}

export function listDigitalHumanHistory() {
  return api.get('/api/gen-history', { kind: 'synth', limit: 30, offset: 0 })
}

// 产品图 → 可直接口播的带货文案（qwen-vl，按 token 多退少补）。
export function productScript(body) {
  return api.post('/api/dh/product-script', body)
}

/** 用 <video>/<img> 读本机文件的宽高与时长；读不到返回 null，交给服务端/云侧判。 */
export function probeLocalMedia(objectUrl, accept) {
  if (accept === 'image') {
    return new Promise((resolve) => {
      const img = new Image()
      const done = (r) => resolve(r)
      img.onload = () => done({ width: img.naturalWidth, height: img.naturalHeight })
      img.onerror = () => done(null)
      setTimeout(() => done(null), 8000)
      img.src = objectUrl
    })
  }
  return new Promise((resolve) => {
    const el = document.createElement(accept === 'video' ? 'video' : 'audio')
    const done = (r) => resolve(r)
    el.preload = 'metadata'
    el.onloadedmetadata = () => done(accept === 'video'
      ? { width: el.videoWidth, height: el.videoHeight, duration: el.duration || 0 }
      : { duration: el.duration || 0 })
    el.onerror = () => done(null)
    setTimeout(() => done(null), 8000)
    el.src = objectUrl
  })
}
