import { SITE_PATHS } from './sitePages.js'

export const PUBLIC_SITE_PATHS = [...SITE_PATHS]
export const PUBLIC_HELP_PATHS = ['/help/', '/help/desktop.html']
const publicPaths = new Set([...PUBLIC_SITE_PATHS, ...PUBLIC_HELP_PATHS])

function parsePublicPath(target) {
  if (typeof target !== 'string' || !target.startsWith('/') || target.startsWith('//')) return null
  const suffixAt = target.search(/[?#]/)
  const pathname = suffixAt < 0 ? target : target.slice(0, suffixAt)
  const suffix = suffixAt < 0 ? '' : target.slice(suffixAt)
  const english = pathname === '/en' || pathname.startsWith('/en/')
  let base = (english ? pathname.slice(3) : pathname).replace(/\/+$/, '') || '/'
  if (base === '/help' || base === '/help/index.html') base = '/help/'
  if (!publicPaths.has(base)) return null
  return { base, suffix, language: english ? 'en' : 'zh-CN' }
}

export function getSiteLocale(path) { return parsePublicPath(path)?.language || null }
export function stripSiteLocale(path) { return parsePublicPath(path)?.base || path }

// Only actual public documents get language URLs. Never rewrite API, asset or private URLs.
export function localizeSitePath(target, language) {
  if (target && typeof target === 'object') {
    return typeof target.path === 'string' ? { ...target, path: localizeSitePath(target.path, language) } : target
  }
  const parsed = parsePublicPath(target)
  if (!parsed) return target
  const path = language === 'en' ? (parsed.base === '/' ? '/en/' : `/en${parsed.base}`) : parsed.base
  return path + parsed.suffix
}
