// 桌面直连「AI 产品文案（看图写）」：本地解密百炼 Key → 直连阿里云 DashScope 的 qwen-vl 多模态，
// 看一张产品图，写出产品描述 / 卖点 / 标题 / 种草文案 / 改图指令建议。零后端、Key 只在本机。
// 机制与 localVideoToPrompt 一致（OpenAI 兼容 /chat/completions 多模态），只是把 video_url 换成 image_url。
// 代理模式的等价实现见 proxyGen.proxyProductCopy（后端 /api/proxy/vl-prompt 的 image_url 分支）。

import { fetch } from '@tauri-apps/plugin-http'
import { VL_BASE } from './localVideoToPrompt'
import { productCopySystem, PRODUCT_COPY_STYLES } from './modelCatalog'
import { t } from './i18n/index.js'

export function copyStyle(value) {
  return PRODUCT_COPY_STYLES.find((s) => s.value === value) || PRODUCT_COPY_STYLES[0]
}

// { apiKey, model, imageUrl, style, extra, onProgress } → 文案文本
export async function productCopy({ apiKey, model = 'qwen-vl-max', imageUrl, imageUrls, style, extra, instruction, onProgress }) {
  if (!apiKey) throw new Error('未配置百炼 Key（请在「设置 · 模型设置」填写你的阿里百炼 API Key）')
  const urls = Array.isArray(imageUrls) ? imageUrls : [imageUrl].filter(Boolean)
  if (!urls.length || urls.length > 5 || urls.some(url => !/^https?:\/\//i.test(url || ''))) throw new Error('请提供 1–5 张可用的产品或人物参考图')
  const st = copyStyle(style)
  let sys = productCopySystem()
  if (extra && extra.trim()) sys += t('\n额外要求：') + extra.trim()
  onProgress && onProgress('模型读图中…')
  let r
  try {
    r = await fetch(VL_BASE + '/chat/completions', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model,
        messages: [
          { role: 'system', content: sys },
          {
            role: 'user',
            content: [
              ...urls.map(url => ({ type: 'image_url', image_url: { url } })),
              { type: 'text', text: instruction || t(st.ask) },
            ],
          },
        ],
      }),
    })
  } catch (e) {
    throw new Error('无法连接百炼服务：' + e)
  }
  if (r.status === 401 || r.status === 403) throw new Error('百炼 Key 无效或无权限')
  if (r.status === 429) throw new Error('百炼额度不足或触发限流')
  if (!r.ok) throw new Error('生成失败（' + r.status + '）：请确认所选模型支持图片输入')
  let data
  try { data = await r.json() } catch (_) { throw new Error('模型响应解析失败') }
  let text
  try { text = (data.choices[0].message.content || '').trim() } catch (_) {
    throw new Error('模型响应格式异常（确认所选模型支持图片输入）')
  }
  if (!text) throw new Error('未生成文案，请换一张更清晰的产品图重试')
  return text
}
