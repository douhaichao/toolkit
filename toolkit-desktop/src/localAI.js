// 桌面直连大模型做「文案优化」：用本地解密出的 Key 直接调 OpenAI 兼容 /chat/completions。
// 走 tauri-plugin-http 的 fetch（Rust 侧发请求、无浏览器 CORS）；Key 只在本机、绝不经过我方服务器。

import { fetch } from '@tauri-apps/plugin-http'

const DEFAULT_PROMPT =
  '你是资深短视频口播文案编辑。把用户给的口播原文改写成更适合二次创作的新文案：' +
  '保持原意与信息点，语言更口语化、有节奏、有网感，可直接用于口播；' +
  '只输出改写后的文案本身，不要任何解释或前后缀。'

// 参数：{ baseUrl, apiKey, model, text, instruction }。返回优化后的文案。
export async function rewrite({ baseUrl, apiKey, model, text, instruction }) {
  if (!apiKey) throw new Error('未配置该平台的 Key')
  if (!model) throw new Error('请选择/填写模型')
  const sys = DEFAULT_PROMPT + (instruction && instruction.trim() ? '\n额外要求：' + instruction.trim() : '')
  const url = String(baseUrl || '').replace(/\/+$/, '') + '/chat/completions'
  let res
  try {
    res = await fetch(url, {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model,
        temperature: 0.7,
        messages: [{ role: 'system', content: sys }, { role: 'user', content: text }],
      }),
    })
  } catch (e) {
    throw new Error('无法连接模型服务：' + e)
  }
  if (res.status === 401 || res.status === 403) throw new Error('模型 Key 无效或无权限')
  if (res.status === 429) throw new Error('模型额度不足或触发限流')
  if (!res.ok) throw new Error('模型返回错误（' + res.status + '）')
  let data
  try { data = await res.json() } catch (_) { throw new Error('模型响应解析失败') }
  try {
    return (data.choices[0].message.content || '').trim()
  } catch (_) {
    throw new Error('模型响应格式异常，请确认 base_url 为 OpenAI 兼容接口')
  }
}

// 通用一问一答（OpenAI 兼容 /chat/completions）：给 system + user，返回文本。
// 供「标题话题生成」等文本工具复用；同样 Key 只在本机、直连云、不经我方服务器。
// 参数：{ baseUrl, apiKey, model, system, user, temperature }。
export async function chat({ baseUrl, apiKey, model, system, user, temperature = 0.8 }) {
  if (!apiKey) throw new Error('未配置该平台的 Key')
  if (!model) throw new Error('请选择/填写模型')
  const messages = []
  if (system && system.trim()) messages.push({ role: 'system', content: system.trim() })
  messages.push({ role: 'user', content: String(user || '') })
  const url = String(baseUrl || '').replace(/\/+$/, '') + '/chat/completions'
  let res
  try {
    res = await fetch(url, {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
      body: JSON.stringify({ model, temperature, messages }),
    })
  } catch (e) {
    throw new Error('无法连接模型服务：' + e)
  }
  if (res.status === 401 || res.status === 403) throw new Error('模型 Key 无效或无权限')
  if (res.status === 429) throw new Error('模型额度不足或触发限流')
  if (!res.ok) throw new Error('模型返回错误（' + res.status + '）')
  let data
  try { data = await res.json() } catch (_) { throw new Error('模型响应解析失败') }
  try {
    return (data.choices[0].message.content || '').trim()
  } catch (_) {
    throw new Error('模型响应格式异常，请确认 base_url 为 OpenAI 兼容接口')
  }
}
