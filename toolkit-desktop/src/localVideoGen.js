// 桌面直连「AI 短视频·生成」：本地解密百炼 Key → 直接调阿里云 DashScope 万相异步生成。
// 走 tauri-plugin-http（无浏览器 CORS）；Key 只在本机、绝不经过我方服务器。产物是阿里云托管的
// 临时直链（图片/视频），前端拿到后展示 / 下载。与超清（走服务器 POP 中转）不同——这里是纯客户端直连。
//
// 统一「提交异步任务（X-DashScope-Async）→ 轮询 /tasks/{id} → 取产物」，对齐 localAsrCloud。
// ✅ 已实证（2026-07-11 真实 Key 联调）：文生视频产物在 output.video_url、文生图/图片编辑在
//   output.results[].url、任务状态 PENDING/RUNNING/SUCCEEDED；imageedit 的 function/base_image_url
//   入参有效。firstVideoUrl/imageUrls 的兼容取值保留，防云侧结构微调。

import { fetch } from '@tauri-apps/plugin-http'
import {
  VIDEO_GEN_BASE, IMAGE_PROCESS_MODEL, IMAGE_PROCESS_PATH,
  imageProcessFunc, buildImageProcessParams, buildImageProcessPrompt,
} from './modelCatalog'

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)) }
const POLL_MS = 3000
const TIMEOUT_MS = 12 * 60 * 1000

// —— 通用：提交异步任务，返回 task_id ——
async function submit(apiKey, path, body, onProgress) {
  if (!apiKey) throw new Error('未配置百炼 Key（请在「设置 · 模型设置」填写你的阿里百炼 API Key）')
  onProgress && onProgress('提交生成任务…')
  let r
  try {
    r = await fetch(VIDEO_GEN_BASE + path, {
      method: 'POST',
      headers: {
        Authorization: 'Bearer ' + apiKey,
        'Content-Type': 'application/json',
        'X-DashScope-Async': 'enable',
      },
      body: JSON.stringify(body),
    })
  } catch (e) {
    throw new Error('无法连接百炼服务：' + e)
  }
  if (r.status === 401 || r.status === 403) throw new Error('百炼 Key 无效或无权限')
  if (r.status === 429) throw new Error('百炼额度不足或触发限流')
  let data = {}
  try { data = await r.json() } catch (_) { throw new Error('百炼提交响应解析失败') }
  if (!r.ok) throw new Error('百炼提交失败（' + r.status + '）：' + (data.message || data.code || ''))
  const taskId = data.output && data.output.task_id
  if (!taskId) throw new Error('百炼未返回 task_id：' + (data.message || data.code || '请确认已开通对应模型'))
  return taskId
}

// —— 通用：轮询任务直到终态，返回 output（成功）——
async function poll(apiKey, taskId, onProgress) {
  const deadline = Date.now() + TIMEOUT_MS
  onProgress && onProgress('云端生成中…')
  while (true) {
    await sleep(POLL_MS)
    let out = {}
    try {
      const pr = await fetch(VIDEO_GEN_BASE + '/tasks/' + taskId, {
        method: 'GET', headers: { Authorization: 'Bearer ' + apiKey },
      })
      out = ((await pr.json()) || {}).output || {}
    } catch (_) { /* 网络抖动：下轮重查 */ }
    const st = String(out.task_status || '').toUpperCase()
    if (st === 'SUCCEEDED') return out
    if (st === 'FAILED' || st === 'CANCELED' || st === 'UNKNOWN') {
      const res0 = (out.results || [])[0] || {}
      const detail = [out.code || res0.code, out.message || res0.message || st].filter(Boolean).join(' ')
      throw new Error('百炼生成失败：' + detail)
    }
    if (Date.now() > deadline) throw new Error('百炼生成超时（>12 分钟），请稍后重试或换更短/更小的素材')
  }
}

// ── 进行中任务的本地留痕：生成要 1–3 分钟，用户中途关页面/关软件时，任务在云端继续跑且已计费。
// 把 task_id 存 localStorage，重进页面即可凭 /tasks/{id} 续轮询取回成片，避免「扣了费拿不到结果」。
const TASK_PREFIX = 'tk_gen_task_'
const TASK_TTL_MS = 30 * 60 * 1000   // 超过 30 分钟的旧任务不再恢复（多半已过期/失败）

export function saveTask(page, taskId, kind, mode = 'cyok') {
  // mode：任务发起时的 Key 模式（cyok 本机直连 / official 官方Key代理），恢复轮询按它选链路
  try { localStorage.setItem(TASK_PREFIX + page, JSON.stringify({ taskId, kind, mode, at: Date.now() })) } catch (_) { /* ignore */ }
}
export function clearTask(page) {
  try { localStorage.removeItem(TASK_PREFIX + page) } catch (_) { /* ignore */ }
}
export function loadTask(page) {
  try {
    const raw = localStorage.getItem(TASK_PREFIX + page)
    if (!raw) return null
    const t = JSON.parse(raw)
    if (!t.taskId || Date.now() - (t.at || 0) > TASK_TTL_MS) { clearTask(page); return null }
    return t
  } catch (_) { return null }
}

