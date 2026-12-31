// 音色库：纯本地的「音频文件库」。一个音色 = 一段本机音频文件 + 名字（默认就用文件名）。
//   · 创建音色是「软件客户端的自主行为」：录音直接存到下载目录的 audio 子目录；上传则直接引用你选的本地文件。
//     全程不经我方服务器、也不做云端复刻——所以创建瞬时、离线可用，不再报「服务器未配公网下载域名」。
//   · 云端「声音复刻」推迟到真正合成时才做（复用出镜视频同一条 ephemeral-upload 通道拿公网直链 → 阿里云百炼
//     声音复刻得 voice_id），并把 voice_id 缓存回本地条目，同一音色第二次合成免重复复刻、免重复计费。
//   · 列表 + 当前选中项存 localStorage；条目 id 用本机随机串（不再是 voice_id）。
//   · 兼容旧库条目（id 本就是 voice_id）：normalizeEntry 自动补出 voiceId 沿用，不重复复刻。
//   · 旧版单音色 tk_clone_voice 不再迁移进库（会产生无文件的「录音」空壳记录）：sanitizeLegacy 清理之。
import { saveBytesToFile, uploadLocalFile } from './api'
import { enrollVoice } from './localTts'
import { TTS_MODEL } from './modelCatalog'
import { getSecret } from './localKeys'
import { isOfficialMode } from './keyMode'
import { proxyVoiceEnroll } from './proxyGen'

const KEY_VOICES = 'tk_voices'          // 音色列表（JSON 数组）
const KEY_CURRENT = 'tk_current_voice'  // 当前选中的音色 id（本机 id，非 voice_id）
const LEGACY_KEY = 'tk_clone_voice'     // 旧版单音色 voice_id

function readList() {
  try {
    const a = JSON.parse(localStorage.getItem(KEY_VOICES) || '[]')
    return Array.isArray(a) ? a : []
  } catch (_) { return [] }
}
function writeList(list) { localStorage.setItem(KEY_VOICES, JSON.stringify(list)) }

function newId() {
  try { if (crypto.randomUUID) return 'v_' + crypto.randomUUID() } catch (_) { /* ignore */ }
  return 'v_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
}

