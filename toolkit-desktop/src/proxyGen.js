// 代理模式客户端：AI 生成/文案调用改走后端 /api/proxy/*（官方 Key 在服务端签名，
// 客户端永远拿不到 Key）。计费由服务端实时完成：提交即按价目预扣余额，任务成功结算、
// 失败自动退回；余额不足后端返回 402，这里原样抛给页面提示去充值。
// 接口形状对齐 localVideoGen（提交异步 → 轮询 → 取产物），页面经 cloudGen 门面无感切换。

import { api } from './api'
import { IMAGE_PROCESS_MODEL, productCopySystem, PRODUCT_COPY_STYLES } from './modelCatalog'
import { t } from './i18n/index.js'

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)) }
const POLL_MS = 4000
const TIMEOUT_MS = 12 * 60 * 1000

// 提交生成任务：kind = t2v / i2v / t2i / imageedit / video_extend。
// 返回 { task_id, cost, total_balance }；余额不足/模型不支持等由后端 4xx 报错。
export async function proxySubmit(kind, { model, input, parameters, note, onProgress }) {
  onProgress && onProgress('提交生成任务（官方Key代理）…')
  return api.post('/api/proxy/gen/submit', {
    kind, model, input: input || {}, parameters: parameters || {}, note: note || '',
  })
}

// 轮询到终态：返回 { video_url, image_urls, cost }。失败抛错（后端已自动退款）。
export async function proxyPoll(taskId, { onProgress, assertExecution = () => {} } = {}) {
  const deadline = Date.now() + TIMEOUT_MS
  onProgress && onProgress('云端生成中（官方Key代理）…')
  while (true) {
    await sleep(POLL_MS)
    assertExecution()
    let r = null
    try {
      r = await api.get('/api/proxy/gen/tasks/' + encodeURIComponent(taskId))
    } catch (e) {
      if (e && e.status && e.status >= 400 && e.status < 500) throw e   // 任务不存在等：别死等
      continue   // 网络抖动/502：下轮重查
    }
    assertExecution()
    const st = String(r.task_status || '').toUpperCase()
    if (st === 'SUCCEEDED') return r
    if (st === 'FAILED' || st === 'CANCELED' || st === 'UNKNOWN') {
      const pending = st === 'UNKNOWN' || r.billing_status === 'pending'
      const error = new Error(r.message || (pending ? '任务结果与费用待核实，请查看账单后再决定是否重新生成' : `生成失败：${st}，请查看账单确认费用状态`))
      error.billing_status = r.billing_status
      error.task_status = st
      throw error
    }
    if (Date.now() > deadline) throw new Error('生成超时（>12 分钟），请稍后在账单中确认扣费状态')
  }
}

// 通用：提交 + 轮询，按 kindOut 取产物（'video' → 单条视频直链；'images' → 图片直链数组）。
async function run(kind, kindOut, { model, input, parameters, note, onProgress, onTask }) {
  const sub = await proxySubmit(kind, { model, input, parameters, note, onProgress })
  onTask && onTask(sub.task_id)
  const r = await proxyPoll(sub.task_id, { onProgress })
  if (kindOut === 'images') {
    const urls = r.image_urls || []
    if (!urls.length) throw new Error('任务完成但未取到图片直链')
    return urls
  }
  const url = r.video_url || (r.image_urls || [])[0] || ''
  if (!url) throw new Error('任务完成但未取到视频直链')
  return url
}

// —— 与 localVideoGen 同形的五个入口（无需 apiKey） ——
export function proxyTextToVideo({ model, prompt, negativePrompt, size, duration, onProgress, onTask }) {
  const input = { prompt: (prompt || '').trim() }
  if (negativePrompt && negativePrompt.trim()) input.negative_prompt = negativePrompt.trim()
  return run('t2v', 'video', { model, input, parameters: { size, duration },
    note: (prompt || '').trim().slice(0, 60), onProgress, onTask })
}

export function proxyImageToVideo({ model, imgUrl, prompt, size, duration, onProgress, onTask }) {
  const input = { img_url: imgUrl }
  if (prompt && prompt.trim()) input.prompt = prompt.trim()
  return run('i2v', 'video', { model, input, parameters: { size, duration },
    note: (prompt || '').trim().slice(0, 60), onProgress, onTask })
}

export function proxyTextToImage({ model, prompt, negativePrompt, size, n, onProgress, onTask }) {
  const input = { prompt: (prompt || '').trim() }
  if (negativePrompt && negativePrompt.trim()) input.negative_prompt = negativePrompt.trim()
  return run('t2i', 'images', { model, input, parameters: { size, n: Math.max(1, Math.min(Number(n) || 1, 4)) },
    note: (prompt || '').trim().slice(0, 60), onProgress, onTask })
}

