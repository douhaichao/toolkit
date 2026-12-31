// 一键成片 · 全流程编排：AI 写脚本 → 逐镜头生成画面（万相 t2v）→ 配音 → 字幕 → 本地 FFmpeg 拼接成片。
// 复用现有能力：脚本走 localAdScript(cyok) / proxyChat(official)，画面走 cloudGen 门面，配音走 proxyTts / localTts。
// 灵感来自 OpenMontage 的「脚本 → 配音字幕 → 剪辑」自动化流水线；本实现为自研，未使用其（AGPL-3.0）任何代码。

import { invoke } from '@tauri-apps/api/core'
import { join, appDataDir } from '@tauri-apps/api/path'
import { isOfficialMode } from './keyMode'
import { getSecret } from './localKeys'
import { getLlmModels } from './config'
import { AD_SCRIPT_SYSTEM_PROMPT, parseAdScript, generate as adGenerate } from './localAdScript'
import { proxyChat, proxyTts } from './proxyGen'
import { synthesize as ttsSynthesize } from './localTts'
import { genTextToVideo } from './cloudGen'
import { resolveWorkspaceDir } from './api'
import { TTS_MODEL } from './modelCatalog'

// 官方代理模式脚本生成用的默认文案模型（价目表内的 qwen 档）。
const SCRIPT_MODEL_DEFAULT = 'qwen-plus'

function buildScriptUserPrompt(brief, durationHint) {
  const head = String(brief || '').trim()
  const dur = durationHint || '30-60秒'
  return `${head}\n\n目标时长：${dur}，据此生成口播文案。`
}

// 脚本生成（按 keyMode 分流）→ parseAdScript 结果 { totalSeconds, fullScript, sentences[], segments[] }
export async function generateScript({ brief, durationHint, onProgress }) {
  if (!brief || !brief.trim()) throw new Error('请先填写选题 / 产品与卖点')
  onProgress && onProgress('AI 撰写脚本中…')
  if (isOfficialMode()) {
    const content = await proxyChat({
      model: SCRIPT_MODEL_DEFAULT,
      system: AD_SCRIPT_SYSTEM_PROMPT,
      user: buildScriptUserPrompt(brief, durationHint),
      temperature: 0.6,
      note: '一键成片·脚本',
    })
    if (!content) throw new Error('脚本生成失败：未返回内容')
    return parseAdScript(content)
  }
  const apiKey = await getSecret('key_qwen')
  if (!apiKey) throw new Error('请先在「设置 · 模型设置」填写你的阿里百炼 API Key，或切换为「官方Key（代理模式）」')
  const model = getLlmModels().qwen || SCRIPT_MODEL_DEFAULT
  return adGenerate({ apiKey, model, brief, durationHint })
}

// 由脚本分片构建「镜头」列表：每个分片 = 一个镜头（一段画面 + 对应文案）。
// 画面提示词默认从文案启发式生成，用户可编辑。无分片则回落分句、再回落整段。
export function buildShots(parsed) {
  const sentences = parsed.sentences || []
  const segs = parsed.segments && parsed.segments.length ? parsed.segments : null
  const shots = []
  if (segs) {
    for (const seg of segs) {
      const text = pickSegmentText(seg, sentences) || seg.label || ''
      shots.push(makeShot(shots.length + 1, text, seg.seconds))
    }
  } else if (sentences.length) {
    for (const s of sentences) shots.push(makeShot(shots.length + 1, s.text, s.seconds))
  } else {
    shots.push(makeShot(1, parsed.fullScript || '', parsed.totalSeconds || 5))
  }
  return shots
}

function makeShot(index, text, seconds) {
  return {
    index,
    text: String(text || '').trim(),
    seconds: Number(seconds) || 0,
    prompt: defaultVisualPrompt(text),
    clipUrl: '',
    clipLocal: '',
    status: 'idle', // idle | running | done | failed
    error: '',
  }
}

