// 浏览器媒体 I/O：文件选取 + 上传取公网直链 + 产物下载。
// 取代桌面端 Tauri 文件命令。生成类输入统一走 /api/video-rewrite/ephemeral-upload（24h 临时区）。
// ⚠ 需长期保存的样本（如音色）不走这里，由对应功能各自的永久 OSS 目录处理。
import api from './api'

// 弹系统文件选择框，返回 File（取消返回 null）。accept 如 'image/*' / 'video/*' / 'audio/*'。
export function pickFile(accept = '') {
  return new Promise((resolve) => {
    const input = document.createElement('input')
    input.type = 'file'
    if (accept) input.accept = accept
    input.onchange = () => resolve((input.files && input.files[0]) || null)
    input.oncancel = () => resolve(null)
    input.click()
  })
}

// 多选版：返回 File 数组（取消返回空数组）。数字人图片附件不限张数，一次可以选一批。
export function pickFiles(accept = '') {
  return new Promise((resolve) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.multiple = true
    if (accept) input.accept = accept
    input.onchange = () => resolve([...(input.files || [])])
    input.oncancel = () => resolve([])
    input.click()
  })
}


// 上传到 OSS 临时区，返回 { url, name, size, expires_hours }。
// opts: { maxMb?, onProgress?(0-100) }
export async function uploadEphemeral(file, opts = {}) {
  if (!file) throw new Error('未选择文件')
  if (opts.maxMb && file.size > opts.maxMb * 1024 * 1024) {
    throw new Error(`文件超过大小上限（${opts.maxMb}MB）`)
  }
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post('/api/video-rewrite/ephemeral-upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (e) => {
      if (opts.onProgress && e.total) opts.onProgress(Math.round((e.loaded / e.total) * 100))
    },
  })
  return data
}

// 选文件 + 上传一步到位。
export async function pickAndUpload(accept, opts = {}) {
  const file = await pickFile(accept)
  if (!file) return null
  const imageInfo = opts.validateFile ? await opts.validateFile(file) : undefined
  return { file, ...(await uploadEphemeral(file, opts)), ...(imageInfo ? { imageInfo } : {}) }
}

// 通过浏览器下载一个直链（web 无本地目录写入，交给浏览器原生下载）。
export function downloadUrl(url, filename = '') {
  const a = document.createElement('a')
  a.href = url
  if (filename) a.download = filename
  a.target = '_blank'
  a.rel = 'noopener'
  document.body.appendChild(a)
  a.click()
  a.remove()
}
