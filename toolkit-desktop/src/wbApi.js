// 爆款工作台（桌面端）：复用网页端同一套后端 /api/wb/*，桌面只做客户端。
//
// ⚠️ 与其它 AI 功能不同，本功能**没有 CYOK 通道**：Prompt 模板是平台资产、在服务端组装并调用，
// 客户端拿不到模板原文。所以无论用户当前是「官方Key 代理」还是「自己的 Key(CYOK)」，
// 爆款工作台一律走平台代理、按 chat 口径实时扣余额——扣费确认框必须无条件弹，
// 不能像 cloudGen.confirmGenCost 那样在 CYOK 模式下直接放行（那会导致「以为不花钱、其实扣了」）。

import { ElMessageBox } from './i18n/messages.js'
import { api } from './api'
import { proxyQuote } from './proxyGen'
import { t } from './i18n/index.js'

// ---------- 素材 ----------
// 注：/api/wb/hot（今日热点）已随付费聚合数据商通道停用，服务端恒返回 enabled:false，
//     客户端封装一并删除。
export const wbItems = (q = {}) => api.get('/api/wb/items', {
  platform: q.platform || '', keyword: q.keyword || '',
  page: q.page || 1, page_size: q.pageSize || 12,
})                                                                       // { items, total }
export const wbItem = (id) => api.get(`/api/wb/items/${id}`)             // { item }
export const wbDeleteItem = (id) => api.del(`/api/wb/items/${id}`)
export const wbExtractText = (id) => api.post(`/api/wb/items/${id}/extract-text`)
export const wbImportUrl = (url, extractText = false) =>
  api.post('/api/wb/import/url', { url, extract_text: !!extractText })   // { item, note? }
export const wbImportText = (title, content) =>
  api.post('/api/wb/import/text', { title, content, platform: 'manual' })

// ---------- 模板 / 配置 ----------
export const wbTemplates = () => api.get('/api/wb/templates')            // { templates:[{key,name,output_rules}] }
export const wbConfig = () => api.get('/api/wb/config')                  // { models, default_model, import_daily_limit }
export const wbStyles = () => api.get('/api/wb/styles')                  // { styles:[...] }

// ---------- 创作 ----------
export const wbCreate = (body) => api.post('/api/wb/creations', body)    // { creation, version }
export const wbCreations = (page = 1, pageSize = 20) =>
  api.get('/api/wb/creations', { page, page_size: pageSize })
export const wbCreation = (cid) => api.get(`/api/wb/creations/${cid}`)   // { creation(with versions) }
export const wbRefine = (cid, parentVersionId, instruction, model) =>
  api.post(`/api/wb/creations/${cid}/refine`, {
    parent_version_id: parentVersionId, instruction, model: model || '',
  })

// 生成模式：与后端 MODES 对齐（single 单条改写 / fusion 融合 / imitate 仿写）
export const WB_MODES = [
  { key: 'single', label: '单条改写', hint: '基于 1 条素材重新创作', need: (n) => n === 1 },
  { key: 'fusion', label: '融合创作', hint: '综合多条素材写成 1 篇', need: (n) => n >= 2 },
  { key: 'imitate', label: '一键仿写', hint: '学它的写法，写我的主题', need: (n) => n === 1 || n === 2 },
]

export const PLATFORM_NAME = {
  news: '热点引用', xhs: '小红书', douyin: '抖音', bilibili: 'B站',
  kuaishou: '快手', manual: '手动粘贴', wxvideo: '视频号',
}

/**
 * 扣费确认（无条件）：向服务端要 chat 口径的权威报价并弹框。
 * 返回 { ok, reason }；用户取消返回 { ok:false } 且不带 reason（页面静默）。
 */
export async function confirmWbCost(model) {
  let q
  try {
    q = await proxyQuote('chat', { model })
  } catch (e) {
    return { ok: false, reason: e.message || '获取报价失败，请稍后重试' }
  }
  if (!q.enabled) return { ok: false, reason: '平台 AI 能力暂未开放，请稍后再试或联系客服' }
  if (!q.key_configured) return { ok: false, reason: '官方 Key 未配置，请联系客服' }
  if (!q.enough) {
    return { ok: false, reason: `余额不足：本次最多 ¥${q.total.toFixed(2)}，当前余额 ¥${q.total_balance.toFixed(2)}，请到网页端「余额与账单」充值` }
  }
  try {
    await ElMessageBox.confirm(
      t('将预扣 ¥{amount}（上限），按实际用量结算、超出部分自动退回。', { amount: q.total.toFixed(2) }) + '\n' +
      t('当前余额 ¥{balance}。', { balance: q.total_balance.toFixed(2) }) + '\n\n' +
      t('爆款工作台的写作模板在平台服务端，本功能统一走平台代理计费（不使用你自己的 Key）。'),
      '扣费确认 · AI 文案',
      { confirmButtonText: '确认并生成', cancelButtonText: '取消', type: 'warning' })
    return { ok: true }
  } catch (_) {
    return { ok: false }
  }
}
