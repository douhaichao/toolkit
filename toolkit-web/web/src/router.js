import { creationEnabled } from './creation/features.mjs'
import { createRouter, createWebHistory } from 'vue-router'
import { useUser } from './store'
import { applyThemeLayer } from './themeLayer.js'
import { LEGACY_HASH_PAGES } from './site/sitePages.js'
import { PUBLIC_SITE_PATHS, getSiteLocale, localizeSitePath, stripSiteLocale } from './site/localePaths.mjs'
import { locale, syncLocaleFromPath } from './i18n/index.js'
import { clearSiteMetadata } from './site/seo.mjs'

const routes = [
  // 公开官网（landing）、独立价格页与登录页，无需登录
  { path: '/', component: () => import('./views/Landing.vue') },
  { path: '/open-platform', component: () => import('./views/PublicOpenPlatform.vue') },
  { path: '/pricing', component: () => import('./views/Pricing.vue') },
  { path: '/login', component: () => import('./views/Login.vue') },
  { path: '/terms', component: () => import('./views/Terms.vue') },
  { path: '/privacy', component: () => import('./views/Privacy.vue') },
  { path: '/product/collect', component: () => import('./views/site/ProductCollect.vue') },
  { path: '/product/digital-human', component: () => import('./views/site/ProductDigitalHuman.vue') },
  { path: '/product/ai-create', component: () => import('./views/site/ProductAiCreate.vue') },
  { path: '/product/publish', component: () => import('./views/site/ProductPublish.vue') },
  { path: '/client', component: () => import('./views/site/Download.vue') },

  // 用户中心后台（console）：登录用户的工作台
  {
    path: '/console',
    // 登录后的整个工作台都属于深色层（2026-09-26 用户确定：参照 vidu.cn 工作台），子路由继承 meta；超管后台不动
    component: () => import('./layout/ConsoleLayout.vue'),
    children: [
      { path: '', component: () => import('./views/Home.vue') },
      { path: 'account', component: () => import('./views/Account.vue') },
      { path: 'projects/:projectId?', beforeEnter: () => creationEnabled || '/console', component: () => import('./views/CreationProjects.vue') },
      { path: 'materials', component: () => import('./views/Materials.vue') },
      { path: 'publish', component: () => import('./views/DesktopCapability.vue'), props: { kind: 'publish' } },
      { path: 'engagement', component: () => import('./views/DesktopCapability.vue'), props: { kind: 'engagement' } },
      // 聚合页：一键下载（SVIP）/ 视频转文本（会员），平台标签 + 批量
      { path: 'download', meta: { mode: 'download', workspace: true }, component: () => import('./views/MediaHub.vue') },
      { path: 'transcribe', meta: { mode: 'text', workspace: true }, component: () => import('./views/MediaHub.vue') },
      { path: 'ai', component: () => import('./views/AiHub.vue') },   // AI 创作分区（纯代理）
      // 爆款工作台：热点/素材池 → 创作台 → 我的创作（版本链）
      { path: 'wb', component: () => import('./views/wb/WbPool.vue') },
      { path: 'wb/create', component: () => import('./views/wb/WbCreate.vue') },
      { path: 'wb/creations', component: () => import('./views/wb/WbCreations.vue') },
      { path: 'wb/creations/:id', component: () => import('./views/wb/WbCreationDetail.vue') },
      // 广告成片工坊：样板库主页 → 生成器（工坊/仿写） → 我的工程
      { path: 'ads', component: () => import('./views/ads/AdsHome.vue') },
      // 一键成片：主创作流程（原「产品广告成片」「爆款风格仿写」合并入口）
      { path: 'one-tap', component: () => import('./views/ads/OneTap.vue') },
      { path: 'ads/create', component: () => import('./views/ads/AdsCreate.vue') },
      { path: 'ads/square', component: () => import('./views/ads/AdsSquare.vue') },
      { path: 'ads/projects', component: () => import('./views/ads/AdsProjects.vue') },
      { path: 'ads/projects/:id', component: () => import('./views/ads/AdsProjectDetail.vue') },
      // AI 生成工作台：单组件按 kind 驱动 5 种生成
      { path: 'ai/text-to-video', meta: { workspace: true }, component: () => import('./views/ai/AiGen.vue'), props: { kind: 't2v' } },
      { path: 'ai/image-to-video', meta: { workspace: true }, component: () => import('./views/ai/AiGen.vue'), props: { kind: 'i2v' } },
      { path: 'ai/text-to-image', meta: { workspace: true }, component: () => import('./views/ai/AiGen.vue'), props: { kind: 't2i' } },
      { path: 'ai/image-edit', meta: { workspace: true }, component: () => import('./views/ai/AiGen.vue'), props: { kind: 'imageedit' } },
      { path: 'ai/image-process', meta: { workspace: true }, component: () => import('./views/ai/ImageProcess.vue') },
      { path: 'ai/video-extend', meta: { workspace: true }, component: () => import('./views/ai/AiGen.vue'), props: { kind: 'video_extend' } },
      { path: 'ai/video-to-prompt', redirect: '/console/ai/video-insights' },
      { path: 'ai/video-insights', alias: '/console/video-insights', meta: { workspace: true }, component: () => import('./views/ai/VideoInsights.vue') },
      { path: 'ai/title-topics', meta: { workspace: true }, component: () => import('./views/ai/TitleTopics.vue') },
      { path: 'ai/voice-library', component: () => import('./views/ai/VoiceLibrary.vue') },
      { path: 'ai/digital-human', meta: { workspace: true }, component: () => import('./views/ai/DigitalHuman.vue') },
      { path: 'ai/video-upscale', component: () => import('./views/ai/VideoUpscale.vue') },
      { path: 'ai/video-watermark', component: () => import('./views/ai/VideoWatermark.vue') },
      { path: 'ai/media-tools', component: () => import('./views/ai/MediaTools.vue') },
      { path: 'tool/:toolId', component: () => import('./views/ToolPage.vue') },   // 兼容旧链接
      // 全能下载工作台：网页端只有引导 UI（功能在桌面客户端本机跑），故不设身份门禁
      { path: 'dl', component: () => import('./views/DlWorkbench.vue') },
      { path: 'tasks', component: () => import('./views/Tasks.vue') },
      { path: 'open', component: () => import('./views/OpenPlatform.vue') },
      { path: 'usage', component: () => import('./views/Usage.vue') },
      { path: 'billing', component: () => import('./views/Billing.vue') },
      { path: 'membership', component: () => import('./views/Membership.vue') },
      { path: 'referral', component: () => import('./views/Referral.vue') },
    ],
  },

  // 超级管理后台（admin）：仅超管可进（数据看板 / 运营管理）
  {
    path: '/admin',
    component: () => import('./layout/AdminLayout.vue'),
    children: [
      { path: '', redirect: '/admin/dashboard' },
      { path: 'dashboard', component: () => import('./views/Dashboard.vue') },
      { path: 'manage', component: () => import('./views/Admin.vue') },
      { path: 'redemption', component: () => import('./views/Redemption.vue') },
      { path: 'proxy-prices', component: () => import('./views/ProxyPrices.vue') },
      { path: 'sk-usage', component: () => import('./views/SkUsage.vue') },
      // 风格库、广告样板库与作品广场审核管理页已下线，见 AdminLayout.vue 的菜单注释。
      { path: 'feedback', component: () => import('./views/Feedback.vue') },
      { path: 'content', component: () => import('./views/AppContent.vue') },
      { path: 'versions', component: () => import('./views/AppVersion.vue') },
      { path: 'devtools', component: () => import('./views/DevTools.vue') },
    ],
  },

  // 向后兼容：旧 /app 路径 → 新路径（避免旧书签/外链白屏）
  { path: '/app/dashboard', redirect: '/admin/dashboard' },
  { path: '/app/admin', redirect: '/admin/manage' },
  { path: '/app', redirect: '/console' },
  { path: '/app/:rest(.*)*', redirect: (to) => {
      const rest = to.params.rest
      const tail = Array.isArray(rest) ? rest.join('/') : (rest || '')
      return '/console/' + tail
    } },

  // 兜底：未知路径回官网，避免白屏
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHistory(),
  routes: [
    ...routes,
    ...routes.filter(route => PUBLIC_SITE_PATHS.includes(route.path)).map(route => ({
      ...route, path: localizeSitePath(route.path, 'en'),
    })),
  ],
  scrollBehavior(to) {
    if (to.hash) return { el: to.hash, behavior: 'smooth' }
    return { top: 0 }
  },
})

