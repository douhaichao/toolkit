import { t as translate } from './i18n/index.js'
// 桌面直连「视频反推提示词」：本地解密百炼 Key → 直连阿里云 DashScope 的 qwen-vl 多模态模型，
// 看一段视频、反推出可直接用于「文生视频 / 图生视频」的提示词。零后端、Key 只在本机。
// 机制与 localVideoToText 的 chat 档一致：OpenAI 兼容 /chat/completions + video_url 多模态输入，
// 只是把「逐字转写」的 prompt 换成「反推画面提示词」。走 tauri-plugin-http（无浏览器 CORS）。
// ⚠️ 适配点：确切模型 id / 是否支持 video_url 以百炼控制台「模型广场」为准；个别模型改用 "video" 帧数组。

import { fetch } from '@tauri-apps/plugin-http'

// 阿里百炼 OpenAI 兼容基址（与 LLM_CATALOG.qwen.base_url 一致；此处内联，避免与在改的 modelCatalog 冲突）。
export const VL_BASE = 'https://dashscope.aliyuncs.com/compatible-mode/v1'
// 本地加密 Key 名（复用同一把百炼 Key，与文案 / 生成 / 合成同源）。
export const VL_KEY = 'key_qwen'

// 反推提示词可选的多模态视觉模型（qwen-vl 系列）。custom 允许手填 model id。
export const VIDEO_TO_PROMPT_MODELS = [
  { level: '旗舰', id: 'qwen-vl-max', tag: '看得最准', desc: '细节 / 运镜 / 风格反推最准，复杂画面首选', tone: 'ai' },
  { level: '主力', id: 'qwen-vl-plus', tag: '更快更省', desc: '速度快、价格低，日常口播 / 简单画面够用', tone: 'info' },
]
export const VIDEO_TO_PROMPT_CUSTOM = '__custom__'
export function vlModelLabel(m) { return `${translate(m.level)} · ${translate(m.tag)}` }

// 输出语言可选：中文提示词（万相友好）/ 英文提示词（多数视频模型通用）。
export const PROMPT_LANGS = [
  { value: 'zh', label: '中文提示词' },
  { value: 'en', label: 'English 提示词' },
]

// 供代理模式复用：按语言 + 补充要求构建同一套 system 提示词（客户端拼好传给后端 qwen-vl）。
export function buildPromptSystem(lang, instruction) {
  let sys = buildSystem(lang)
  if (instruction && instruction.trim()) sys += '\n额外要求：' + instruction.trim()
  return sys
}
export function buildPromptUser(lang) {
  return lang === 'en' ? 'Reverse-engineer the generation prompt for this video.' : '请反推这段视频的生成提示词。'
}

function buildSystem(lang) {
  const zh =
    '你是 AI 视频 / 图像生成的提示词专家。请仔细观看这段视频，反推出一段可直接用于「文生视频」的提示词，' +
    '用来重现相似的画面与运镜。需涵盖：主体与外观、动作与情节、场景与环境、镜头与运镜（景别 / 机位 / 运动）、' +
    '光线与色调、整体风格与画质。用一段自然流畅的话组织，不要分点、不要解释、不要加引号或任何前后缀，只输出提示词本身。'
  const en =
    'You are an expert prompt writer for AI video/image generation. Watch this video carefully and reverse-engineer ' +
    'a single English prompt that can be used directly for text-to-video to recreate a similar shot. Cover: subject and ' +
    'appearance, action and plot, scene and environment, camera framing and movement, lighting and color, overall style ' +
    'and quality. Write it as one fluent paragraph. Do not use bullet points, do not explain, do not add quotes or any ' +
    'prefix/suffix — output only the prompt itself.'
  return lang === 'en' ? en : zh
}

// 反推提示词。opts: { apiKey, model, fileUrl, lang, instruction, onProgress } → 提示词文本
export async function videoToPrompt({ apiKey, model, fileUrl, lang = 'zh', instruction, onProgress }) {
  if (!apiKey) throw new Error('未配置百炼 Key（请在「设置 · 模型设置」填写你的阿里百炼 API Key）')
  if (!model) throw new Error('请选择 / 填写视觉模型')
  if (!fileUrl) throw new Error('缺少视频公网直链')
  let sys = buildSystem(lang)
  if (instruction && instruction.trim()) sys += '\n额外要求：' + instruction.trim()
  const url = VL_BASE + '/chat/completions'
  onProgress && onProgress('模型观看视频中…')
  let r
  try {
    r = await fetch(url, {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + apiKey, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model,
        messages: [
          { role: 'system', content: sys },
          {
            role: 'user',
            content: [
              // ⚠️ 适配点：qwen-vl 用 video_url；个别模型改用 { type:'video', video:[帧url…] }
              { type: 'video_url', video_url: { url: fileUrl } },
              { type: 'text', text: lang === 'en' ? 'Reverse-engineer the generation prompt for this video.' : '请反推这段视频的生成提示词。' },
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
  if (!r.ok) throw new Error('反推失败（' + r.status + '）：请确认所选模型支持视频输入')
  let data
  try { data = await r.json() } catch (_) { throw new Error('模型响应解析失败') }
  let text
  try { text = (data.choices[0].message.content || '').trim() } catch (_) {
    throw new Error('模型响应格式异常（确认所选模型支持视频输入）')
  }
  if (!text) throw new Error('未反推出提示词（可能视频过长 / 画面为空，换更短片段重试）')
  return text
}
