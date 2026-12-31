import { ref, readonly } from 'vue'
import { LOCALE_KEY, readLocale, resolveLocale, translate } from './locale.mjs'
import { getSiteLocale, localizeSitePath } from '../site/localePaths.mjs'

// Catalogs contain reviewed UI copy only. User documents and API payloads are never rewritten.
let catalogs = {}
try { catalogs = import.meta.glob('./*.en.json', { eager: true, import: 'default' }) } catch { /* Plain Node clients do not load browser catalogs. */ }
const messages = Object.assign({}, ...Object.values(catalogs))
let storage
try { storage = globalThis.localStorage } catch { /* Storage may be blocked. */ }
const publicLocale = () => typeof window === 'undefined' ? null : getSiteLocale(window.location?.pathname)
const activeLocale = ref(publicLocale() || readLocale(storage, typeof window === 'undefined' ? 'zh-CN' : globalThis.navigator?.language))
export const locale = readonly(activeLocale)
export const t = (source, params) => translate(source, activeLocale.value, messages, params)
export const localePath = target => localizeSitePath(target, activeLocale.value)
export function syncLocaleFromPath(path) {
  const language = getSiteLocale(path)
  if (language) setLocale(language)
}
export function setLocale(value) {
  if (value !== 'en' && value !== 'zh-CN') return
  activeLocale.value = value
  try { storage?.setItem(LOCALE_KEY, value) } catch { /* Switching still works for this page. */ }
  updateDocumentLanguage()
}
export function updateDocumentLanguage() {
  if (typeof document !== 'undefined') document.documentElement.lang = activeLocale.value
}
export function installI18n(app) {
  app.config.globalProperties.$t = t
  app.config.globalProperties.$localePath = localePath
  updateDocumentLanguage()
  if (typeof window !== 'undefined') window.addEventListener('storage', event => {
    if (event.key !== LOCALE_KEY && event.key !== null) return
    activeLocale.value = publicLocale() || resolveLocale(event.newValue, navigator.language)
    updateDocumentLanguage()
  })
}