router.beforeEach(async (to) => {
  const publicLanguage = getSiteLocale(to.path)
  const publicPath = stripSiteLocale(to.path)
  // Normalize public trailing-slash aliases without changing the language or query/hash.
  if (publicLanguage && to.path !== localizeSitePath(to.path, publicLanguage)) {
    return { path: localizeSitePath(to.path, publicLanguage), query: to.query, hash: to.hash, replace: true }
  }
  // 首页拆页前的锚点（/#pricing、/#desktop 等）跳到对应的新页面，旧书签与外链不失效
  // Keep existing homepage section anchors; the approved UE remains a single page.
  const tk = localStorage.getItem('tk')
  const needsAuth = to.path === '/console' || to.path.startsWith('/console/')
    || to.path === '/admin' || to.path.startsWith('/admin/')
  if (needsAuth && !tk) return localizeSitePath('/login', locale.value)
  if (publicPath === '/login' && tk) {
    const target = to.query.redirect
    return typeof target === 'string' && /^\/console(?:\/|$)/.test(target) && !target.includes('\\') ? target : '/console'
  }
  // 超级管理后台：非管理员即便直接敲 URL 也进不去
  if (to.path === '/admin' || to.path.startsWith('/admin/')) {
    const store = useUser()
    if (!store.me) { try { await store.loadMe() } catch (e) {} }
    if (!store.isAdmin) return '/console'
  }
  // 一键下载：仅 SVIP 可进（会员过期即挡回，页面本身也有锁定态兜底）
  if (to.path === '/console/download') {
    const store = useUser()
    if (!store.me) { try { await store.loadMe() } catch (e) {} }
    if (!store.canDownload) return '/console'
  }
})

// 深浅两层以路由边界切换：只在导航真正完成时切，被拦截或重定向的中间态不动
router.afterEach((to, from, failure) => {
  if (!failure) {
    syncLocaleFromPath(to.path)
    applyThemeLayer(to)
    if (!getSiteLocale(to.path) && typeof document !== 'undefined') clearSiteMetadata(document)
  }
})

export default router
