// 一键发布 · AI 写文案：把用户填的零散信息（选题/卖点、已有标题正文、素材文件名）
// 交给大模型，写成一条「像真人随手发的」笔记（标题 + 正文 + 话题），回填到发布表单。
//
// 按 keyMode 分流，与站内其它 AI 功能一致：
//   official（官方Key·代理） → proxyChat，服务端签名、按 token 计费；
//   cyok（自己的Key，默认）  → 本机直连阿里百炼 /chat/completions，Key 只在本机。

import { chat } from './localAI'
import { proxyChat } from './proxyGen'
import { isOfficialMode } from './keyMode'
import { getSecret } from './localKeys'
import { LLM_CATALOG } from './modelCatalog'

const QWEN = LLM_CATALOG.qwen

// 写文案用的默认模型（中级档即可，够用且便宜）。代理模式的扣费报价也用它。
export const COPY_MODEL = QWEN.models.find((m) => m.level === '中级')?.id || QWEN.models[0].id

// 可选风格：影响语气，不影响「像真人」这条底线。
export const COPY_STYLES = [
  { id: 'zhongcao', label: '种草分享', hint: '自己用过之后推荐给朋友的口吻' },
  { id: 'riji', label: '日常记录', hint: '流水账式记录，情绪真实、不推销' },
  { id: 'ceping', label: '测评对比', hint: '摆事实讲优缺点，缺点也要说' },
  { id: 'jiaocheng', label: '教程干货', hint: '一步步说清怎么做，可用序号' },
  { id: 'tucao', label: '踩坑吐槽', hint: '先说踩了什么坑，再给建议' },
]

const PLATFORM_TONE = {
  xiaohongshu:
    '平台是小红书：第一人称，像跟闺蜜/朋友讲话，可以有点小情绪和碎碎念；正文可分段，允许少量口头语。',
  douyin:
    '平台是抖音：更短更直给，前两句就要把最有用的信息抛出来；正文比小红书更精炼，别铺垫。',
}

// —— 核心提示词 ——
// 目标是「去 AI 味」：AI 腔的典型特征是书面连接词、营销黑话、整齐排比、emoji 轰炸、
// 每句一样长。下面把这些逐条列成禁令，比笼统说「口语化一点」有效得多。
function buildSystem(platform, style) {
  const tone = PLATFORM_TONE[platform] || PLATFORM_TONE.xiaohongshu
  const s = COPY_STYLES.find((x) => x.id === style)
  return `你就是这条笔记的博主本人，不是替人写稿的文案。用户给你一些零散信息，你要把它写成一条你自己会发出去的笔记。

${tone}
${s ? `这条的风格：${s.label}——${s.hint}。` : ''}

【怎么写才像真人】
1. 第一人称、日常口语，像随手发朋友圈。句子有长有短，允许「真的」「就是」「我发现」「说实话」这类口头语。
2. 写具体的东西：具体场景、具体动作、具体时间/数量、具体感受。少用形容词堆砌，多用细节。
3. 可以有一点不完美：一句话说一半再补一句、先说结论再解释，都比工整更真。

【绝对不许出现（这些一眼就是 AI 写的）】
- 书面连接：「在这个…的时代」「随着…的发展」「不仅…而且…」「综上所述」「总而言之」「让我们一起」。
- 营销黑话：「赋能」「助力」「打造」「开启」「解锁」「沉浸式」「一站式」「全方位」「极致体验」「不容错过」「必入」。
- 整齐的排比句、对仗句，以及每段字数都差不多的结构。
- emoji 和感叹号轰炸：全文 emoji 不超过 3 个，感叹号不超过 2 个。
- 空话式的标题党（「震惊」「99% 的人都不知道」）。

【底线】
- 不编造用户没提供的事实：价格、成分、效果数据、品牌背书，用户没说就不要写。
- 不用绝对化用语（最好、第一、100%、根治），这在广告法里是违规的。
- 用户给的信息如果很少，就把它写小、写实，不要靠瞎编凑字数。

【输出】
标题不超过 20 字，要带具体信息，别写空话。
正文 ${platform === 'douyin' ? '80-200' : '120-300'} 字，分 2-4 段，段与段之间空一行。
话题 4-8 个，用平台上真有人搜的词，不要带 # 号。

严格按下面格式输出，不要解释、不要 markdown、不要多余空行：
【标题】一行标题
【正文】
正文第一段

正文第二段
【话题】词1,词2,词3`
}

