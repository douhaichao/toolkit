// 作品广场 API（/api/v1/showcase/*）。
// 广场浏览不需要登录；发布与点赞要登录。发布必须用户主动勾选 consent。
import api from './api'

const unwrap = (r) => r.data.data

export const scFeed = (params = {}) =>
  api.get('/api/v1/showcase/feed', { params }).then(unwrap)
export const scItem = (id) => api.get(`/api/v1/showcase/items/${id}`).then(unwrap)
export const scLike = (id) => api.post(`/api/v1/showcase/items/${id}/like`).then(unwrap)

export const scPublish = (payload) => api.post('/api/v1/showcase/publish', payload).then(unwrap)
export const scMine = () => api.get('/api/v1/showcase/mine').then(unwrap)
export const scWithdraw = (id) => api.post(`/api/v1/showcase/items/${id}/withdraw`).then(unwrap)

export const scAdminItems = (params = {}) =>
  api.get('/api/v1/showcase/admin/items', { params }).then(unwrap)
export const scAdminReview = (id, action, reason = '') =>
  api.post(`/api/v1/showcase/admin/items/${id}/review`, { action, reason }).then(unwrap)

export const SC_STATUS = {
  pending: { label: '待审核', type: 'warning' },
  approved: { label: '已上架', type: 'success' },
  rejected: { label: '未通过', type: 'danger' },
  offline: { label: '已下架', type: 'info' },
}

export function fmtDuration(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}
