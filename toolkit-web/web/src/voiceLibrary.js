// 音色库客户端：/api/voice-library/*（样本上传 / 列表 / 复刻 / 删除）。
import api from './api'

export async function listVoices() {
  return (await api.get('/api/voice-library')).data   // { rows, total }
}

export async function uploadSample(file, name, onProgress) {
  const form = new FormData()
  form.append('file', file)
  form.append('name', name || '')
  return (await api.post('/api/voice-library/samples', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (e) => { if (onProgress && e.total) onProgress(Math.round((e.loaded / e.total) * 100)) },
  })).data
}

export async function enrollVoice(id) {
  return (await api.post('/api/voice-library/' + id + '/enroll')).data   // { voice_id, cached, cost }
}

export async function deleteVoice(id) {
  return (await api.delete('/api/voice-library/' + id)).data
}
