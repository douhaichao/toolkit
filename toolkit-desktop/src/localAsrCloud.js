// 桌面直连「线上语音识别」：本地解密 Key → 直接调阿里云百炼 / 火山引擎语音。
// 走 tauri-plugin-http（无 CORS）；Key 只在本机，绝不经过我方服务器。文件需公网直链（由后端提供）。
//
// ⚠️ 两家云的响应字段以各自控制台文档为准；下面按公开文档通用结构实现，标了「适配点」，
//    联调时字段/状态码不同就改对应函数。

import { fetch } from '@tauri-apps/plugin-http'
import { createProvider } from './video-insights/provider.js'

export async function transcribeSegments({ cred, fileUrl, model, signal, providerTaskId, onTask }) {
  return createProvider(fetch).transcribeSegments({ apiKey: cred?.api_key, fileUrl, model, signal, providerTaskId, onTask })
}

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)) }
const POLL_MS = 3000
const TIMEOUT_MS = 10 * 60 * 1000

// —— 阿里云百炼（DashScope 异步录音文件识别：fun-asr / paraformer 系列） ——
// languageHints：仅部分模型支持 language_hints（见 modelCatalog.VIDEO_TO_TEXT 各档 hints），
// 不支持的档位（paraformer-v1/8k 等）不传，避免带上无效参数被拒。
async function dashscope(apiKey, fileUrl, model, languageHints, onProgress) {
  const base = 'https://dashscope.aliyuncs.com/api/v1'
  onProgress && onProgress('提交云端识别…')
  const body = { model: model || 'fun-asr', input: { file_urls: [fileUrl] } }
  if (Array.isArray(languageHints) && languageHints.length) {
    body.parameters = { language_hints: languageHints }
  }
  const r = await fetch(base + '/services/audio/asr/transcription', {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json', 'X-DashScope-Async': 'enable' },
    body: JSON.stringify(body),
  })
  if (r.status === 401 || r.status === 403) throw new Error('百炼 Key 无效或无权限')
  if (!r.ok) throw new Error('百炼提交失败（' + r.status + '）')
  const sub = await r.json()
  const taskId = sub.output && sub.output.task_id
  if (!taskId) throw new Error('百炼未返回 task_id（确认已开通录音文件识别）')

  const deadline = Date.now() + TIMEOUT_MS
  onProgress && onProgress('云端识别中…')
  while (true) {
    await sleep(POLL_MS)
    const pr = await fetch(base + '/tasks/' + taskId, { method: 'GET', headers: { Authorization: 'Bearer ' + apiKey } })
    const out = ((await pr.json()) || {}).output || {}
    const st = String(out.task_status || '').toUpperCase()
    if (st === 'SUCCEEDED') {
      // ⚠️ 适配点：results[].transcription_url 指向 JSON，含 transcripts[].text
      const texts = []
      for (const res of out.results || []) {
        if (!res.transcription_url) continue
        const jr = await fetch(res.transcription_url, { method: 'GET' })
        if (!jr.ok) continue
        const jd = await jr.json()
        for (const t of jd.transcripts || []) if (t.text) texts.push(t.text)
      }
      return texts.join('').trim()
    }
    if (st === 'FAILED' || st === 'CANCELED') {
      // results[].code/message 里通常有更具体的原因（如 FILE_DOWNLOAD_FAILED），一并带出
      const res0 = (out.results || [])[0] || {}
      const detail = [out.code || res0.code, out.message || res0.message || st].filter(Boolean).join(' ')
      throw new Error('百炼识别失败：' + detail)
    }
    if (Date.now() > deadline) throw new Error('百炼识别超时')
  }
}

// —— 火山引擎语音（录音文件识别·大模型） ——
async function volcengine(appId, token, fileUrl, model, onProgress) {
  const submitUrl = 'https://openspeech.bytedance.com/api/v3/auc/bigmodel/submit'
  const queryUrl = 'https://openspeech.bytedance.com/api/v3/auc/bigmodel/query'
  const reqId = (crypto.randomUUID && crypto.randomUUID()) || String(Date.now())
  const headers = {
    'X-Api-App-Key': appId, 'X-Api-Access-Key': token, 'X-Api-Resource-Id': 'volc.bigasr.auc',
    'X-Api-Request-Id': reqId, 'X-Api-Sequence': '-1', 'Content-Type': 'application/json',
  }
  onProgress && onProgress('提交云端识别…')
  const r = await fetch(submitUrl, {
    method: 'POST', headers,
    body: JSON.stringify({
      user: { uid: appId || 'toolkit' },
      audio: { url: fileUrl, format: 'mp4' },       // ⚠️ 适配点：format 依实际文件
      request: { model_name: model || 'bigmodel', enable_itn: true },
    }),
  })
  const code = r.headers.get('X-Api-Status-Code') || ''
  if (code && !code.startsWith('2000000')) throw new Error('火山提交失败（' + code + '）')

  const deadline = Date.now() + TIMEOUT_MS
  onProgress && onProgress('云端识别中…')
  while (true) {
    await sleep(POLL_MS)
    const qr = await fetch(queryUrl, { method: 'POST', headers, body: '{}' })
    const qcode = qr.headers.get('X-Api-Status-Code') || ''
    let data = {}
    try { data = await qr.json() } catch (_) { /* ignore */ }
    // ⚠️ 适配点：20000000=完成；20000001/2=处理中；其余失败
    if (qcode === '20000000') {
      const result = data.result || {}
      let text = result.text || ''
      if (!text) text = (result.utterances || []).map((u) => u.text || '').join('')
      return (text || '').trim()
    }
    if (qcode === '20000001' || qcode === '20000002' || qcode === '') {
      if (Date.now() > deadline) throw new Error('火山识别超时')
      continue
    }
    throw new Error('火山识别失败（' + qcode + '）')
  }
}

// cred：dashscope → { api_key }；volcengine → { app_id, token }
// languageHints：dashscope 专用，透传 language_hints（可省略）。
export async function transcribe({ provider, cred, fileUrl, model, languageHints, onProgress }) {
  if (provider === 'dashscope') {
    if (!cred.api_key) throw new Error('未配置百炼 Key')
    return dashscope(cred.api_key, fileUrl, model, languageHints, onProgress)
  }
  if (provider === 'volcengine') {
    if (!cred.app_id || !cred.token) throw new Error('未配置火山语音 App ID / Access Token')
    return volcengine(cred.app_id, cred.token, fileUrl, model, onProgress)
  }
  throw new Error('未知语音识别平台：' + provider)
}
