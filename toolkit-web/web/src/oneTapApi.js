// 一键成片 API（/api/v1/editor/one-tap*）。三端共用同一套后端契约。
//
// ⚠️ **必须先 quote 再 submit**。单镜文生视频 2.5 元，15 秒片子 6 镜就是 15 元，
// 是全站最贵的一条链路。直接 submit 而不弹确认框 = 用户扣完才知道花了多少，
// 违反全站「扣费前必须明示金额」的红线。
import api from './api'

/** 询价。返回 {duration, shots, aiShots, breakdown, total, balance, enough, needMember} */
export const oneTapQuote = (payload) =>
  api.post('/api/v1/editor/one-tap/quote', payload).then(r => r.data.data)

/** 提交。返回编排任务 {id, status, stage, progress}；末尾会另起一条渲染任务 */
export const oneTapSubmit = (payload) =>
  api.post('/api/v1/editor/one-tap', payload).then(r => r.data.data.job)

/** 轮询任务状态。编排任务与渲染任务共用这个接口 */
export const renderJob = (id) =>
  api.get(`/api/v1/editor/renders/${id}`).then(r => r.data.data.job)

/** 我的成片 */
export const renderJobs = (params = {}) =>
  api.get('/api/v1/editor/renders', { params }).then(r => r.data.data)

/** 取产物直链（会员门禁在这个接口里判，列表接口不给 url） */
export const renderDownload = (id) =>
  api.get(`/api/v1/editor/renders/${id}/download`).then(r => r.data.data)

/** 三种创作方式。与后端 one_tap.MODE_* 一一对应，别在前端另起名字 */
export const MODES = [
  { value: 'workshop', label: '直接写', hint: '一句话说清你的产品或主题，AI 帮你写' },
  { value: 'imitate', label: '参考爆款', hint: '粘一条爆款的文案，仿它的风格重新创作' },
  { value: 'manual', label: '已有文案', hint: '稿子写好了，直接拿来生成画面' },
]

/** 时长档位。默认 15 秒 —— 30 秒要 30 元，不能拿最贵的当默认 */
export const DURATIONS = [
  { value: 15, label: '15 秒', hint: '约 6 个镜头' },
  { value: 30, label: '30 秒', hint: '约 12 个镜头' },
  { value: 60, label: '60 秒', hint: '约 12 个镜头' },
]
