// 广告成片工坊 API 封装（/api/ads/*）。后端：app/tools/ad_studio/。
// 会员门禁：生成类接口 403 时由页面引导开通会员（store.openPlan()）。
import api from './api'

// ---- 用户侧 ----
export const adsIndustries = () => api.get('/api/ads/industries').then(r => r.data.industries)
export const adsTemplates = (industryId = 0) =>
  api.get('/api/ads/templates', { params: { industry_id: industryId || 0 } }).then(r => r.data.templates)
export const adsTemplateDetail = (id) => api.get(`/api/ads/templates/${id}`).then(r => r.data.template)

export const adsParseStyle = (payload) => api.post('/api/ads/style/parse', payload).then(r => r.data)
export const adsAdScript = (payload) => api.post('/api/ads/script/ad', payload).then(r => r.data)
export const adsImitate = (payload) => api.post('/api/ads/script/imitate', payload).then(r => r.data)
export const adsStoryboard = (payload) => api.post('/api/ads/storyboard', payload).then(r => r.data)

export const adsProjects = () => api.get('/api/ads/projects').then(r => r.data.projects)
export const adsProjectDetail = (id) => api.get(`/api/ads/projects/${id}`).then(r => r.data.project)
export const adsProjectCreate = (payload) => api.post('/api/ads/projects', payload).then(r => r.data.project)
export const adsProjectUpdate = (id, payload) => api.put(`/api/ads/projects/${id}`, payload).then(r => r.data.project)
export const adsProjectDelete = (id) => api.delete(`/api/ads/projects/${id}`).then(r => r.data)

// 广告工程 → 剪辑器时间轴骨架（每镜一个空占位槽 + 对齐字幕轨），随后填素材即可导出
export const editorFromAdProject = (adProjectId) =>
  api.post('/api/v1/editor/projects/from-script', { ad_project_id: adProjectId })
    .then(r => r.data.data.project)

// ---- 运营侧 ----
export const adsAdminIndustries = () => api.get('/api/ads/admin/industries').then(r => r.data.industries)
export const adsAdminIndustryCreate = (payload) => api.post('/api/ads/admin/industries', payload).then(r => r.data)
export const adsAdminIndustryUpdate = (id, payload) => api.put(`/api/ads/admin/industries/${id}`, payload).then(r => r.data)
export const adsAdminTemplates = (params = {}) =>
  api.get('/api/ads/admin/templates', { params }).then(r => r.data.templates)
export const adsAdminTemplateCreate = (payload) => api.post('/api/ads/admin/templates', payload).then(r => r.data.template)
export const adsAdminTemplateUpdate = (id, payload) => api.put(`/api/ads/admin/templates/${id}`, payload).then(r => r.data.template)
export const adsAdminReparse = (id) => api.post(`/api/ads/admin/templates/${id}/reparse`).then(r => r.data.template)
export const adsAdminSeedPack = () => api.post('/api/ads/admin/seed-pack').then(r => r.data)

// ---- 展示辅助 ----
export const DNA_LABELS = {
  rhythm: { slow: '慢节奏', medium: '中速', fast: '快节奏' },
  narrative_model: {
    pain_point_solve: '痛点解决', product_showcase: '产品展示', story: '剧情叙事',
    testimonial: '口碑见证', comparison: '对比测评', tutorial: '教程演示', trend_hook: '热点借势',
  },
  bgm_emotion: {
    healing: '治愈', exciting: '燃/激昂', urgent: '紧迫促销', warm: '温暖',
    funny: '搞笑', epic: '大气', none: '无 BGM',
  },
  color_style: { warm: '暖色调', cold: '冷色调', bright: '明亮', dark: '暗调', natural: '自然' },
  subtitle_layout: { center: '中部字幕', bottom: '底部字幕', top: '顶部字幕', none: '无字幕' },
}
export function dnaLabel(key, val) {
  return (DNA_LABELS[key] && DNA_LABELS[key][val]) || val || '—'
}
// 口播全文：脚本 segments 拼接（工坊模式）或仿写 voiceover
export function scriptVoiceover(script) {
  if (!script) return ''
  if (Array.isArray(script.segments)) return script.segments.map(s => s.voiceover || '').join('\n')
  return script.voiceover || ''
}