// 从「合并第X-Y句」解析句子区间并拼文案。
function pickSegmentText(seg, sentences) {
  const m = String(seg.range || '').match(/第\s*(\d+)\s*[-~到至]\s*(\d+)\s*句/)
  if (m && sentences.length) {
    const a = Number(m[1])
    const b = Number(m[2])
    return sentences.filter((s) => s.index >= a && s.index <= b).map((s) => s.text).join('')
  }
  const m2 = String(seg.range || '').match(/第\s*(\d+)\s*句/)
  if (m2 && sentences.length) {
    const one = sentences.find((s) => s.index === Number(m2[1]))
    if (one) return one.text
  }
  return ''
}

// 文案 → 画面提示词的启发式默认值（用户可改）。不做额外 LLM 调用，省钱省时。
export function defaultVisualPrompt(text) {
  const t = String(text || '').trim().slice(0, 40)
  if (!t) return '高质量竖屏短视频画面，明亮，商业质感，镜头缓慢推进，无文字'
  return `围绕「${t}」的高质量竖屏短视频画面，真实场景，明亮，商业质感，镜头缓慢推进，无文字`
}

// 生成单个镜头画面（万相 t2v，经 cloudGen 门面按 keyMode 分流）。返回视频直链（24h）。
export async function genShotClip(shot, { model, size, onProgress }) {
  return genTextToVideo({
    model,
    prompt: shot.prompt,
    size,
    onProgress: (m) => onProgress && onProgress(`镜头 ${shot.index}：${m}`),
  })
}

// 配音（按 keyMode 分流）→ 音频直链（24h）。
export async function synthVoiceover({ text, voice, onProgress }) {
  const t = String(text || '').trim()
  if (!t) throw new Error('脚本为空，无法配音')
  if (!voice || !voice.trim()) throw new Error('请先选择配音音色')
  onProgress && onProgress('合成配音中…')
  if (isOfficialMode()) {
    const r = await proxyTts({ text: t, voice, model: TTS_MODEL, format: 'wav', sampleRate: 24000 })
    if (!r || !r.audio_url) throw new Error('配音失败：未返回音频地址')
    return r.audio_url
  }
  const apiKey = await getSecret('key_qwen')
  if (!apiKey) throw new Error('未配置阿里百炼 Key（配音需要），请在「设置 · 模型设置」填写或切换官方代理模式')
  const r = await ttsSynthesize({ apiKey, text: t, voice, model: TTS_MODEL, format: 'wav', sampleRate: 24000 })
  return r.url
}

// 由分句时长构建 SRT 字幕（累计时间轴）。无分句返回空串（不烧字幕）。
export function buildSrt(sentences) {
  const items = (sentences || []).filter((s) => s.text)
  if (!items.length) return ''
  let t = 0
  const lines = []
  items.forEach((s, i) => {
    const dur = Number(s.seconds) || 2
    const start = t
    const end = t + dur
    t = end
    lines.push(String(i + 1))
    lines.push(`${srtTime(start)} --> ${srtTime(end)}`)
    lines.push(s.text)
    lines.push('')
  })
  return lines.join('\n')
}

function srtTime(sec) {
  const ms = Math.max(0, Math.round(sec * 1000))
  const h = Math.floor(ms / 3600000)
  const m = Math.floor((ms % 3600000) / 60000)
  const s = Math.floor((ms % 60000) / 1000)
  const milli = ms % 1000
  const p2 = (n) => String(n).padStart(2, '0')
  return `${p2(h)}:${p2(m)}:${p2(s)},${String(milli).padStart(3, '0')}`
}

// 本地工作目录：优先下载目录下的「合成后」，否则回落应用数据目录。任务各自建 一键成片/<taskId>/。
export async function resolveAutoDir(taskId) {
  let base = ''
  try { base = await resolveWorkspaceDir('output') } catch (_) { base = '' }
  if (!base) {
    try { base = await join(await appDataDir(), '合成后') } catch (_) { base = '' }
  }
  const dir = await join(base || '.', '一键成片', taskId)
  await invoke('ensure_dir', { path: dir })
  return { dir, outRoot: base || dir }
}

// 下载远端直链到本地文件（中间片本地化，规避云端 24h 过期），返回本机路径。
export async function downloadTo(url, dest) {
  await invoke('download_file', { url, token: '', dest })
  return dest
}