// 凭 task_id 续轮询（页面恢复用）：kind='video' 返回视频直链；kind='images' 返回图片直链数组。
export async function resumeTask({ apiKey, taskId, kind, onProgress }) {
  const out = await poll(apiKey, taskId, onProgress)
  if (kind === 'images') {
    const urls = imageUrls(out)
    if (!urls.length) throw new Error('任务完成但未取到图片直链')
    return urls
  }
  const url = firstVideoUrl(out)
  if (!url) throw new Error('任务完成但未取到视频直链')
  return url
}

// 从 output 里取第一个视频直链（兼容 video_url 与 results[].url/video_url）
function firstVideoUrl(out) {
  if (out && typeof out.video_url === 'string' && out.video_url) return out.video_url
  for (const res of (out && out.results) || []) {
    const u = res.video_url || res.url
    if (typeof u === 'string' && u) return u
  }
  return ''
}
// 从 output 里取所有图片直链
function imageUrls(out) {
  const urls = []
  for (const res of (out && out.results) || []) {
    const u = res.url || res.image_url
    if (typeof u === 'string' && u) urls.push(u)
  }
  return urls
}

// —— 文生视频 ——
// { apiKey, model, prompt, negativePrompt, size, duration, onProgress } → 成片视频直链
export async function textToVideo({ apiKey, model, prompt, negativePrompt, size, duration, onProgress, onTask }) {
  if (!model) throw new Error('请选择/填写视频模型')
  if (!prompt || !prompt.trim()) throw new Error('请填写画面提示词')
  const parameters = {}
  if (size) parameters.size = size
  // ⚠️ 不发 duration：万相2.x 固定输出时长、不支持自定义 duration（发了报 not supported）。
  const body = {
    model,
    input: { prompt: prompt.trim(), ...(negativePrompt && negativePrompt.trim() ? { negative_prompt: negativePrompt.trim() } : {}) },
    parameters,
  }
  const taskId = await submit(apiKey, '/services/aigc/video-generation/video-synthesis', body, onProgress)
  if (onTask) await onTask(taskId)
  const out = await poll(apiKey, taskId, onProgress)
  const url = firstVideoUrl(out)
  if (!url) throw new Error('生成完成但未取到视频直链（结果结构变化？请核对适配点）')
  return url
}

// —— 图生视频 ——
// { apiKey, model, imgUrl, prompt, size, duration, onProgress } → 成片视频直链
// imgUrl 需公网直链（由后端 ephemeral-upload 提供）。
export async function imageToVideo({ apiKey, model, imgUrl, prompt, size, duration, onProgress, onTask }) {
  if (!model) throw new Error('请选择/填写视频模型')
  if (!imgUrl) throw new Error('请先上传首帧图片')
  const parameters = {}
  if (size) parameters.size = size
  // ⚠️ 不发 duration：万相2.x 固定输出时长、不支持自定义 duration。
  const body = {
    model,
    input: { img_url: imgUrl, ...(prompt && prompt.trim() ? { prompt: prompt.trim() } : {}) },
    parameters,
  }
  const taskId = await submit(apiKey, '/services/aigc/video-generation/video-synthesis', body, onProgress)
  onTask && onTask(taskId)
  const out = await poll(apiKey, taskId, onProgress)
  const url = firstVideoUrl(out)
  if (!url) throw new Error('生成完成但未取到视频直链（结果结构变化？请核对适配点）')
  return url
}

// —— 文生图 ——
// { apiKey, model, prompt, negativePrompt, size, n, onProgress } → 图片直链数组
export async function textToImage({ apiKey, model, prompt, negativePrompt, size, n, onProgress, onTask }) {
  if (!model) throw new Error('请选择/填写图像模型')
  if (!prompt || !prompt.trim()) throw new Error('请填写画面提示词')
  const parameters = { n: Math.max(1, Math.min(Number(n) || 1, 4)) }
  if (size) parameters.size = size
  const body = {
    model,
    input: { prompt: prompt.trim(), ...(negativePrompt && negativePrompt.trim() ? { negative_prompt: negativePrompt.trim() } : {}) },
    parameters,
  }
  const taskId = await submit(apiKey, '/services/aigc/text2image/image-synthesis', body, onProgress)
  onTask && onTask(taskId)
  const out = await poll(apiKey, taskId, onProgress)
  const urls = imageUrls(out)
  if (!urls.length) throw new Error('生成完成但未取到图片直链（结果结构变化？请核对适配点）')
  return urls
}