export function proxyVideoExtend({ model, videoUrl, prompt, onProgress, onTask }) {
  const input = { video_url: videoUrl }
  if (prompt && prompt.trim()) input.prompt = prompt.trim()
  return run('video_extend', 'video', { model, input, parameters: {},
    note: (prompt || '').trim().slice(0, 60), onProgress, onTask })
}

export function proxyImageEdit({ model, func, baseImageUrl, prompt, maskImageUrl, onProgress, onTask }) {
  const input = { function: func || 'description_edit', base_image_url: baseImageUrl }
  if (prompt && prompt.trim()) input.prompt = prompt.trim()
  if (maskImageUrl) input.mask_image_url = maskImageUrl
  return run('imageedit', 'images', { model: model || 'wanx2.1-imageedit', input, parameters: { n: 1 },
    note: (prompt || '').trim().slice(0, 60), onProgress, onTask })
}

// 产品图处理（万相通用图像编辑全 10 种 function）：按次计费（0.20 元/次），固定出 1 张。
// 入参只透传原始选择，function 白名单 / 参数夹紧 / prompt 兜底由后端 image_process.build_payload 兜底。
export function proxyImageProcess({ func, baseImageUrl, maskImageUrl, prompt, params, onProgress, onTask }) {
  const input = { function: func, base_image_url: baseImageUrl }
  if (prompt && prompt.trim()) input.prompt = prompt.trim()
  if (maskImageUrl) input.mask_image_url = maskImageUrl
  return run('imgproc', 'images', {
    model: IMAGE_PROCESS_MODEL, input, parameters: params || {},
    note: (prompt || '').trim().slice(0, 60), onProgress, onTask,
  })
}

// 页面恢复：凭 task_id 续轮询（对齐 localVideoGen.resumeTask 的形状）。
export async function proxyResumeTask({ taskId, kind, onProgress }) {
  const r = await proxyPoll(taskId, { onProgress })
  if (kind === 'images') {
    const urls = r.image_urls || []
    if (!urls.length) throw new Error('任务完成但未取到图片直链')
    return urls
  }
  const url = r.video_url || (r.image_urls || [])[0] || ''
  if (!url) throw new Error('任务完成但未取到视频直链')
  return url
}

// —— chat 代理（标题话题等文案类）：同步返回 { content, cost, total_balance } ——
export async function proxyChat({ model, system, user, temperature = 0.8, note = '' }) {
  const r = await api.post('/api/proxy/chat', { model, system: system || '', user: String(user || ''), temperature, note })
  return (r && r.content) || ''
}

// 视频转文本（代理模式）：服务端跑录音文件识别，按识别时长计费。返回 { text, cost, total_balance }。
export function proxyAsr({ fileUrl, model = 'fun-asr', languageHints = [], note = '' }) {
  return api.post('/api/proxy/asr', { file_url: fileUrl, model, language_hints: languageHints, note })
}

// 视频反推提示词（代理模式）：服务端跑 qwen-vl，按 token 计费。返回 { content, cost, total_balance }。
export function proxyVlPrompt({ fileUrl, model = 'qwen-vl-max', system = '', user = '', note = '' }) {
  return api.post('/api/proxy/vl-prompt', { file_url: fileUrl, model, system, user, note })
    .then((r) => (r && r.content) || '')
}

// AI 产品文案（代理模式）：同一端点的图片分支（image_url），预扣更小、按 token 结算多退少补。
export function proxyProductCopy({ imageUrl, model = 'qwen-vl-max', style, extra = '' }) {
  const st = PRODUCT_COPY_STYLES.find((s) => s.value === style) || PRODUCT_COPY_STYLES[0]
  let system = productCopySystem()
  if (extra && extra.trim()) system += t('\n额外要求：') + extra.trim()
  return api.post('/api/proxy/vl-prompt', {
    image_url: imageUrl, model, system, user: t(st.ask), note: '产品文案 · ' + st.label,
  }).then((r) => (r && r.content) || '')
}

