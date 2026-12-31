export const LOCALE_KEY = 'xiats.desktop.locale'
const catalogIndexes = new WeakMap()
const normalize = value => value.trim().replace(/\s+/g, ' ')
function catalogIndex(messages) {
  if (catalogIndexes.has(messages)) return catalogIndexes.get(messages)
  const normalized = new Map(), patterns = []
  for (const [source, english] of Object.entries(messages)) {
    normalized.set(normalize(source), english.trim())
    const names = [], parts = source.split(/(\{\w+\})/g)
    if (parts.length === 1 || !/[\u3400-\u9fff]/.test(source)) continue
    let literalLength = 0
    const regex = parts.map(part => {
      if (/^\{\w+\}$/.test(part)) { names.push(part.slice(1, -1)); return '([\\s\\S]*?)' }
      literalLength += part.length
      return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    }).join('')
    patterns.push({ regex: new RegExp('^' + regex + '$'), names, english, literalLength })
  }
  patterns.sort((a, b) => b.literalLength - a.literalLength)
  const index = { normalized, patterns }
  catalogIndexes.set(messages, index)
  return index
}
export function resolveLocale(saved, browserLanguage = 'zh-CN') {
  if (saved === 'en' || saved === 'zh-CN') return saved
  return /^zh(?:-|_|$)/i.test(browserLanguage || 'en') ? 'zh-CN' : 'en'
}

export function translate(source, language, messages, params = {}) {
  if (typeof source !== 'string') return source
  const key = normalize(source)
  let text = source
  let values = params
  if (language === 'en') {
    if (Object.hasOwn(messages, source)) text = messages[source]
    else if (/[\u3400-\u9fff]/.test(source)) {
      const index = catalogIndex(messages)
      if (index.normalized.has(key)) text = source.slice(0, source.length - source.trimStart().length) + index.normalized.get(key) + source.slice(source.trimEnd().length)
      else for (const pattern of index.patterns) {
        const match = source.match(pattern.regex)
        if (!match) continue
        text = pattern.english
        values = { ...Object.fromEntries(pattern.names.map((name, i) => [name, match[i + 1]])), ...params }
        break
      }
    }
  }
  return text.replace(/\{(\w+)\}/g, (match, key) => Object.hasOwn(values, key) ? String(values[key]) : match)
}

export function readLocale(storage, language) {
  let saved
  try { saved = storage?.getItem(LOCALE_KEY) } catch { /* Private browser storage can be unavailable. */ }
  return resolveLocale(saved, language)
}

export async function initialDesktopLocale({ storage, getSystemLocale, browserLanguage = 'en' } = {}) {
  let saved
  try { saved = storage?.getItem(LOCALE_KEY) } catch { /* Native detection still works when storage is blocked. */ }
  if (saved === 'zh-CN' || saved === 'en') return saved
  let systemLanguage
  try { systemLanguage = await getSystemLocale?.() } catch { /* Browser preview or unavailable native API. */ }
  return resolveLocale(null, systemLanguage || browserLanguage)
}
