import { ref, readonly } from 'vue'
import { invoke, isTauri } from '@tauri-apps/api/core'
import { LOCALE_KEY, initialDesktopLocale, readLocale, translate } from './locale.mjs'

let catalogs = {}
try { catalogs = import.meta.glob('./*.en.json', { eager: true, import: 'default' }) } catch { /* Non-Vite test clients use source labels. */ }
const entries = Object.entries(catalogs).sort(([a], [b]) => Number(!a.includes('/base-')) - Number(!b.includes('/base-')) || a.localeCompare(b))
const messages = Object.assign({}, ...entries.map(([, value]) => value))
let storage
try { storage = globalThis.localStorage } catch { /* Storage can be unavailable. */ }
const activeLocale = ref(readLocale(storage, 'en'))
export const locale = readonly(activeLocale)
export const t = (source, params) => translate(source, activeLocale.value, messages, params)
let nativeQueue = Promise.resolve()
function updateLanguage() {
  if (typeof document !== 'undefined') { document.documentElement.lang = activeLocale.value; document.title = activeLocale.value === 'en' ? 'Toolkit' : 'Toolkit工具平台' }
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent('tk-locale-changed', { detail: { locale: activeLocale.value } }))
  if (isTauri()) {
    const language = activeLocale.value
    nativeQueue = nativeQueue.catch(() => {}).then(() => invoke('set_ui_locale', { locale: language })).catch(() => {})
  }
}
export async function initializeI18n() {
  activeLocale.value = await initialDesktopLocale({
    storage,
    getSystemLocale: isTauri() ? () => invoke('get_system_locale') : undefined,
    browserLanguage: globalThis.navigator?.language || 'en',
  })
  updateLanguage()
}
export function setLocale(value) {
  if (value !== 'en' && value !== 'zh-CN') return
  activeLocale.value = value
  try { storage?.setItem(LOCALE_KEY, value) } catch { /* Switching remains available in this session. */ }
  updateLanguage()
}
export function installI18n(app) {
  app.config.globalProperties.$t = t
  if (typeof document !== 'undefined') document.documentElement.lang = activeLocale.value
}
if (typeof window !== 'undefined') window.addEventListener('storage', event => {
  if (event.key === LOCALE_KEY || event.key === null) void initializeI18n()
})
