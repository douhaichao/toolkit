export async function uploadTranscriptVideo(file, deps = {}) {
  if (!file) throw new Error('未选择视频')
  const createUpload = deps.createUpload
  const completeUpload = deps.completeUpload
  const put = deps.put || fetch
  if (!createUpload || !completeUpload) throw new Error('上传服务不可用')
  const created = await createUpload({
    filename:file.name,
    size_bytes:file.size,
    content_type:file.type || 'application/octet-stream',
  })
  const response = await put(created.put_url, {
    method:'PUT',
    headers:{ ...(created.headers || {}) },
    body:file,
  })
  if (!response?.ok) throw new Error(`视频直传失败（HTTP ${response?.status || 0}）`)
  return completeUpload(created.file_id)
}
