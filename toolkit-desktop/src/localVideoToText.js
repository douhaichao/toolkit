// 桌面直连「视频转文本」：本地解密 Key → 直连第三方云，把视频转成文字。零后端、Key 只在本机。
// 对接模式（按服务商 mode 路由，见 modelCatalog.VIDEO_TO_TEXT）：
//   chat —— OpenAI 兼容 /chat/completions + video_url 多模态输入，prompt 让模型转写音频（火山方舟）。
// 走 tauri-plugin-http（Rust 侧发请求、无浏览器 CORS）；Key 只在本机、绝不经过我方服务器。
// ⚠️ 各家确切字段/模型 id 以官方控制台文档为准，标了「适配点」的按实测调整。

import { fetch } from '@tauri-apps/plugin-http'

const TRANSCRIBE_PROMPT =
  '请把这段视频里的人声（口播/对话/旁白）逐字转写成文本：' +
  '保留原话与全部信息点，只输出转写出来的文字本身，不要总结、不要解释、不要加时间戳或任何前后缀。'

// —— OpenAI 兼容多模态 chat（方舟 / 百炼 qwen-vl）：video_url 输入 + 转写 prompt ——
async function chatVideoTranscribe({ apiKey, baseUrl, model, fileUrl, onProgress }) {
  if (!model) throw new Error('请选择转写档位')
  const url = String(baseUrl || '').replace(/\/+$/, '') + '/chat/completions'
  onProgress && onProgress('提交视频转写…')
  let r
  try {
    r = await fetch(url, {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model,
        messages: [{
          role: 'user',
          content: [
            // ⚠️ 适配点：多数多模态模型用 video_url；个别模型改用 "video" 帧数组
            { type: 'video_url', video_url: { url: fileUrl } },
            { type: 'text', text: TRANSCRIBE_PROMPT },
          ],
        }],
      }),
    })
  } catch (e) {
    throw new Error('无法连接模型服务：' + e)
  }
  if (r.status === 401 || r.status === 403) throw new Error('模型 Key 无效或无权限')
  if (r.status === 429) throw new Error('模型额度不足或触发限流')
  if (!r.ok) throw new Error('视频转写失败（' + r.status + '）')
  let data
  try { data = await r.json() } catch (_) { throw new Error('模型响应解析失败') }
  try {
    return (data.choices[0].message.content || '').trim()
  } catch (_) {
    throw new Error('模型响应格式异常（确认所选模型支持视频输入）')
  }
}

// 统一入口。opts: { mode, apiKey, baseUrl, model, fileUrl, onProgress }
export async function transcribe(opts) {
  if (!opts.apiKey) throw new Error('未配置该服务商的 Key')
  if (opts.mode === 'chat') {
    if (!opts.fileUrl) throw new Error('缺少视频公网直链')
    return chatVideoTranscribe(opts)
  }
  throw new Error('未知的视频转写模式：' + opts.mode)
}