function buildUser({ brief, title, body, tags, fileNames }) {
  const parts = []
  if (brief && brief.trim()) parts.push(`我想说的：${brief.trim()}`)
  if (title && title.trim()) parts.push(`我已经写的标题（可改）：${title.trim()}`)
  if (body && body.trim()) parts.push(`我已经写的正文（可改）：${body.trim()}`)
  if (tags && tags.length) parts.push(`我想带的话题：${tags.join('、')}`)
  if (fileNames && fileNames.length) {
    const show = fileNames.slice(0, 8).join('、')
    parts.push(
      `这次要发的素材共 ${fileNames.length} 个，文件名：${show}${fileNames.length > 8 ? ' 等' : ''}` +
        '（文件名只是参考，看不出内容就忽略，别把文件名写进文案）'
    )
  }
  if (!parts.length) return '帮我写一条笔记。'
  return parts.join('\n')
}

// 解析模型输出 → { title, body, tags[] }。格式跑偏时尽量兜底，不让用户白花一次钱。
export function parseCopy(raw) {
  const text = String(raw || '').replace(/\r\n/g, '\n').trim()
  if (!text) return { title: '', body: '', tags: [] }

  const pick = (label, next) => {
    const re = new RegExp(`【${label}】\\s*([\\s\\S]*?)(?=【(?:${next})】|$)`)
    const m = text.match(re)
    return m ? m[1].trim() : ''
  }
  let title = pick('标题', '正文|话题')
  let body = pick('正文', '话题')
  const tagLine = pick('话题', '标题|正文')

  // 兜底：模型没按格式输出 → 首行当标题，其余当正文，从全文里捞 #标签。
  if (!title && !body) {
    const lines = text.split('\n').filter((l) => l.trim())
    title = (lines[0] || '').replace(/^#+\s*/, '').trim()
    body = lines.slice(1).join('\n').trim()
  }

  let tags = tagLine
    .split(/[,，、\s#]+/)
    .map((t) => t.trim())
    .filter(Boolean)
  if (!tags.length) tags = (text.match(/#([^\s#,，]{1,12})/g) || []).map((t) => t.slice(1))

  // 标题超长会被平台截断，这里先截到 20 字并去掉包裹的引号。
  title = title.replace(/^[「『"'《]|[」』"'》]$/g, '').slice(0, 20)
  // 正文里如果模型又把话题写了一遍，去掉尾部 # 行，避免和话题栏重复。
  body = body.replace(/\n*(?:#[^\s#]+[ \t]*)+$/, '').trim()

  return { title, body, tags: tags.slice(0, 8) }
}

// 生成文案。参数：{ platform, style, brief, title, body, tags, fileNames, model }
// 返回 { title, body, tags[], raw }。调用方负责先做 Key 校验 / 代理模式扣费确认。
export async function generateCopy({
  platform = 'xiaohongshu',
  style = 'zhongcao',
  brief = '',
  title = '',
  body = '',
  tags = [],
  fileNames = [],
  model,
}) {
  const system = buildSystem(platform, style)
  const user = buildUser({ brief, title, body, tags, fileNames })
  const mdl = model || COPY_MODEL

  let raw = ''
  if (isOfficialMode()) {
    raw = await proxyChat({ model: mdl, system, user, temperature: 0.95, note: '一键发布·写文案' })
  } else {
    const apiKey = await getSecret('key_qwen')
    if (!apiKey) throw new Error('请先在「设置 · 模型设置」填写你的阿里百炼 API Key，或切换为官方Key代理模式')
    // 温度调高一点：太低会写出四平八稳的「AI 腔」。
    raw = await chat({ baseUrl: QWEN.base_url, apiKey, model: mdl, system, user, temperature: 0.95 })
  }
  if (!raw) throw new Error('模型未返回内容，请重试')
  const parsed = parseCopy(raw)
  if (!parsed.title && !parsed.body) throw new Error('模型返回格式异常，请重试')
  return { ...parsed, raw }
}