// —— 视频延长 ——
// { apiKey, model, videoUrl, prompt, onProgress } → 延长后视频直链
// videoUrl 需公网直链（由后端 ephemeral-upload 提供）。
export async function videoExtend({ apiKey, model, videoUrl, prompt, onProgress, onTask }) {
  if (!model) throw new Error('请选择/填写视频模型')
  if (!videoUrl) throw new Error('请先上传要延长的视频')
  const body = {
    model,
    input: { video_url: videoUrl, ...(prompt && prompt.trim() ? { prompt: prompt.trim() } : {}) },
    parameters: {},
  }
  // ⚠️ 适配点：视频延长的具体 path/字段以百炼文档为准，这里沿用视频合成任务通道
  const taskId = await submit(apiKey, '/services/aigc/video-generation/video-synthesis', body, onProgress)
  onTask && onTask(taskId)
  const out = await poll(apiKey, taskId, onProgress)
  const url = firstVideoUrl(out)
  if (!url) throw new Error('生成完成但未取到视频直链（结果结构变化？请核对适配点）')
  return url
}

// —— AI 图片编辑（万相图像编辑 imageedit：指令改图 / 去水印 / 扩图 / 高清放大 / 局部重绘）——
// { apiKey, model, func, baseImageUrl, prompt, maskImageUrl, onProgress } → 编辑后图片直链数组
// baseImageUrl / maskImageUrl 需公网直链（由后端 ephemeral-upload 提供）。
export async function submitImageEditTask({ apiKey, model, func, baseImageUrl, prompt, maskImageUrl, onProgress }) {
  if (!baseImageUrl) throw new Error('请先上传要编辑的图片')
  const input = { function: func || 'description_edit', base_image_url: baseImageUrl }
  if (prompt && prompt.trim()) input.prompt = prompt.trim()
  if (maskImageUrl) input.mask_image_url = maskImageUrl
  const body = { model: model || 'wanx2.1-imageedit', input, parameters: { n: 1 } }
  const taskId = await submit(apiKey, '/services/aigc/image2image/image-synthesis', body, onProgress)
  return { task_id: taskId }
}

export async function imageEdit(opts) {
  const { apiKey, onProgress, onTask } = opts
  const { task_id: taskId } = await submitImageEditTask(opts)
  if (onTask) await onTask(taskId)
  const out = await poll(apiKey, taskId, onProgress)
  const urls = imageUrls(out)
  if (!urls.length) throw new Error('编辑完成但未取到图片直链（结果结构变化？请核对适配点）')
  return urls
}

export async function queryImageTask({apiKey,taskId}) {
  if (!apiKey) throw new Error('原模式缺少本机 Key')
  const response=await fetch(VIDEO_GEN_BASE+'/tasks/'+encodeURIComponent(taskId),{method:'GET',headers:{Authorization:'Bearer '+apiKey}})
  if(!response.ok)throw new Error('原图片任务查询失败（'+response.status+'）')
  const output=(await response.json()).output||{}
  return {...output,image_urls:imageUrls(output)}
}

// —— 产品图处理（万相通用图像编辑全 10 种 function）——
// 与上面的 imageEdit 同一个云侧接口，区别在于：功能目录全开、按 function 下发生效参数、
// prompt 必填兜底、固定出 1 张。目录/规整规则见 modelCatalog 的 IMAGE_PROCESS_*。
// { apiKey, func, baseImageUrl, maskImageUrl, prompt, params, onProgress, onTask } → 图片直链数组
export async function imageProcess({ apiKey, func, baseImageUrl, maskImageUrl, prompt, params, onProgress, onTask }) {
  if (!baseImageUrl) throw new Error('请先选择要处理的产品图')
  const cfg = imageProcessFunc(func)
  if (cfg.needMask && !maskImageUrl) throw new Error(`「${cfg.label}」需要上传涂白蒙版图（白色=要改的区域）`)
  if (cfg.needPrompt && !(prompt || '').trim()) throw new Error(`「${cfg.label}」需要填写处理指令`)
  const input = {
    function: cfg.value,
    base_image_url: baseImageUrl,
    prompt: buildImageProcessPrompt(cfg.value, prompt),
  }
  if (maskImageUrl) input.mask_image_url = maskImageUrl
  const body = { model: IMAGE_PROCESS_MODEL, input, parameters: buildImageProcessParams(cfg.value, params) }
  const taskId = await submit(apiKey, IMAGE_PROCESS_PATH, body, onProgress)
  onTask && onTask(taskId)
  const out = await poll(apiKey, taskId, onProgress)
  const urls = imageUrls(out)
  if (!urls.length) throw new Error('处理完成但未取到图片直链（结果结构变化？请核对适配点）')
  return urls
}
