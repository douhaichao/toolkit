// 桌面端功能目录：**侧栏与「AI 创作」Hub 页共用同一份**，避免两处各写一遍导致漂移。
//
// 结构对齐网页端：侧栏只放一级入口（首页 / 工作台 / 素材 / 发布），十几个 AI 工具不再平铺进
// 侧栏，而是收进「AI 创作」一个入口 —— 点进去在 Hub 页按「你手上有什么素材」分组平铺成卡片，
// 再选具体功能。分组口径与网页端 registry.AI_GROUPS 一致。
//
// 颜色和功能图标遵守 DESIGN-SYSTEM；平台身份由 platformLogos 的真实标志呈现。

import {
  Home, Download, Send, Sparkles, MessageSquare,
  Film, Image as ImageIcon, Tags, Video, Paintbrush, ImagePlus,
  Expand, ScanText, Eraser, Wrench, Clapperboard, Mic, KeyRound,
  DownloadCloud, FileText,
  Network, Settings2,
  UserPlus, Users, User, Link as LinkIcon, History, QrCode,
  LayoutDashboard, Search, Flame, Heart, Star, FileSpreadsheet,
} from './icons/index.js'
import { navigation } from '../../shared/navigation.mjs'

// AI 创作 Hub 的路由；侧栏「AI 创作」高亮时也认这些子路由（见 AI_TOOL_PATHS）
export const AI_HUB_PATH = '/ai'

export const AI_GROUPS = [
  {
    key: 'text', name: '文本创作', desc: '输入一句话，生成视频 / 图片 / 标题',
    tools: [
      { to: '/text-to-video', name: '文生视频', desc: '输入画面提示词，生成短视频',
        icon: Film, color: 'blue' },
      { to: '/text-to-image', name: '文生图', desc: '输入提示词，生成图片（可批量）',
        icon: ImageIcon, color: 'purple' },
      { to: '/title-topics', name: '标题话题', desc: '输入文案 / 主题，生成标题与话题标签',
        icon: Tags, color: 'blue' },
    ],
  },
  {
    key: 'image', name: '图片创作', desc: '上传一张图，生成视频，或做图片处理',
    tools: [
      { to: '/image-to-video', name: '图生视频', desc: '上传首帧图，生成动态视频',
        icon: Video, color: 'green' },
      { to: '/image-editor', name: 'AI 图片编辑', desc: '指令改图 / 去水印 / 扩图 / 高清放大',
        icon: Paintbrush, color: 'amber' },
      { to: '/product-image', name: '产品图处理', desc: '换背景 / 去水印 / 扩图 / 超分等 10 种，另含 AI 产品文案',
        icon: ImagePlus, color: 'green' },
    ],
  },
  {
    key: 'video', name: '视频处理', desc: '已有视频的再加工：延长 / 超清 / 去水印 / 转竖屏',
    tools: [
      { to: '/video-extend', name: 'AI 视频延长', desc: '上传视频，AI 续写延长',
        icon: Expand, color: 'rose' },
      { to: '/video-to-prompt', name: '视频反推提示词', desc: '上传视频，反推可复用的生成提示词',
        icon: ScanText, color: 'indigo' },
      { to: '/upscale', name: '视频超清', desc: '720P 素材 AI 超分到 1440P，音轨完整保留',
        icon: Sparkles, color: 'amber' },
      { to: '/video-watermark', name: '视频去水印', desc: '擦掉画面里的硬字幕与台标水印，1 元/分钟',
        icon: Eraser, color: 'rose' },
      { to: '/media-tools', name: '视频工具箱', desc: '横屏转竖屏 / 字幕提取 / 智能封面 / 声伴分离等 8 项',
        icon: Wrench, color: 'indigo' },
    ],
  },
  {
    key: 'human', name: '数字人与音色', desc: '复刻你的音色，合成口播成片',
    tools: [
      { to: '/digital-human', name: '数字人合成', desc: '人物图 / 产品图 / 录音 / 出镜视频，组装成口播成片',
        icon: Clapperboard, color: 'purple' },
      // CYOK（自带 Key）那条链路仍在 /rewrite：它的合成跑在用户自己的云账户上，
      // 与代理模式的服务端素材台不是一回事，所以两个入口并存而不是二选一。
      { to: '/rewrite', name: '数字人 · 自带 Key', desc: '用你自己的百炼 Key 走完整二创链路',
        icon: KeyRound, color: 'indigo' },
      { to: '/voice-library', name: '音色库', desc: '上传音色样本，复刻可复用音色',
        icon: Mic, color: 'indigo' },
    ],
  },
]

// 数字人合成：平台主线功能，侧栏一级入口（与「AI 创作」平级），同时也留在 Hub 的
// 「数字人与音色」分组里。
export const DIGITAL_HUMAN_PATH = '/digital-human'

// 所有归属「AI 创作」的子路由：侧栏据此判断该一级入口是否处于选中态。
// 排掉数字人 —— 它自己就是一级入口，不排的话进数字人页会同时点亮两个菜单项。
export const AI_TOOL_PATHS = AI_GROUPS
  .flatMap((g) => g.tools.map((t) => t.to))
  .filter((p) => ![DIGITAL_HUMAN_PATH, '/video-to-prompt'].includes(p))

