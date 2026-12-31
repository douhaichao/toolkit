import { PRODUCT_PAGES, SERVICE_PAGES } from './sitePages.js'
import { getSiteLocale, localizeSitePath, stripSiteLocale } from './localePaths.mjs'
import { HOME_METADATA, HOME_STRUCTURED_DATA } from './homeStructuredData.mjs'

export const SITE_ORIGIN = 'https://site.example.invalid'
const overview = '素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。各端可用能力不同。'
const pages = Object.fromEntries([...PRODUCT_PAGES, ...SERVICE_PAGES].map(page => [page.path, page]))
Object.assign(pages, {
  '/': { label: '内容创作与多平台互动工具' },
  '/login': { label: '登录' },
  '/terms': { label: '用户协议' },
  '/privacy': { label: '隐私政策' },
})

export function siteAlternates(basePath) {
  return {
    'zh-CN': SITE_ORIGIN + localizeSitePath(basePath, 'zh-CN'),
    en: SITE_ORIGIN + localizeSitePath(basePath, 'en'),
    'x-default': SITE_ORIGIN + localizeSitePath(basePath, 'zh-CN'),
  }
}

// Translation is supplied by the caller so build-time and reactive browser metadata
// share the same reviewed catalog without introducing an i18n/path import cycle.
export function getSiteMetadata(path, t = source => source) {
  const language = getSiteLocale(path)
  const basePath = stripSiteLocale(path)
  const page = pages[basePath]
  if (!language || !page) return null
  const canonical = SITE_ORIGIN + localizeSitePath(basePath, language)
  const home = SITE_ORIGIN + localizeSitePath('/', language)
  const chineseHome = basePath === '/' && language === 'zh-CN'
  const title = chineseHome ? HOME_METADATA.title : `${t(page.label)} | Toolkit`
  const description = chineseHome ? HOME_METADATA.description : t(page.desc || overview)
  const siteEntities = chineseHome
    ? HOME_STRUCTURED_DATA['@graph']
    : [
      { '@type': 'Organization', '@id': `${SITE_ORIGIN}/#organization`, name: 'Toolkit', url: home, description: t(overview) },
      { '@type': 'WebSite', '@id': `${home}#website`, url: home, name: `Toolkit · ${t(pages['/'].label)}`, inLanguage: language, publisher: { '@id': `${SITE_ORIGIN}/#organization` }, description: t(overview) },
    ]
  return {
    language, canonical, title, description,
    indexable: basePath !== '/login',
    alternates: siteAlternates(basePath),
    keywords: chineseHome ? HOME_METADATA.keywords : language === 'en'
      ? 'Toolkit,content creation,video analysis,AI creation,talking avatars,multi-platform publishing'
      : 'Toolkit,内容创作,视频理解,AI 创作,数字人口播,多平台发布',
    structuredData: {
      '@context': 'https://schema.org',
      '@graph': [
        ...siteEntities,
        { '@type': 'WebPage', '@id': `${canonical}#webpage`, url: canonical, name: title, description, inLanguage: language, isPartOf: { '@id': `${home}#website` } },
      ],
    },
  }
}

const escapeHtml = value => String(value).replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]))
const serializeJson = value => JSON.stringify(value).replace(/</g, '\\u003c')
const metaNode = (name, content, property = false) => ({ tag: 'meta', attrs: { [property ? 'property' : 'name']: name, content } })
function metadataNodes(meta) {
  return [
    metaNode('description', meta.description),
    metaNode('keywords', meta.keywords),
    metaNode('robots', meta.indexable ? 'index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1' : 'noindex,follow'),
    { tag: 'link', attrs: { rel: 'canonical', href: meta.canonical } },
    ...Object.entries(meta.alternates).map(([hreflang, href]) => ({ tag: 'link', attrs: { rel: 'alternate', hreflang, href } })),
    ...Object.entries({ type: 'website', site_name: 'Toolkit', title: meta.title, description: meta.description, url: meta.canonical, locale: meta.language === 'en' ? 'en_US' : 'zh_CN', 'locale:alternate': meta.language === 'en' ? 'zh_CN' : 'en_US' }).map(([name, content]) => metaNode(`og:${name}`, content, true)),
    ...Object.entries({ card: 'summary', title: meta.title, description: meta.description, url: meta.canonical }).map(([name, content]) => metaNode(`twitter:${name}`, content)),
    { tag: 'script', attrs: { id: 'site-structured-data', type: 'application/ld+json' }, text: serializeJson(meta.structuredData) },
  ]
}

export function renderSiteMetadataHead(meta) {
  return `<title>${escapeHtml(meta.title)}</title>\n` + metadataNodes(meta).map(({ tag, attrs, text }) => {
    const opening = `<${tag} ${Object.entries(attrs).map(([name, value]) => `${name}="${escapeHtml(value)}"`).join(' ')}>`
    return tag === 'script' ? `${opening}${text}</script>` : opening
  }).join('\n')
}

const ownedMetadataSelector = 'meta[name="description"],meta[name="keywords"],meta[name="robots"],meta[property^="og:"],meta[name^="twitter:"],link[rel="canonical"],link[rel="alternate"][hreflang],script[type="application/ld+json"]'
function removePublicMetadata(document) {
  for (const element of document.querySelectorAll(ownedMetadataSelector)) element.remove()
}

export function applySiteMetadata(document, meta) {
  if (!document || !meta) return
  removePublicMetadata(document)
  document.title = meta.title
  document.documentElement.lang = meta.language
  for (const { tag, attrs, text } of metadataNodes(meta)) {
    const element = document.createElement(tag)
    for (const [name, value] of Object.entries(attrs)) element.setAttribute(name, value)
    if (text) element.textContent = text
    document.head.appendChild(element)
  }
}

export function clearSiteMetadata(document) {
  if (!document) return
  removePublicMetadata(document)
  document.title = 'xiats-虾兔'
  const robots = document.createElement('meta')
  robots.setAttribute('name', 'robots')
  robots.setAttribute('content', 'noindex,nofollow')
  document.head.appendChild(robots)
}

export function buildSitemap(paths) {
  const canonicalPaths = [...new Set(paths.filter(path => getSiteLocale(path) && stripSiteLocale(path) !== '/login')
    .map(path => localizeSitePath(stripSiteLocale(path), getSiteLocale(path))))]
  return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
    + canonicalPaths.map(path => `  <url>\n    <loc>${escapeHtml(SITE_ORIGIN + path)}</loc>\n`
      + Object.entries(siteAlternates(stripSiteLocale(path))).map(([language, href]) => `    <xhtml:link rel="alternate" hreflang="${language}" href="${escapeHtml(href)}" />`).join('\n')
      + '\n  </url>').join('\n') + '\n</urlset>\n'
}
