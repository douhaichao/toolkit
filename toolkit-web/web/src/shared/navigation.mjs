import { creationEnabled } from '../creation/features.mjs'
// Framework-neutral workflow contract. Keep the source inside web/ so standalone
// deployments and Docker builds include it. Desktop imports the repository facade.
// Rights remain enforced by each client and API.
const entries = [
 ['home', '', '工作台', '/home', '/console', 'blue'],
 ['projects', '', '我的作品', '/projects', '/console/projects', 'purple'],
 ['materials', '素材', '视频下载与转文本', '/materials', '/console/materials', 'green'],
 ['insights', '素材', '视频理解与提示词', '/video-insights', '/console/ai/video-insights', 'indigo'],
 ['human', '创作', '数字人口播合成', '/digital-human', '/console/ai/digital-human', 'purple'],
 ['ai', '创作', 'AI 图像与视频', '/ai', '/console/ai', 'blue'],
 ['publish', '发布与互动', '多平台内容发布', '/publish', '/console/publish', 'amber'],
 ['engagement', '发布与互动', '多平台账号互动', '/engagement', '/console/engagement', 'rose'],
]

export const workspaceIntro = {
 title: '自媒体内容工作台',
 description: '下载平台视频、理解内容、制作作品，再完成发布与账号互动。',
 platforms: ['抖音', '快手', '小红书', 'B站', '今日头条', '公众号'],
 platformNote: '各平台可用功能不同，下载、发布与互动的具体范围见下方模块。',
}

const descriptions = {
 home: { summary: '自媒体素材、创作与运营' },
 projects: { summary: '素材、脚本与创作记录', description: '围绕一条作品保存素材、脚本和创作结果，接着完成上次的创作。', scope: '当前账号的真实作品与已登记素材' },
 materials: {
  summary: '抖音 · 快手 · 小红书等',
  description: '粘贴分享链接下载视频，也可按平台批量采集视频、图文与文章。',
  scope: '抖音、快手、小红书、B站；另含公众号文章采集',
 },
 insights: {
  summary: '平台链接 / 本地视频',
  description: '输入视频链接或上传本地视频，理解内容、提取对白与创作提示词。',
  scope: '抖音、快手、小红书、B站链接及本地视频',
 },
 human: {
  summary: '声音 + 形象 + 口播文案',
  description: '用你的声音、简短出镜视频和文字合成口播，也可使用预设音色与形象。',
  scope: '使用声音、人物视频与文字，不限内容平台',
 },
 ai: {
  summary: '图生图 · 图生视频 · 增强',
  description: '生成和编辑图片、图生视频、增强视频画质，也可创作标题与文案。',
  scope: '使用图片、视频与提示词，不限内容平台',
 },
 publish: {
  summary: '抖音 · 小红书',
  description: '选择作品和平台账号，填写标题、正文与话题，确认后发布图文或视频。',
  scope: '当前支持抖音、小红书 · 桌面客户端执行',
 },
 engagement: {
  summary: '评论 · 点赞 · 收藏 · 关注',
  description: '管理平台账号，选择评论、点赞、收藏或关注，一键提交并查看结果。需有效 VIP。',
  scope: '抖音、小红书、今日头条、快手、B站；具体动作以平台能力为准',
 },
}

export function navigation(client) {
 return entries.filter(([id]) => creationEnabled || id !== 'projects').map(([id, group, label, desktop, web, color]) => ({ id, group, label, ...descriptions[id], path: client === 'web' ? web : desktop, color, environment: client === 'web' && ['publish','engagement'].includes(id) ? 'desktop' : client }))
}
const under = (path, prefix) => path === prefix || path.startsWith(prefix + '/')
export function activeModule(client, rawPath) {
 const path = rawPath.split(/[?#]/)[0].replace(/\/$/, '')
 const extra = client === 'web' ? {
  insights: ['/console/video-insights', '/console/ai/video-to-prompt'],
  materials: ['/console/download','/console/transcribe','/console/tasks','/console/dl','/console/tool'],
 } : {
  insights: ['/video-to-text','/video-to-prompt'],
  materials: ['/download','/dl'],
  ai: ['/text-to-video','/text-to-image','/title-topics','/image-to-video','/image-editor','/product-image','/video-extend','/upscale','/video-watermark','/media-tools','/rewrite','/voice-library'],
 }
 // More specific module roots must be resolved before /console/ai.
 for (const id of ['projects','insights','human','materials','engagement','publish','ai','home']) {
  const item = navigation(client).find(x => x.id === id)
  if (!item) continue
  if (id === 'home' ? path === item.path : [item.path,...(extra[id] || [])].some(p => under(path,p))) return id
 }
 return null
}
export function materialAccess(client, rights) {
 return {link: !!rights.canDownload, batch: client === 'web' || (!!rights.canDownload && !!rights.batchEnabled), text: client === 'desktop' || !!rights.canParse}
}
