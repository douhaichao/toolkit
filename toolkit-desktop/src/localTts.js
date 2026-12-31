// 桌面直连「文字转语音（TTS）」：本地解密百炼 Key → 调 DashScope CosyVoice 非实时语音合成。
// 文档：https://help.aliyun.com/zh/model-studio/non-realtime-tts-user-guide
// 同步接口（非流式）：POST /api/v1/services/audio/tts/SpeechSynthesizer，直接返回音频直链（24h 有效），无需轮询。
// 请求体：{ model, input:{ text, voice, format, sample_rate } }；响应：output.audio.url。
// Key 只在本机、不过我方服务器。走 tauri-plugin-http（无 CORS）。
//
// ⚠️ 适配点：官方示例用 {WorkspaceId}.cn-beijing.maas.aliyuncs.com（需业务空间 ID、仅北京地域）；
//    这里用标准网关 dashscope.aliyuncs.com（与录音识别 / videoretalk 同 key 同 /api/v1/services 路径）。
//    若返回 404/地域错误，改用工作空间域名或在设置里加 WorkspaceId。

import { fetch } from '@tauri-apps/plugin-http'

const BASE = 'https://dashscope.aliyuncs.com/api/v1'
const rejectedRequest = (message, status) => Object.assign(new Error(message), { status, rejected: status >= 400 && status < 500 && status !== 408 })

// 声音复刻：上传一段用户录音（公网直链，10~20s，WAV/MP3/M4A）创建专属音色，返回 voice_id。
// 文档：https://help.aliyun.com/zh/model-studio/voice-cloning-user-guide
// ⚠️ target_model 必须与后续合成用的 model 一致；prefix 为音色名前缀（小写字母/数字）。
export async function enrollVoice({ apiKey, sampleUrl, targetModel, prefix, onProgress }) {
  if (!apiKey) throw new Error('未配置阿里云百炼 Key')
  if (!sampleUrl) throw new Error('缺少录音样本直链')
  onProgress && onProgress('创建专属音色…')
  let r
  try {
    r = await fetch(BASE + '/services/audio/tts/customization', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model: 'voice-enrollment',
        input: {
          action: 'create_voice',
          target_model: targetModel,
          prefix: prefix || 'Toolkit',
          url: sampleUrl,
        },
      }),
    })
  } catch (e) {
    throw new Error('无法连接声音复刻服务：' + e)
  }
  if (r.status === 401 || r.status === 403) throw new Error('百炼 Key 无效或无权限（声音复刻）')
  if (!r.ok) {
    let msg = ''
    try { const d = await r.json(); msg = d.message || d.code || '' } catch (_) { /* ignore */ }
    // 诊断日志：把云端返回的原始状态/信息 + 我们提交的样本直链一并打出，方便排查（可把 sampleUrl 贴到浏览器验证能否下载）。
    console.error('[enrollVoice] 声音复刻失败', { status: r.status, message: msg, sampleUrl })
    // 最常见失败：样本已上传成功，但服务器给云端的公网直链云端拉不到（后端 OSS/下载域名没配好）→ 翻成可操作提示。
    if (/download\s*audio\s*fail|download.*fail|file_download_failed|\b404\b/i.test(msg)) {
      throw new Error('云端拉取声音样本失败（404）：样本已上传，但服务器返回的公网直链云端下载不到，'
        + '通常是后端 OSS / 下载域名未配好。可把这个地址贴到浏览器验证能否下载：' + sampleUrl)
    }
    throw new Error('声音复刻失败（' + r.status + (msg ? '：' + msg : '') + '）')
  }
  let d
  try { d = await r.json() } catch (_) { throw new Error('声音复刻响应解析失败') }
  const voiceId = (d.output && d.output.voice_id) || d.voice_id
  if (!voiceId) {
    const hint = d.code || d.message || JSON.stringify(d).slice(0, 200)
    throw new Error('声音复刻未返回 voice_id：' + hint)
  }
  return voiceId
}

// 系统音色（预置发音人）走 Qwen-TTS，端点和请求体都与 CosyVoice 那条不一样：
//   · CosyVoice（自有复刻音色）：/services/audio/tts/SpeechSynthesizer，input 收 format/sample_rate
//   · Qwen-TTS（7 个预置发音人）：/services/aigc/multimodal-generation/generation，input 只收 text/voice
// 口径与服务端代理 `app/tools/ai_proxy/api.py` 的 _tts_call 一致，改一处要两边同步。
const QWEN_TTS_MODELS = new Set(['qwen-tts', 'qwen-tts-latest'])
const QWEN_TTS_PATH = '/services/aigc/multimodal-generation/generation'

// 文案 → 语音直链。opts: { apiKey, text, voice, model, format, sampleRate, onProgress }
export async function synthesize({ apiKey, text, voice, model, format, sampleRate, onProgress }) {
  if (!apiKey) throw new Error('未配置阿里云百炼 Key')
  if (!voice) throw new Error('缺少音色（请先选一个系统音色，或创建你的专属音色）')
  const t = (text || '').trim()
  if (!t) throw new Error('文案为空，无法合成语音')
  onProgress && onProgress('合成语音…')
  const isQwen = QWEN_TTS_MODELS.has(model)
  let r
  try {
    r = await fetch(BASE + (isQwen ? QWEN_TTS_PATH : '/services/audio/tts/SpeechSynthesizer'), {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
      body: JSON.stringify(isQwen ? {
        model,
        input: { text: t, voice },
      } : {
        model,
        input: {
          text: t,
          voice,
          format: format || 'wav',
          sample_rate: sampleRate || 24000,
        },
      }),
    })
  } catch (e) {
    throw new Error('无法连接语音合成服务：' + e)
  }
  if (r.status === 401 || r.status === 403) throw rejectedRequest('百炼 Key 无效或无权限（TTS）', r.status)
  if (r.status === 429) throw rejectedRequest('百炼额度不足或触发限流（TTS）', r.status)
  if (!r.ok) {
    let msg = ''
    try { const d = await r.json(); msg = d.message || d.code || '' } catch (_) { /* ignore */ }
    throw rejectedRequest('语音合成失败（' + r.status + (msg ? '：' + msg : '') + '）', r.status)
  }
  let d
  try { d = await r.json() } catch (_) { throw new Error('语音合成响应解析失败') }
  const url = d.output && d.output.audio && d.output.audio.url
  if (!url) {
    const hint = d.code || d.message || JSON.stringify(d).slice(0, 200)
    throw new Error('语音合成未返回音频 URL：' + hint)
  }
  return { url, format: format || 'wav' }
}