// ── 全能下载工作台 ───────────────────────────────────────────────────────────
// 内嵌本机后端（wechat-mp-tools）提供的整套采集/下载页面（微信公众号/视频号/抖音/
// 快手/小红书/B站/公共服务/各平台登录 Cookie）。
//
// 普通工作台由 DlGate 控制会员访问；公众号继续保留其 SVIP 条件。
// 视频号从下载工作台经身份核验进入专用页；Hub、登录条和平台下拉
// 仅向服务端确认的有效 SVIP 展示，专用页继续使用原生能力令牌。
//
// 每张卡的 view 是内嵌页面的 hash key（不含 #）；Embed 页据此拼 http://127.0.0.1:<port>/#<view>。
export const DL_HUB_PATH = '/dl'
export const DL_EMBED_PATH = '/dl/embed'

export const DL_GROUPS = [
  {
    key: 'wechat', name: '微信图文', desc: '公众号文章离线归档',
    tools: [
      { view: 'accounts', name: '微信公众号', desc: '按公众号批量采集与离线保存文章',
        color: 'green' },
      { view: 'channels_accounts', name: '微信视频号', desc: '收藏作者、解析分享链接、下载视频',
        color: 'blue' },
    ],
  },
  {
    key: 'video', name: '短视频与内容平台', desc: '主页作品 / 分享链接 / 收藏点赞批量下载',
    tools: [
      { view: 'dy_dashboard', name: '抖音视频', desc: '用户主页 / 链接 / 推荐 / 点赞收藏',
        color: 'rose' },
      { view: 'ks_user', name: '快手视频', desc: '主页作品与分享链接下载',
        color: 'amber' },
      { view: 'xhs_accounts', name: '小红书', desc: '博主笔记、图文/视频批量下载',
        color: 'purple' },
      { view: 'bili_accounts', name: 'B站视频', desc: 'UP主投稿、分P/番剧/收藏夹下载',
        color: 'blue' },
    ],
  },
  {
    key: 'account', name: '账号与登录 Cookie', desc: '各平台登录态：扫码或粘贴 Cookie',
    tools: [
      { view: 'login', name: '公众号账号池', desc: '微信读书扫码，多账号轮换',
        color: 'green' },
      { view: 'channels_login', name: '视频号登录', desc: '元宝 Cookie / 本地代理助手',
        color: 'blue' },
      { view: 'dy_login', name: '抖音登录', desc: '扫码或粘贴 Cookie',
        color: 'rose' },
      { view: 'ks_login', name: '快手登录', desc: '扫码或粘贴 Cookie',
        color: 'amber' },
      { view: 'xhs_login', name: '小红书登录', desc: '扫码或粘贴 Cookie',
        color: 'purple' },
      { view: 'bili_login', name: 'B站登录', desc: '官方二维码 / Cookie',
        color: 'indigo' },
    ],
  },
  {
    key: 'common', name: '公共服务', desc: '转码压缩、代理池、下载与抓取设置',
    tools: [
      { view: 'transcode', name: '视频转码', desc: '压缩 / 转格式 / 提取音频（硬件加速）',
        icon: Wrench, color: 'indigo' },
      { view: 'proxy', name: '代理设置', desc: '单代理 / 代理池 / 轮换调度',
        icon: Network, color: 'green' },
      { view: 'settings', name: '系统设置', desc: '下载目录、防封、RSS 时间段等',
        icon: Settings2, color: 'amber' },
    ],
  },
]

