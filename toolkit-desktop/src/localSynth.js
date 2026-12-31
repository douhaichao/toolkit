// 桌面直连「对口型合成」：本地解密 Key → 直接调火山方舟。走 tauri-plugin-http（无 CORS）。
// Key 只在本机、绝不经过我方服务器。输入（录音/出镜视频）需公网直链（已上传 OSS）。
//
// ⚠️ 火山方舟数字人/对口型的确切 model 与 content 结构以控制台文档为准，见下方「适配点」。

import { fetch } from '@tauri-apps/plugin-http'

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)) }

// 参数：{ apiKey, baseUrl, model(接入点 ep-id), text, videoUrl, audioUrl, onProgress }。返回成片直链。
export async function synthesize({ apiKey, baseUrl, model, text, videoUrl, audioUrl, onProgress }) {
  if (!apiKey) throw new Error('未配置火山方舟合成 Key')
  if (!model) throw new Error('请填火山方舟视频接入点 id（ep-…）')
  const base = String(baseUrl || 'https://ark.cn-beijing.volces.com/api/v3').replace(/\/+$/, '')
  const authHeaders = { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' }

  // ⚠️ 适配点：字段名以文档为准（视频用 image_url 还是 video_url？音频 audio_url？）
  const content = [
    { type: 'text', text },
    { type: 'image_url', image_url: { url: videoUrl } },
  ]
  if (audioUrl) content.push({ type: 'audio_url', audio_url: { url: audioUrl } })

  onProgress && onProgress('提交合成…')
  const r = await fetch(base + '/contents/generations/tasks', {
    method: 'POST', headers: authHeaders, body: JSON.stringify({ model, content }),
  })
  if (r.status === 401 || r.status === 403) throw new Error('火山方舟 Key 无效或无权限')
  if (r.status === 429) throw new Error('火山方舟额度不足或触发限流')
  if (!r.ok) throw new Error('提交合成失败（' + r.status + '）')
  const sub = await r.json()
  const taskRef = sub.id
  if (!taskRef) throw new Error('火山方舟未返回 task id（确认接入点 id 正确）')

  const deadline = Date.now() + 15 * 60 * 1000
  onProgress && onProgress('合成中…')
  while (true) {
    await sleep(3000)
    const pr = await fetch(base + '/contents/generations/tasks/' + taskRef, {
      method: 'GET', headers: { Authorization: 'Bearer ' + apiKey },
    })
    if (!pr.ok) { if (Date.now() > deadline) throw new Error('合成超时'); continue }
    const pd = await pr.json()
    const st = String(pd.status || '').toLowerCase()
    if (st === 'succeeded' || st === 'success' || st === 'done') {
      // ⚠️ 适配点：成片直链字段以文档为准，常见在 content.video_url
      const url = (pd.content && pd.content.video_url) || pd.video_url || ''
      if (!url) throw new Error('合成完成但未返回成片地址（请核对成片字段路径）')
      return url
    }
    if (st === 'failed' || st === 'error' || st === 'cancelled' || st === 'canceled') {
      throw new Error('合成失败：' + ((pd.error && pd.error.message) || st))
    }
    if (Date.now() > deadline) throw new Error('合成超时，请稍后重试或缩短素材时长')
  }
}