// —— 数字人合成三步（代理模式；平台 Key 服务端签名、按用量计费） ——
// 声音复刻：返回 { voice_id, cost, total_balance }
export function proxyVoiceEnroll({ sampleUrl, targetModel = 'cosyvoice-v3.5-flash', prefix = 'Toolkit' }) {
  return api.post('/api/proxy/voice-enroll', { sample_url: sampleUrl, target_model: targetModel, prefix })
}
// 配音 TTS：返回 { audio_url, format, cost, total_balance }
export function proxyTts({ text, voice, model = 'cosyvoice-v3.5-flash', format = 'wav', sampleRate = 24000 }) {
  return api.post('/api/proxy/tts', { text, voice, model, format, sample_rate: sampleRate })
}
// 对口型：提交（服务端探测输出时长→预扣→提交异步任务），返回 { task_id, cost, duration, total_balance }
export function proxyRetalkSubmit({ videoUrl, audioUrl, model = 'videoretalk', videoExtension = true }) {
  return api.post('/api/proxy/retalk/submit', { video_url: videoUrl, audio_url: audioUrl, model, video_extension: videoExtension })
}
// 对口型：轮询到成片直链（终态即结算/退款）。失败抛错。
export async function proxyRetalkPoll(taskId, { onProgress, onCost } = {}) {
  const deadline = Date.now() + 20 * 60 * 1000
  onProgress && onProgress('对口型合成中（代理计费）…')
  while (true) {
    await new Promise((r) => setTimeout(r, 4000))
    let res = null
    try { res = await api.get('/api/proxy/retalk/task/' + encodeURIComponent(taskId)) }
    catch (e) { if (e && e.status && e.status >= 400 && e.status < 500) throw e; continue }
    const st = String(res.task_status || '').toUpperCase()
    if (st === 'SUCCEEDED' || st === 'SUCCESS') {
      if (!res.video_url) throw new Error('合成完成但未返回成片地址')
      onCost?.(res.billing_status === 'pending' || res.final_cost == null ? null : Number(res.final_cost))
      return res.video_url
    }
    if (st === 'FAILED' || st === 'ERROR' || st === 'CANCELED' || st === 'UNKNOWN') {
      throw new Error(res.message || `对口型合成未完成：${st}，请查看账单确认费用状态`)
    }
    if (Date.now() > deadline) throw new Error('对口型合成超时，请稍后在账单确认扣费状态')
  }
}

// 代理模式总览（开关/余额/价目）：设置页与模式提示条用。
export function proxyStatus() { return api.get('/api/proxy/status') }

// 扣费前报价（服务端权威价）：kind 生成类或 'chat'；count>1 = 批量预估合计。
// chars 是 tts 专用的计费依据（文案字符数）——不转发的话后端只能按 1 个字报价，
// 确认框上就会显示一个远低于实际的金额。
export function proxyQuote(kind, { model, parameters, count = 1, chars = 0 } = {}) {
  return api.post('/api/proxy/quote', {
    kind, model: model || '', parameters: parameters || {}, count, chars,
  })
}

// 本地估价（仅供页面实时展示；真正扣费以 /api/proxy/quote 的确认框为准）。
// 规则与后端 pricing.estimate_* 一致：金额向上取整到分、chat 为预扣上限。
// prices 来自 /api/proxy/status；模型不在价目表返回 null（页面提示「代理模式不支持该模型」）。
export function estimateLocalCost(prices, model, { duration, n, kind } = {}) {
  const ceil = (v) => Math.ceil(v * 100 - 1e-9) / 100
  // 产品图处理：按次固定价，价目 key 是 image-process（不是 model id——同一个云侧模型两种售卖口径）
  if (kind === 'imgproc') {
    const p = prices && prices['image-process']
    return p ? { cost: ceil(p.price), isHold: false } : null
  }
  // 看图写文案：qwen-vl 预扣，图片 token 量小，按 4k 估（与后端 VL_IMAGE_HOLD_KTOKENS 对齐）
  if (kind === 'vl-image') {
    const p = prices && prices[(model || 'qwen-vl-max').trim()]
    return p ? { cost: Math.max(ceil(p.price * 4), 0.10), isHold: true } : null
  }
  // 视频转文本：价目 key 固定 asr-transcribe，按小时；生成前不知时长，展示「起价」预扣上限
  if (kind === 'asr') {
    const p = prices && prices['asr-transcribe']
    if (!p) return null
    return { cost: 0.30, isHold: true, hint: '按识别时长结算、多退' }   // 与后端 ASR_HOLD 对齐
  }
  const p = prices && prices[(model || '').trim()]
  if (!p) return null
  if (p.unit === '秒') {
    // 视频固定时长（万相2.x = 5秒，由价目表 secs 给定，忽略 UI 传的 duration）
    const secs = Number(p.secs) || 5
    return { cost: ceil(p.price * secs), isHold: false, secs }
  }
  if (p.unit === '张') {
    const k = Math.min(Math.max(Number(n) || 1, 1), 4)
    return { cost: ceil(p.price * k), isHold: false }
  }
  if (p.unit === '千tokens') {
    // qwen-vl（视频反推）预扣按 20k、qwen 文案按 8k（与后端 VL_HOLD_KTOKENS / CHAT_HOLD_KTOKENS 对齐）
    const kt = /vl/.test(model || '') ? 20 : 8
    const floor = /vl/.test(model || '') ? 0.10 : 0.05
    return { cost: Math.max(ceil(p.price * kt), floor), isHold: true }
  }
  return null
}
