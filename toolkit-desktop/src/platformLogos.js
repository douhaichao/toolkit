// Platform marks identify the source platform; provenance lives beside the assets.
const wechatMp = ''
const wechatChannels = ''
const douyin = ''
const kuaishou = ''
const xiaohongshu = ''
const bilibili = ''
import { findPlatformByView } from './navCatalog'

export const platformLogos = Object.freeze({
  wechat_mp: wechatMp,
  wechat_channels: wechatChannels,
  douyin,
  kuaishou,
  xhs: xiaohongshu,
  bilibili,
})

export function platformLogoForView(view) {
  return platformLogos[findPlatformByView(view)?.key] || ''
}

// /api/tools uses a different ID for Channels; unknown platforms remain text,
// never an unrelated brand mark (in particular, TikTok is not Douyin).
export function platformLogoForTool(toolId) {
  return platformLogos[toolId === 'video-download' ? 'wechat_channels' : toolId] || ''
}

export function platformLogoForName(name) {
  const key = { '抖音': 'douyin', '快手': 'kuaishou', '小红书': 'xhs', 'B站': 'bilibili' }[name]
  return platformLogos[key] || ''
}