// 各平台的子功能（对应内嵌后端页面的 hash key）。内嵌页顶部据当前 view 找到所属平台，
// 把同平台的子功能平铺成横向选择（取代内嵌页自身的左侧栏）。
// 说明：dy_user/channels_user 等需要参数（sec_uid/username）的详情页由列表页下钻进入，
// 不作为顶部一级子功能列出。
export const DL_PLATFORMS = [
  { key: 'wechat_mp', name: '微信公众号', items: [
    { view: 'login', name: '账号池', icon: UserPlus },
    { view: 'accounts', name: '公众号管理', icon: Users },
    { view: 'articles', name: '文章下载', icon: FileText },
    { view: 'download', name: '网址下载', icon: LinkIcon },
    { view: 'articles_batch', name: '批量下载', icon: DownloadCloud },
    { view: 'history', name: '下载历史', icon: History },
  ] },
  { key: 'wechat_channels', name: '微信视频号', items: [
    { view: 'channels_login', name: '扫码登录', icon: QrCode },
    { view: 'channels_accounts', name: '视频号管理', icon: Users },
    { view: 'channels', name: '网址下载', icon: LinkIcon },
    { view: 'channels_batch', name: '批量下载', icon: DownloadCloud },
    { view: 'channels_history', name: '下载历史', icon: History },
    { view: 'channels_export', name: '数据导出', icon: FileSpreadsheet },
  ] },
  { key: 'douyin', name: '抖音视频', items: [
    { view: 'dy_login', name: '扫码登录', icon: QrCode },
    { view: 'dy_dashboard', name: '首页', icon: LayoutDashboard },
    { view: 'dy_search', name: '搜索用户', icon: Search },
    { view: 'dy_parse', name: '解析下载', icon: LinkIcon },
    { view: 'dy_batch', name: '批量下载', icon: DownloadCloud },
    { view: 'dy_recommend', name: '推荐视频', icon: Flame },
    { view: 'dy_liked', name: '点赞视频', icon: Heart },
    { view: 'dy_collections', name: '收藏视频', icon: Star },
    { view: 'dy_downloads', name: '下载历史', icon: History },
  ] },
  { key: 'kuaishou', name: '快手视频', items: [
    { view: 'ks_login', name: '扫码登录', icon: QrCode },
    { view: 'ks_user', name: '用户主页', icon: User },
    { view: 'ks_accounts', name: '博主管理', icon: Users },
    { view: 'ks_parse', name: '解析链接', icon: LinkIcon },
    { view: 'ks_batch', name: '批量下载', icon: DownloadCloud },
    { view: 'ks_downloads', name: '下载历史', icon: History },
  ] },
  { key: 'xhs', name: '小红书', items: [
    { view: 'xhs_login', name: '登录管理', icon: QrCode },
    { view: 'xhs_accounts', name: '博主管理', icon: Users },
    { view: 'xhs_notes', name: '笔记下载', icon: FileText },
    { view: 'xhs_download', name: '链接下载', icon: LinkIcon },
    { view: 'xhs_batch', name: '批量下载', icon: DownloadCloud },
    { view: 'xhs_history', name: '下载历史', icon: History },
  ] },
  { key: 'bilibili', name: 'B站视频', items: [
    { view: 'bili_login', name: '登录管理', icon: QrCode },
    { view: 'bili_accounts', name: 'UP主管理', icon: Users },
    { view: 'bili_videos', name: '视频下载', icon: Film },
    { view: 'bili_download', name: '链接下载', icon: LinkIcon },
    { view: 'bili_batch', name: '批量下载', icon: DownloadCloud },
    { view: 'bili_history', name: '下载历史', icon: History },
  ] },
  { key: 'common', name: '公共服务', items: [
    { view: 'transcode', name: '视频转码', icon: Wrench },
    { view: 'proxy', name: '代理设置', icon: Network },
    { view: 'settings', name: '系统设置', icon: Settings2 },
  ] },
]

// 「公共服务」不是内容平台：Embed 侧栏把它常驻在平台子功能下方，不放进平台下拉。
export const DL_COMMON_PLATFORM_KEY = 'common'

// 登录只是可选增强的平台：未登录也能解析/下载（快手未登录仅限首批作品，翻页才需要登录），
// 因此不因未登录锁住其余子功能。
export const DL_OPTIONAL_LOGIN_PLATFORMS = ['kuaishou']

// 由 view 反查所属平台（含其全部子功能）。找不到返回 null。
export function findPlatformByView(view) {
  if (!view) return null
  for (const p of DL_PLATFORMS) {
    if (p.items.some((it) => it.view === view)) return p
  }
  return null
}

// 仅 SVIP 可用的平台。判定统一走 isDlSvipOnlyView() —— Hub 卡片、登录状态条、Embed 的
// 平台下拉与直达 ?view= 四条路径都用它，各写一套迟早漏掉一条（卡片挡住了，但从登录状态条
// 或旧书签仍能进去）。按「view 属于哪个平台」判，所以 accounts / channels_accounts /
// login / channels_login 及其全部子功能一次覆盖，DL_PLATFORMS 里加子功能时无需同步改这里。
export const DL_SVIP_ONLY_PLATFORMS = ['wechat_mp', 'wechat_channels']

export function isDlSvipOnlyView(view) {
  const p = findPlatformByView(view)
  return !!p && DL_SVIP_ONLY_PLATFORMS.includes(p.key)
}

// Embed 页无 ?view= 时的落地页。SVIP 落在公众号管理（老行为）；VIP 落在抖音首页 ——
// 否则「打开完整工作台」会把 VIP 直接送进一个他打不开的微信页面。
export const DL_DEFAULT_VIEW = 'accounts'
export const DL_DEFAULT_VIEW_VIP = 'dy_dashboard'

// 全能下载工作台的所有子路由都在 /dl 之下，isActive 的前缀匹配已天然覆盖高亮，无需 match。

/**
 * 侧栏一级菜单。
 * @param {boolean} canDownload 是否显示「一键下载」「全能下载工作台」（VIP/SVIP）
 * 分组只做视觉分区、不可折叠 —— 项数已经压到个位数，再加折叠只是徒增操作。
 */
export function sideMenu() {
  const icons = { home: Home, materials: DownloadCloud, insights: ScanText, human: Clapperboard, ai: Sparkles, publish: Send, engagement: MessageSquare }
  const groups = []
  for (const item of navigation('desktop')) {
    let group = groups.find(g => g.title === item.group)
    if (!group) { group = { title: item.group, items: [] }; groups.push(group) }
    group.items.push({ ...item, to: item.path, icon: icons[item.id], hero: item.id === 'human' })
  }
  return groups
}
