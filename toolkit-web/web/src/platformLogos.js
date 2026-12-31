// Byte-identical deployment copies of the official assets documented in
// shared/platform-logos/manifest.json. The Web Docker context contains web/ only.
const douyin = ''
const kuaishou = ''
const xiaohongshu = ''
const bilibili = ''
const wechatChannels = ''
const wechatMp = ''

const logos = {
  douyin,
  kuaishou,
  xhs: xiaohongshu,
  xiaohongshu,
  bilibili,
  'video-download': wechatChannels,
  'wechat-channels': wechatChannels,
  'wechat-mp': wechatMp,
  抖音: douyin,
  快手: kuaishou,
  小红书: xiaohongshu,
  B站: bilibili,
}

export function platformLogoFor(platform) {
  return logos[platform] || null
}
