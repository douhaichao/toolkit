// 桌面直连「AI 广告脚本生成」（文档模块一）：本地解密阿里云百炼（DashScope）Key →
// 调通义千问文本生成，输出结构化广告口播脚本（总时长 / 分句 / 分片建议），本地代码解析。
// Key 只在本机，绝不经过我方服务器。走 tauri-plugin-http（无浏览器 CORS）。
//
// 接口：POST https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation
// ⚠️ 适配点：确切 model id / 返回字段以 DashScope 控制台文档为准（下方解析做了容错）。

import { fetch } from '@tauri-apps/plugin-http'

const GEN_URL = 'https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation'

// 固定强制 Prompt（文档 3.3，核心，不可修改）：保证输出可被代码解析。
export const AD_SCRIPT_SYSTEM_PROMPT = `你是专业短视频商业广告口播脚本师，严格按照【正常真人说话语速：每秒3~4个汉字】生成广告脚本。
任务：根据用户提供的产品、卖点、需求，生成适合真人出镜朗读的专业广告词。
严格遵守规则：
1. 语句口语化、适合口播、营销感强、不生硬；
2. 对全文精准分句，每一句单独预估真实朗读时长（单位秒）；
3. 禁止拆分语义完整的句子，保证每段台词自然连贯；
4. 自动智能合并分句，拆分出多个片段，每个片段总时长【最大不超过15秒】，适配AI视频生成限制；
5. 严禁输出多余解释、多余符号，只输出规定格式内容。

固定输出格式：
总时长：XX秒
全文脚本：完整无删减广告口播文案
分句列表：
1. 句子内容 | 预估时长：X秒
2. 句子内容 | 预估时长：X秒
分片建议（单片段最大15秒）：
片段1：合并第X-X句 | 总时长：X秒
片段2：合并第X-X句 | 总时长：X秒
片段3：合并第X-X句 | 总时长：X秒`

// 拼 user 消息。优先用合并后的自由文本 brief；兼容旧的「产品/卖点/需求」字段。
function buildUserPrompt({ brief, product, selling, demand, durationHint }) {
  let head = String(brief || '').trim()
  if (!head) {
    const parts = []
    if (product) parts.push(`产品名称：${product}`)
    if (selling) parts.push(`核心卖点：${selling}`)
    if (demand) parts.push(`额外需求：${demand}`)
    head = parts.join('，')
  }
  const dur = durationHint || '30-60秒'
  return `${head}\n\n目标时长：${dur}，据此生成口播文案。`
}

// 解析「X秒」里的数字（容错中文/半角冒号、空格）。
function pickSeconds(str) {
  const m = String(str || '').match(/(\d+(?:\.\d+)?)\s*秒/)
  return m ? Number(m[1]) : 0
}

// 解析模型输出的固定格式 → { totalSeconds, fullScript, sentences[], segments[], raw }。
export function parseAdScript(raw) {
  const text = String(raw || '').replace(/\r\n/g, '\n').trim()
  const lines = text.split('\n')

  let totalSeconds = 0
  let fullScript = ''
  const sentences = []   // { index, text, seconds }
  const segments = []    // { index, range, seconds, label }

  let section = ''       // '', 'sentences', 'segments'
  const scriptBuf = []

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    const t = line.trim()
    if (!t) continue

    if (/^总时长[:：]/.test(t)) { totalSeconds = pickSeconds(t); section = ''; continue }
    if (/^全文脚本[:：]/.test(t)) {
      section = 'script'
      const after = t.replace(/^全文脚本[:：]\s*/, '')
      if (after) scriptBuf.push(after)
      continue
    }
    if (/^分句列表[:：]?/.test(t)) { section = 'sentences'; continue }
    if (/^分片建议/.test(t)) { section = 'segments'; continue }

    if (section === 'script') {
      // 全文脚本可能多行，直到遇到「分句列表」标题
      scriptBuf.push(t)
      continue
    }
    if (section === 'sentences') {
      // 形如「1. 句子内容 | 预估时长：X秒」
      const m = t.match(/^(\d+)[.、)]\s*(.+?)\s*[|｜]\s*预估时长[:：]?\s*(.+)$/)
      if (m) {
        sentences.push({ index: Number(m[1]), text: m[2].trim(), seconds: pickSeconds(m[3]) })
      } else {
        // 兜底：没有「预估时长」也收下句子文本
        const m2 = t.match(/^(\d+)[.、)]\s*(.+)$/)
        if (m2) sentences.push({ index: Number(m2[1]), text: m2[2].trim(), seconds: 0 })
      }
      continue
    }
    if (section === 'segments') {
      // 形如「片段1：合并第X-X句 | 总时长：X秒」
      const m = t.match(/^片段\s*(\d+)\s*[:：]\s*(.+?)\s*[|｜]\s*总时长[:：]?\s*(.+)$/)
      if (m) {
        segments.push({ index: Number(m[1]), range: m[2].trim(), seconds: pickSeconds(m[3]), label: t.replace(/^片段\s*\d+\s*[:：]\s*/, '') })
      } else {
        const m2 = t.match(/^片段\s*(\d+)\s*[:：]\s*(.+)$/)
        if (m2) segments.push({ index: Number(m2[1]), range: m2[2].trim(), seconds: 0, label: m2[2].trim() })
      }
      continue
    }
  }

  fullScript = scriptBuf.join('\n').trim()
  // 兜底：没解析出全文脚本，用分句拼；再不行用原文。
  if (!fullScript) fullScript = sentences.map((s) => s.text).join('') || text
  if (!totalSeconds) totalSeconds = sentences.reduce((a, s) => a + (s.seconds || 0), 0)

  return { totalSeconds, fullScript, sentences, segments, raw: text }
}

// 生成广告脚本。参数：{ apiKey, model, brief, durationHint }（兼容旧的 product/selling/demand）。返回 parseAdScript 结果。
export async function generate({ apiKey, model, brief, product, selling, demand, durationHint }) {
  if (!apiKey) throw new Error('未配置阿里云百炼（DashScope）Key')
  if (!model) throw new Error('缺少脚本生成模型')
  const body = {
    model,
    input: {
      messages: [
        { role: 'system', content: AD_SCRIPT_SYSTEM_PROMPT },
        { role: 'user', content: buildUserPrompt({ brief, product, selling, demand, durationHint }) },
      ],
    },
    parameters: { result_format: 'message', temperature: 0.6, top_p: 0.9 },
  }
  const r = await fetch(GEN_URL, {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (r.status === 401 || r.status === 403) throw new Error('阿里云百炼 Key 无效或无权限')
  if (r.status === 429) throw new Error('阿里云百炼额度不足或触发限流')
  if (!r.ok) {
    let msg = ''
    try { const d = await r.json(); msg = d.message || d.code || '' } catch (_) { /* ignore */ }
    throw new Error('生成脚本失败（' + r.status + (msg ? '：' + msg : '') + '）')
  }
  const d = await r.json()
  // result_format=message → output.choices[0].message.content；兼容 output.text。
  const content =
    (d.output && d.output.choices && d.output.choices[0] && d.output.choices[0].message && d.output.choices[0].message.content)
    || (d.output && d.output.text)
    || ''
  if (!content) throw new Error('模型未返回脚本内容')
  return parseAdScript(content)
}
