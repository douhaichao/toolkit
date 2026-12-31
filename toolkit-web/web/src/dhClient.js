// 数字人素材台 / 合成计划 / 产品图写文案（/api/dh/*）。
// 注意：这里没有任何「执行」——ops 的执行在 dhRunner.js，扣费仍在 /api/proxy/*。
import api from './api'

// 五类素材 → 文件选择器的 accept。与后端 KINDS 白名单一致。
export const DH_ACCEPT = {
  portrait: 'image/*',
  product: 'image/*',
  audio: 'audio/*',
  actor: 'video/*',
  reference: 'video/*',
  image: '.jpg,.jpeg,.png,.webp,.bmp',
}

export const DH_LABEL = {
  portrait: '人物图',
  product: '产品图',
  audio: '现成录音',
  actor: '出镜视频',
  reference: '参考视频',
  image: '图片附件',
}

// 一次拿全「我有什么可以用」：五类素材 + 音色库已复刻的音色 + 后台配的系统音色。
// preset_voices 为空数组 = 后台没配系统音色，页面据此把「声音」显示成需要先复刻，
// 而不是假装有个默认值（拿不存在的音色 id 去合成，云侧会直接报错）。
export async function listSources() {
  return (await api.get('/api/dh/sources')).data
}

// 官方形象目录由服务端维护；客户端只提交 ID/版本，不把远端 URL 当作可信输入。
export async function listPresets() {
  return (await api.get('/api/dh/presets')).data
}

export function shapePlanFields(mode, portraitId, actorId, selectedPreset) {
  if (mode === 'official') {
    return {
      actor_id: 0,
      portrait_id: 0,
      ...(selectedPreset ? { preset_ref: { id: selectedPreset.id, version: selectedPreset.version } } : {}),
    }
  }
  return {
    actor_id: mode === 'actor' ? actorId : 0,
    portrait_id: mode === 'portrait' ? portraitId : 0,
  }
}

// 只用于浏览器预览。重试时换 URL，避免浏览器继续复用失败的媒体请求。
export function presetPreviewUrl(url, retryCount = 0) {
  if (!retryCount) return url
  const preview = new URL(url)
  preview.searchParams.set('preset_retry', String(retryCount))
  return preview.toString()
}

export function canUsePreset(preview, row, ready, mediaErrors) {
  return !!ready && !!preview && !!row
    && preview.id === row.id && preview.version === row.version
    && !mediaErrors[row.id]
}

// 上传素材。meta 是客户端探测到的宽高/时长，服务端编排时用它判断出镜视频分辨率。
// kind/name/meta 走 query 而不是表单字段——桌面端的 Tauri 上传命令只拼了 file 一个字段，
// 三端统一走 query 就不必为此改原生层（见后端 create_asset 注释）。
export async function uploadAsset(file, kind, { name = '', meta = null, onProgress, assertExecution } = {}) {
  assertExecution?.()
  const form = new FormData()
  form.append('file', file)
  const q = new URLSearchParams({ kind })
  if (name) q.set('name', name)
  if (meta) q.set('meta', JSON.stringify(meta))
  const { data } = await api.post(`/api/dh/assets?${q}`, form, {
    assertExecution,
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (e) => {
      try { assertExecution?.() } catch (_) { return }
      if (onProgress && e.total) onProgress(Math.round((e.loaded / e.total) * 100))
    },
  })
  assertExecution?.()
  return data
}

export async function renameAsset(id, name) {
  return (await api.patch(`/api/dh/assets/${id}`, { name })).data
}

export async function deleteAsset(id, { assertExecution } = {}) {
  assertExecution?.()
  const data = (await api.delete(`/api/dh/assets/${id}`, { assertExecution })).data
  assertExecution?.()
  return data
}

// 素材组合 → { ops, estimate, warnings }。只读，不扣费，可随用户改动反复调。
export async function makePlan(body) {
  return (await api.post('/api/dh/plan', body)).data
}

// attachments 只带用途与备注：「图N」编号由顺序决定，服务端不认客户端给的编号。
export async function analyzePrompt(prompt, attachments = []) {
  return (await api.post('/api/llm/analyze', {
    task: 'digital_human_prompt', prompt,
    attachments: attachments.map(a => ({ role: a.role, note: a.note || '' })),
  })).data
}

// —— 插图合成（add-dh-insert-compose）：成片生成后把插入图按台词时间合成进画面 ——
// 提交只认生成任务号，服务端自己去查成片地址；轮询看 stage：queued/ingest/align/cards/render/done/failed。
export async function startCompose(input, { assertExecution } = {}) {
  assertExecution?.()
  // Preserve an accepted paid receipt for its original owner before the runner
  // checks identity again; a late response must not erase the recovery ID.
  return (await api.post('/api/dh/compose', input, { assertExecution })).data
}

export async function composeStatus(id, { assertExecution } = {}) {
  assertExecution?.()
  const data = (await api.get(`/api/dh/compose/${id}`, { assertExecution })).data
  assertExecution?.()
  return data
}

// items 不传 = 原样整体重试；传 = 调整插图（时间 / 版式 / 显示）后只重新渲染
export async function recompose(id, items = null, { assertExecution } = {}) {
  assertExecution?.()
  return (await api.post(`/api/dh/compose/${id}/recompose`, items ? { items } : {}, { assertExecution })).data
}

// 图片附件不限张数，不在 /api/dh/sources 里，按 before_id 往下翻页。
export async function listImages(beforeId = 0, limit = 40, { assertExecution } = {}) {
  assertExecution?.()
  const q = new URLSearchParams({ kind: 'image', limit: String(limit) })
  if (beforeId) q.set('before_id', String(beforeId))
  const data = (await api.get(`/api/dh/assets?${q}`, { assertExecution })).data
  assertExecution?.()
  return data
}

// 产品图 → 可直接口播的带货文案（qwen-vl，按 token 多退少补）。
export async function productScript(body) {
  return (await api.post('/api/dh/product-script', body)).data
}

// —— 本地元信息探测（上传前跑一次，读不到就交给服务端/云侧判，不阻断流程）——

export function probeMedia(file, kind) {
  const isVideo = kind === 'actor' || kind === 'reference'
  const isAudio = kind === 'audio'
  if (!isVideo && !isAudio) return probeImage(file)
  return new Promise((resolve) => {
    const el = document.createElement(isVideo ? 'video' : 'audio')
    const url = URL.createObjectURL(file)
    const done = (r) => { URL.revokeObjectURL(url); resolve(r) }
    el.preload = 'metadata'
    el.onloadedmetadata = () => done(isVideo
      ? { width: el.videoWidth, height: el.videoHeight, duration: el.duration || 0 }
      : { duration: el.duration || 0 })
    el.onerror = () => done(null)
    setTimeout(() => done(null), 8000)
    el.src = url
  })
}

function probeImage(file) {
  return new Promise((resolve) => {
    const img = new Image()
    const url = URL.createObjectURL(file)
    const done = (r) => { URL.revokeObjectURL(url); resolve(r) }
    img.onload = () => done({ width: img.naturalWidth, height: img.naturalHeight })
    img.onerror = () => done(null)
    setTimeout(() => done(null), 8000)
    img.src = url
  })
}
