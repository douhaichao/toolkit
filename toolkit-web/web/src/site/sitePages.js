// 官网（深色秀场层）页面清单：导航、页脚、路由、index.html 首屏防闪白共用这一份。
// 参照 vidu.cn 的做法：首页只做品牌首屏与入口，每个产品一个独立落地页，套餐、开放平台、客户端各自成页。
export const PRODUCT_PAGES = [
  { path: '/product/collect', label: '素材采集与视频理解', desc: '采集平台素材，提取对白、提示词与镜头参考' },
  { path: '/product/digital-human', label: '数字人口播', desc: '形象、文案、音色三步出口播成片' },
  { path: '/product/ai-create', label: 'AI 创作', desc: '文生视频、图生视频、文生图与更多 AI 工具' },
  { path: '/product/publish', label: '发布与互动', desc: '桌面客户端多平台发布与逐账号评论' },
]

export const SERVICE_PAGES = [
  { path: '/pricing', label: '订阅套餐' },
  { path: '/open-platform', label: '开放平台' },
  { path: '/client', label: '客户端下载' },
]

export const HELP_URL = '/help/'

// 深色秀场层的全部路径（含登录页）；index.html 里的 DARK_PATHS 必须与之一致，测试会核对
export const SITE_PATHS = ['/', '/login', '/terms', '/privacy', ...PRODUCT_PAGES.map(p => p.path), ...SERVICE_PAGES.map(p => p.path)]
export const DARK_SITE_PATHS = []

// 首页拆页前的锚点：旧书签和外链访问 /#xxx 时跳到对应的新页面
export const LEGACY_HASH_PAGES = {
  '#collect': '/product/collect',
  '#showcase': '/product/digital-human',
  '#how': '/product/digital-human',
  '#why': '/product/digital-human',
  '#scenes': '/product/digital-human',
  '#more': '/product/ai-create',
  '#publish': '/product/publish',
  '#engagement': '/product/publish',
  '#open': '/open-platform',
  '#desktop': '/client',
  '#pricing': '/pricing',
}

// 官网按钮进入控制台某功能：已登录直达；未登录先去登录页，登录后回跳（Login.vue 只接受 /console 开头的回跳）
export function consoleTarget(path, loggedIn) {
  return loggedIn ? path : `/login?redirect=${encodeURIComponent(path)}`
}