// 把用户起的名字规整成安全文件名（去掉路径/非法字符），空则给个带时间戳的默认名。
export function toFileBase(name) {
  const s = (name || '').trim().replace(/\.[^.]+$/, '').replace(/[\\/:*?"<>|]+/g, '').slice(0, 40).trim()
  return s || ('录音-' + Date.now())
}

// 清理旧版单音色遗留：早期版本会把 tk_clone_voice 迁移成一条「我的音色」占位记录，
// 但它只有旧 voice_id、没有本机音频文件(localPath)也没有创建时间(createdAt)，
// 会在音色库里凭空多出一条无法试听的「录音」记录（用户上传时误以为是上传副产物）。
// 现停止该迁移：清除旧 key，并丢弃这类「既无 localPath 又无 createdAt」的空壳条目。
// 判定极精确——正常录音/上传的音色一定同时有 localPath 与 createdAt，不会被误删。
function sanitizeLegacy() {
  if (localStorage.getItem(LEGACY_KEY)) localStorage.removeItem(LEGACY_KEY)
  const list = readList()
  const cleaned = list.filter((v) => v && (v.localPath || v.createdAt))
  if (cleaned.length === list.length) return
  writeList(cleaned)
  const cur = localStorage.getItem(KEY_CURRENT)
  if (cur && !cleaned.some((v) => v.id === cur)) {
    if (cleaned[0]) localStorage.setItem(KEY_CURRENT, cleaned[0].id)
    else localStorage.removeItem(KEY_CURRENT)
  }
}

// 旧库条目兼容：早期条目的 id 就是 voice_id、且无 voiceId 字段 —— 补出 voiceId 供合成沿用，避免重复复刻。
function normalizeEntry(v) {
  if (v && v.voiceId == null && typeof v.id === 'string' && !v.id.startsWith('v_')) {
    return { ...v, voiceId: v.id }
  }
  return v
}

export function getVoices() {
  sanitizeLegacy()
  return readList().map(normalizeEntry)
}

export function getCurrentVoiceId() { sanitizeLegacy(); return localStorage.getItem(KEY_CURRENT) || '' }
export function setCurrentVoiceId(id) {
  if (id) localStorage.setItem(KEY_CURRENT, id); else localStorage.removeItem(KEY_CURRENT)
}
export function getCurrentVoice() {
  const id = getCurrentVoiceId()
  return getVoices().find((v) => v.id === id) || null
}

export function addVoice(entry) {
  const list = readList()
  list.unshift(entry)      // 新建的排最前
  writeList(list)
  setCurrentVoiceId(entry.id)   // 新建后自动设为当前
  return list
}

export function renameVoice(id, name) {
  const list = readList()
  const v = list.find((x) => x.id === id)
  if (v) { v.name = (name || '').trim() || v.name; writeList(list) }
  return list
}

export function removeVoice(id) {
  const list = readList().filter((x) => x.id !== id)
  writeList(list)
  if (getCurrentVoiceId() === id) setCurrentVoiceId(list[0]?.id || '')   // 删的是当前 → 回退到第一个
  return list
}

// 缓存某音色的 voice_id（首次合成复刻成功后回写），下次直接复用。
function cacheVoiceId(id, voiceId) {
  const list = readList()
  const v = list.find((x) => x.id === id)
  if (v) { v.voiceId = voiceId; writeList(list) }
}

// 创建音色（纯本地）：来源二选一 —— blob（麦克风录音）或 filePath（用户选的本地音频文件）。
//   · 录音：把 WAV 存到「下载目录 / audio」，文件名就用音色名；音色名即文件名，方便日后辨认选用。
//   · 上传：直接引用所选文件的本机路径（选择框默认已定位到 audio 目录），名字默认取文件名。
//   全程不联网、不经服务器、不做云端复刻。返回新入库的音色条目。
export async function createVoice({ name, blob, filePath, ext, onProgress }) {
  const source = filePath ? 'upload' : 'record'
  let localPath = filePath || ''
  let finalName = (name || '').trim()

  if (source === 'record') {
    if (!blob) throw new Error('缺少录音样本')
    const base = toFileBase(finalName)
    finalName = finalName || base
    onProgress && onProgress('保存到本地…')
    const saved = await saveBytesToFile(blob, `${base}.${ext || 'wav'}`, 'audio')
    if (!saved) throw new Error('已取消保存')   // 无下载目录时回落「另存为」，用户取消 → null
    localPath = saved
  } else {
    // 上传：文件已在本机，直接引用。名字缺省时用文件名（不含扩展名）。
    const fileBase = (localPath.replace(/\\/g, '/').split('/').pop() || '').replace(/\.[^.]+$/, '')
    finalName = finalName || fileBase || '未命名音色'
  }

  const entry = {
    id: newId(),
    name: finalName || '未命名音色',
    model: TTS_MODEL,
    source,
    localPath,        // 本机音频路径：录音的在「下载/audio」，上传的是所选文件原路径
    voiceId: '',      // 尚未复刻；首次合成时按需复刻并缓存
    createdAt: Date.now(),
  }
  addVoice(entry)
  return entry
}

// 合成前解析出可用的 voice_id：已缓存则直接返回；否则把本机样本经 ephemeral-upload 拿公网直链 →
// 「声音复刻」得 voice_id → 缓存回本地条目。按 Key 模式分流：
//   · CYOK：客户端用你自己的百炼 Key 复刻（免费）；
//   · 代理：走后端 /api/proxy/voice-enroll，平台 Key 复刻并按次扣费。
// entry 为 getVoices() 里的条目对象；返回 voice_id 字符串。首次复刻成功后缓存，后续免重复复刻/免重复计费。
export async function ensureVoiceId(entry, { onProgress, snapshot = false, mode, apiKey, beforeEnroll, assertExecution } = {}) {
  if (!entry) throw new Error('请先选择音色')
  // 以库里最新条目为准（传入的可能是旧快照）：上一次已复刻并缓存的 voice_id 要能命中，避免重复复刻。
  const fresh = snapshot ? entry : (normalizeEntry(readList().find((x) => x.id === entry.id)) || entry)
  if (fresh.voiceId) return fresh.voiceId
  if (!fresh.localPath) {
    throw new Error('该音色缺少本机音频文件，无法复刻，请重新创建音色')
  }
  entry = fresh
  onProgress && onProgress('上传音色样本…')
  const up = await uploadLocalFile('/api/video-rewrite/ephemeral-upload', entry.localPath)
  if (!up || !up.url) throw new Error('音色样本上传失败')
  onProgress && onProgress('首次使用，创建专属音色…')
  let voiceId
  if (beforeEnroll) await beforeEnroll()
  assertExecution?.()
  if (mode ? mode === 'official' : isOfficialMode()) {
    const r = await proxyVoiceEnroll({ sampleUrl: up.url, targetModel: entry.model || TTS_MODEL, prefix: 'Toolkit' })
    voiceId = r && r.voice_id
  } else {
    const key = apiKey || await getSecret('key_qwen')
    if (!key) throw new Error('CYOK 模式需先在「设置 · 模型设置」配置你的百炼 Key，或切换为官方Key代理模式')
    assertExecution?.()
    voiceId = await enrollVoice({
      apiKey: key, sampleUrl: up.url, targetModel: entry.model || TTS_MODEL, prefix: 'Toolkit', onProgress,
    })
  }
  if (!voiceId) throw new Error('声音复刻未返回 voice_id')
  cacheVoiceId(entry.id, voiceId)
  return voiceId
}
