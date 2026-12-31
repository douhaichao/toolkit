// 桌面直连「数字人合成 · 视频对口型（videoretalk）」：本地解密阿里百炼（DashScope）Key →
// 直接调 DashScope 异步任务接口。走 tauri-plugin-http（无浏览器 CORS）。Key 只在本机、绝不经过我方服务器。
// 输入（真人出镜视频 / 用户录音）需公网直链（已上传 OSS，24h 有效）。
//
// 接口（videoretalk 视频对口型）：
//   提交： POST https://dashscope.aliyuncs.com/api/v1/services/aigc/image2video/video-synthesis
//          Header: X-DashScope-Async: enable ；model=videoretalk
//          input: { video_url, audio_url, ref_image_url? } ； parameters: { video_extension }
//   轮询： GET  https://dashscope.aliyuncs.com/api/v1/tasks/{task_id}
// 注意：videoretalk 是「用音频驱动视频人物口型」，不做字幕/文案叠加——故不再下发 script/subtitle_style/
//       resolution 等字段（发了会 InvalidParameter）。字幕/分辨率/三档模型是旧占位设计，待按文档重做。
// ⚠️ 适配点：确切端点/参数（video_extension、ref_image_url、计费）以 DashScope videoretalk 文档为准；
//    首次真跑若报 InvalidParameter/model not found，错误里会带百炼原始 message，据此校正。

import { fetch } from '@tauri-apps/plugin-http'

const BASE = 'https://dashscope.aliyuncs.com/api/v1'
const SUBMIT_PATH = '/services/aigc/image2video/video-synthesis'   // ⚠️ 适配点：videoretalk 提交端点

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)) }

// 提交对口型任务，返回 task_id。
async function submit({ apiKey, model, videoUrl, audioUrl, refImageUrl, videoExtension }) {
  const input = {
    video_url: videoUrl,   // 真人出镜视频
    audio_url: audioUrl,   // 驱动音频（用户录音）
  }
  if (refImageUrl) input.ref_image_url = refImageUrl   // 可选：参考人脸图
  const body = {
    model: model || 'videoretalk',
    input,
    // video_extension：音频比视频长时是否自动延展视频时长（默认 false）
    parameters: { video_extension: !!videoExtension },
  }
  const r = await fetch(BASE + SUBMIT_PATH, {
    method: 'POST',
    headers: {
      Authorization: 'Bearer ' + apiKey,
      'Content-Type': 'application/json',
      'X-DashScope-Async': 'enable',   // 异步任务模式
    },
    body: JSON.stringify(body),
  })
  if (r.status === 401 || r.status === 403) throw new Error('阿里百炼 Key 无效或无权限')
  if (r.status === 429) throw new Error('阿里百炼额度不足或触发限流')
  if (!r.ok) {
    let msg = ''
    try { const d = await r.json(); msg = d.message || d.code || '' } catch (_) { /* ignore */ }
    throw new Error('提交合并失败（' + r.status + (msg ? '：' + msg : '') + '）')
  }
  const d = await r.json()
  // 容错：官方在 output.task_id，用户文档简化为顶层 task_id。
  const taskId = d.task_id || (d.output && d.output.task_id)
  if (!taskId) {
    // 把百炼原始响应带出来，便于核对模型名/字段（常见：code=InvalidParameter / model not found）
    const hint = d.code || d.message || JSON.stringify(d).slice(0, 300)
    throw new Error('未返回 task_id：' + hint)
  }
  return taskId
}

// 轮询任务直到成片；返回成片直链（24h 有效）。onProgress(text) 可选。
async function poll({ apiKey, taskId, onProgress }) {
  const deadline = Date.now() + 20 * 60 * 1000
  while (true) {
    await sleep(4000)
    const pr = await fetch(BASE + '/tasks/' + taskId, {
      method: 'GET', headers: { Authorization: 'Bearer ' + apiKey },
    })
    if (!pr.ok) { if (Date.now() > deadline) throw new Error('合并超时'); continue }
    const pd = await pr.json()
    // 状态可能在顶层 status 或 output.task_status。
    const st = String(pd.status || (pd.output && pd.output.task_status) || '').toUpperCase()
    onProgress && onProgress('合并中…（' + (st || '处理中') + '）')
    if (st === 'SUCCEEDED' || st === 'SUCCESS') {
      const out = pd.output || pd
      // 成片直链可能在 output.video_url，或 output.results[0].video_url。
      const url = out.video_url
        || (out.results && out.results[0] && out.results[0].video_url)
        || (pd.results && pd.results[0] && pd.results[0].video_url)
        || ''
      if (!url) throw new Error('合并完成但未返回成片地址（请核对成片字段路径）')
      return url
    }
    if (st === 'FAILED' || st === 'ERROR' || st === 'CANCELED' || st === 'CANCELLED') {
      const out = pd.output || pd
      throw new Error('合并失败：' + (out.message || out.code || st))
    }
    if (Date.now() > deadline) throw new Error('合并超时，请稍后重试或缩短素材时长')
  }
}

// 一步完成：提交 + 轮询。参数见 submit()。返回成片直链。
export async function merge(opts) {
  if (!opts.apiKey) throw new Error('未配置阿里百炼（DashScope）Key')
  if (!opts.model) throw new Error('请先选择合并模型')
  if (!opts.videoUrl) throw new Error('缺少出镜视频地址')
  if (!opts.audioUrl) throw new Error('缺少音频地址')
  opts.onProgress && opts.onProgress('提交合并任务…')
  const taskId = await submit(opts)
  if (opts.onTaskRef) await opts.onTaskRef(taskId)
  return poll({ apiKey: opts.apiKey, taskId, onProgress: opts.onProgress })
}

// One readonly status request; never submits or resumes another paid step.
export async function queryTask({ apiKey, taskId }) {
  if(!apiKey || !taskId) throw new Error('缺少原任务或本机 Key')
  const response=await fetch(BASE+'/tasks/'+encodeURIComponent(taskId),{method:'GET',headers:{Authorization:'Bearer '+apiKey}})
  if(!response.ok) throw new Error('无法核实原合成任务（'+response.status+'）')
  const data=await response.json(), output=data.output||data
  return {...output,task_status:output.task_status||data.status,video_url:output.video_url||output.results?.[0]?.video_url||data.results?.[0]?.video_url||''}
}
