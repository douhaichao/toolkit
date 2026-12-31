// Shared by Web and Desktop. This is a preview of supported input, never an
// entitlement decision. The server validates the platform and rights again.
export const DOWNLOAD_PLATFORMS = Object.freeze([
  { id: 'douyin', label: '抖音' },
  { id: 'kuaishou', label: '快手' },
  { id: 'xhs', label: '小红书' },
  { id: 'bilibili', label: 'B站' },
].map(Object.freeze))

export const CHANNELS_PLATFORM = Object.freeze({ id: 'video-download', label: '微信视频号' })
export const downloadPlatforms = ({ channels = false } = {}) => channels
  ? [...DOWNLOAD_PLATFORMS, CHANNELS_PLATFORM] : DOWNLOAD_PLATFORMS

const HOSTS = {
  douyin: ['douyin.com', 'iesdouyin.com'],
  kuaishou: ['kuaishou.com', 'gifshow.com', 'chenzhongtech.com'],
  xhs: ['xiaohongshu.com', 'xhslink.com', 'xhslink.cn'],
  bilibili: ['bilibili.com', 'b23.tv'],
}
const UNSUPPORTED = '暂不支持这个链接，请粘贴上方平台的作品分享链接。'
const URL_PATTERN = /https?:\/\/[^\s<>"'，。！？、；：（）【】]+/giu
const BV_PATTERN = /^BV[a-z0-9]{10}$/i
const trimUrl = value => value.replace(/[),;!\]}>”’]+$/gu, '')

function platformForUrl(value, { channels = false } = {}) {
  try {
    const url = new URL(value)
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.port) return null
    const host = url.hostname.toLowerCase()
    // Public-account articles and arbitrary Weixin subdomains are not videos.
    if (channels && ((host === 'weixin.qq.com' && url.pathname.startsWith('/sph/'))
      || host === 'channels.weixin.qq.com')) return 'video-download'
    for (const [platform, domains] of Object.entries(HOSTS)) {
      if (domains.some(domain => host === domain || host.endsWith('.' + domain))) return platform
    }
  } catch { /* Invalid input stays visible as an unsupported row. */ }
  return null
}

export function parseDownloadInputs(value, options) {
  const text = String(value ?? '').trim()
  if (!text) return []
  const rows = [], seen = new Set()
  for (const line of text.split(/\r?\n/).map(x => x.trim()).filter(Boolean)) {
    const urls = [...line.matchAll(URL_PATTERN)].map(match => trimUrl(match[0]))
    if (!urls.length && BV_PATTERN.test(line)) urls.push('https://www.bilibili.com/video/' + line)
    // Share copy often spans multiple lines. Ignore pure description lines if
    // that pasted block contains a URL; preserve wholly unsupported input.
    if (!urls.length && /https?:\/\//i.test(text)) continue
    for (const url of urls.length ? urls : [line]) {
      if (seen.has(url)) continue
      seen.add(url)
      const platform = platformForUrl(url, options)
      rows.push({ source: line, url, platform, error: platform ? '' : UNSUPPORTED })
    }
  }
  return rows
}

export function detectDownloadPlatform(value, options) {
  const rows = parseDownloadInputs(value, options)
  return rows.length === 1 ? rows[0].platform : null
}
