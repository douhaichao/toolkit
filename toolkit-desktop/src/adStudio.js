import { t as translate } from './i18n/index.js'
// 广告成片工坊（桌面端）：行业样板库（服务端业务数据，登录态）+ 风格化选题 → 交给「一键成片」流水线。
//
// 分工（spec: desktop-ad-studio）：
//   - 样板库 / 脚本骨架等业务数据一律走服务端 /api/ads/*（getBaseUrl + Bearer token）；
//   - 生成密集型调用（脚本/画面/配音）不在本模块发生 —— 统一交给 autoProduce.js，
//     由 keyMode（CYOK 本地 Key 直连 / official 走 /api/proxy/*）分流，本模块零重复实现。
// 交接方式沿用两端既有「sessionStorage 一次性预填」约定（同 dh_script_prefill 模式）。

import { getBaseUrl, getToken } from './config'

const PREFILL_KEY = 'ads_produce_prefill'

async function get(path, query) {
  let url = getBaseUrl() + path
  if (query) {
    const q = new URLSearchParams(query).toString()
    if (q) url += '?' + q
  }
  const headers = {}
  const t = getToken()
  if (t) headers.Authorization = 'Bearer ' + t
  let r
  try {
    r = await fetch(url, { headers })
  } catch (e) {
    throw new Error(`无法连接后端（${getBaseUrl()}）：${e}`)
  }
  if (!r.ok) {
    let detail = ''
    try { detail = (await r.json()).detail || '' } catch {}
    throw new Error(detail || `请求失败（HTTP ${r.status}）`)
  }
  return r.json()
}

export const adsIndustries = () => get('/api/ads/industries').then((d) => d.industries || [])
export const adsTemplates = (industryId = 0) =>
  get('/api/ads/templates', { industry_id: industryId || 0 }).then((d) => d.templates || [])
export const adsTemplateDetail = (id) => get(`/api/ads/templates/${id}`).then((d) => d.template)

// 网页端做好的工程（脚本 + 分镜已定稿）：桌面端直接拉过来出片，省掉重复生成的钱
export const adsProjects = () => get('/api/ads/projects').then((d) => d.projects || [])
export const adsProjectDetail = (id) => get(`/api/ads/projects/${id}`).then((d) => d.project)

// ---- DNA → 风格化选题（brief）----
// 一键成片的脚本 prompt 吃「选题/产品与卖点」自由文本；把样板 DNA 转成明确的写作指令
// 拼进 brief，两种 keyMode 下（本地 localAdScript / 代理 proxyChat）同样生效。
const R = { slow: '舒缓', medium: '中速', fast: '快节奏、短句密集' }
const N = {
  pain_point_solve: '先抛痛点再给解决方案', product_showcase: '直给产品展示', story: '小剧情叙事',
  testimonial: '真实口碑见证', comparison: '对比测评', tutorial: '教程演示', trend_hook: '热点借势开场',
}

export function buildStyledBrief(productDesc, dna, { industryName = '', imitateText = '' } = {}) {
  const parts = []
  if (imitateText) {
    parts.push(`【仿写素材】以下是参考视频的口播文案，请以它的主题与信息点为素材重新创作（不得连续 15 字与原文相同）：\n${imitateText.trim()}`)
  } else {
    parts.push(`【产品/店铺】${String(productDesc || '').trim()}`)
  }
  if (industryName) parts.push(`【行业】${industryName}`)
  if (dna && typeof dna === 'object') {
    const styleBits = []
    if (dna.narrative_model && N[dna.narrative_model]) styleBits.push(`叙事结构：${N[dna.narrative_model]}`)
    if (dna.rhythm && R[dna.rhythm]) styleBits.push(`节奏：${R[dna.rhythm]}`)
    if (dna.hook_pattern) styleBits.push(`开头钩子：${dna.hook_pattern}`)
    if (dna.tone) styleBits.push(`语气人设：${dna.tone}`)
    if (styleBits.length) parts.push(`【风格要求】${styleBits.join('；')}`)
  }
  return parts.join('\n')
}

// ---- 与「一键成片」的一次性交接 ----
export function sendToAutoProduce({ brief, durationHint }) {
  sessionStorage.setItem(PREFILL_KEY, JSON.stringify({
    brief: String(brief || ''),
    durationHint: durationHint || '15-30秒',
  }))
}

// 已定稿的工程直接交接：带上分镜，一键成片跳过「AI 写脚本」这一步（不重复花钱）。
// shots 结构对齐 autoProduce.buildShots 的产物（index/text/seconds/prompt/…）。
export function sendProjectToAutoProduce(project) {
  const sb = Array.isArray(project.storyboard_json) ? project.storyboard_json : []
  const shots = sb.map((s, i) => ({
    index: i + 1,
    text: String(s.subtitle || '').trim(),
    seconds: Number(s.seconds) || 0,
    prompt: String(s.visual || '').trim(),
    clipUrl: '', clipLocal: '', status: 'idle', error: '',
  }))
  const fullScript = shots.map((s) => s.text).filter(Boolean).join('')
  const totalSeconds = Math.round(shots.reduce((a, s) => a + (s.seconds || 0), 0))
  sessionStorage.setItem(PREFILL_KEY, JSON.stringify({
    brief: `【来自网页端工程】${project.project_name || ''}`,
    durationHint: totalSeconds > 45 ? '60-90秒' : (totalSeconds > 25 ? '30-60秒' : '15-30秒'),
    project: {
      id: project.id,
      name: project.project_name || '',
      shots,
      // 分句用于 SRT 时间轴：分镜本身就是按镜切好的口播
      sentences: shots.map((s, i) => ({ index: i + 1, text: s.text, seconds: s.seconds })),
      fullScript,
      totalSeconds,
      audioUrl: project.audio_url || '',
    },
  }))
}

export function takeAutoProducePrefill() {
  const raw = sessionStorage.getItem(PREFILL_KEY)
  if (!raw) return null
  sessionStorage.removeItem(PREFILL_KEY)
  try { return JSON.parse(raw) } catch { return null }
}

// 样板卡片上的 DNA 摘要标签
export function dnaBriefTags(dnaBrief) {
  if (!dnaBrief) return []
  const tags = []
  if (dnaBrief.narrative_model && N[dnaBrief.narrative_model]) tags.push(translate(N[dnaBrief.narrative_model]))
  if (dnaBrief.rhythm && R[dnaBrief.rhythm]) tags.push(translate(R[dnaBrief.rhythm]))
  if (dnaBrief.tone) tags.push(dnaBrief.tone)
  return tags
}
