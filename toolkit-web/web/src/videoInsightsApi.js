import api from './api.js'
const base = '/api/video-insights'
export const getInsightCapabilities = () => api.get(`${base}/capabilities`).then(r => r.data)
export const insightQuotePath = retryJobId => `${base}/quotes${retryJobId == null ? '' : `?retry_job_id=${encodeURIComponent(retryJobId)}`}`
export const quoteInsight = (input, retryJobId = null) => api.post(insightQuotePath(retryJobId), input).then(r => r.data)
export const createInsightJob = input => api.post(`${base}/jobs`, input).then(r => r.data)
export const getInsightJob = id => api.get(`${base}/jobs/${encodeURIComponent(id)}`).then(r => r.data)
export const listInsightJobs = () => api.get(`${base}/jobs?limit=30`).then(r => r.data.rows || [])
export const retryInsightJob = (id, input) => api.post(`${base}/jobs/${encodeURIComponent(id)}/retry`, input).then(r => r.data)
export const createTranscriptUpload = input => api.post(`${base}/uploads`, input).then(r => r.data)
export const completeTranscriptUpload = id => api.post(`${base}/uploads/${encodeURIComponent(id)}/complete`, {}).then(r => r.data)
