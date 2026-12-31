// AI 生成历史（本机 localStorage）：记录各生成页的成功产出，防止「生成完没保存、回头找不到」。
// 注意：成片/图片是阿里云临时直链（约 24h 有效），历史里保留 URL 供限期内补救保存；
// 过期后只剩提示词等元信息（可一键复用重新生成）。不上传服务器、不跨设备。

const KEY = 'tk_gen_history'
const MAX = 100   // 全局最多留多少条（超出丢最旧）

function readAll() {
  try {
    const a = JSON.parse(localStorage.getItem(KEY) || '[]')
    return Array.isArray(a) ? a : []
  } catch (_) { return [] }
}
function writeAll(list) {
  try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, MAX))) } catch (_) { /* 存满等异常不致命 */ }
}

// 记一条成功产出。entry: { page, kind:'video'|'images', summary, url?, urls?, params? }
export function addHistory(entry) {
  const list = readAll()
  list.unshift({
    id: Date.now() + '-' + Math.random().toString(36).slice(2, 8),
    at: Date.now(),
    ...entry,
  })
  writeAll(list)
}

// 某页的历史（新→旧）。
export function listHistory(page) {
  return readAll().filter((e) => e.page === page)
}

export function removeHistory(id) {
  writeAll(readAll().filter((e) => e.id !== id))
}

// 直链是否大概率已过期（阿里云产物直链约 24h）。
export function isExpired(entry) {
  return Date.now() - (entry.at || 0) > 24 * 60 * 60 * 1000
}

export function fmtTime(at) {
  const d = new Date(at)
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}
