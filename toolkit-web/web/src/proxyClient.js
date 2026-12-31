// web 端「纯代理模式」客户端：统一封装 /api/proxy/* 与生成历史。
// 固定代理模式——不接收/不传任何用户 Key（无 CYOK）。官方 Key 在服务端注入，前端只拿 task_id/直链。
import api from './api'

// ---------- 状态 / 余额 ----------
export async function getProxyStatus() {
  // { enabled, key_configured, balance, commission_balance, total_balance, prices }
  return (await api.get('/api/proxy/status')).data
}
export async function getWallet() {
  return (await api.get('/api/wallet')).data
}

// ---------- 扣费前报价（权威数据源，扣费动作前必须先调） ----------
// payload: { kind, model?, parameters?, count? }
export async function quote(payload) {
  return (await api.post('/api/proxy/quote', payload)).data
}

// ---------- 生成类（t2v/i2v/t2i/imageedit/video_extend）：提交 + 轮询 ----------
export async function genSubmit(body, { assertExecution } = {}) {
  // body: { kind, model, prompt, negative_prompt?, image_url?, video_url?, function?, parameters? }
  assertExecution?.()
  // The runner checkpoints a paid receipt before its post-response identity check.
  return (await api.post('/api/proxy/gen/submit', body, { assertExecution })).data   // { task_ref }
}
export async function genTask(taskRef, { assertExecution } = {}) {
  assertExecution?.()
  const result = (await api.get('/api/proxy/gen/tasks/' + encodeURIComponent(taskRef), { assertExecution })).data
  assertExecution?.()
  return result
}

// ---------- 同步类 ----------
export async function chat(body) { return (await api.post('/api/proxy/chat', body)).data }
export async function asr(body) { return (await api.post('/api/proxy/asr', body)).data }
export async function vlPrompt(body) { return (await api.post('/api/proxy/vl-prompt', body)).data }
// 看图写文案：同一端点的图片分支（body 传 image_url 而非 file_url），预扣更小、按 token 结算。
export async function vlImage(body) { return (await api.post('/api/proxy/vl-prompt', body)).data }
export async function voiceEnroll(body) { return (await api.post('/api/proxy/voice-enroll', body)).data }
export async function tts(body, { assertExecution } = {}) {
  assertExecution?.()
  return (await api.post('/api/proxy/tts', body, { assertExecution })).data
}

// ---------- 对口型（数字人）：提交 + 轮询 ----------
export async function retalkSubmit(body, { assertExecution } = {}) {
  assertExecution?.()
  return (await api.post('/api/proxy/retalk/submit', body, { assertExecution })).data
}
export async function retalkTask(taskRef, { assertExecution } = {}) {
  assertExecution?.()
  const result = (await api.get('/api/proxy/retalk/task/' + encodeURIComponent(taskRef), { assertExecution })).data
  assertExecution?.()
  return result
}

const TERMINAL = new Set(['SUCCEEDED', 'FAILED', 'CANCELED', 'UNKNOWN'])

// 轮询异步任务到终态。fetcher: (taskRef) => output（含 task_status）。
// opts: { interval=4000, timeout=1800000, onTick(output), signal }
export async function pollTask(taskRef, fetcher, opts = {}) {
  const interval = opts.interval || 4000
  const deadline = Date.now() + (opts.timeout || 30 * 60 * 1000)
  while (true) {
    if (opts.signal && opts.signal.aborted) throw new Error('已取消')
    opts.assertExecution?.()
    const out = await fetcher(taskRef, opts)
    opts.assertExecution?.()
    if (opts.onTick) opts.onTick(out)
    const st = String((out && (out.task_status || out.status)) || '').toUpperCase()
    if (TERMINAL.has(st)) return out
    if (Date.now() > deadline) throw new Error('任务超时，请到生成历史稍后查看')
    await new Promise((r) => setTimeout(r, interval))
  }
}
export const pollGen = (taskRef, opts) => pollTask(taskRef, genTask, opts)
export const pollRetalk = (taskRef, opts) => pollTask(taskRef, retalkTask, opts)

// 余额不足（后端返 402）：统一判定，页面据此引导充值。
export function isInsufficient(err) {
  return !!(err && err.response && err.response.status === 402)
}
