import { creationEnabled } from '../../toolkit-web/web/src/creation/features.mjs'
import { createRouter, createWebHashHistory } from 'vue-router'
import { getToken, DL_WORKBENCH_ENABLED } from './config'
import { engagementRoutes } from './engagement/routes.js'

const routes = [
  { path: '/login', name: 'login', component: () => import('./views/Login.vue') },
  {
    path: '/',
    component: () => import('./layout/AppShell.vue'),
    children: [
      ...engagementRoutes,
      { path: '', redirect: '/home' },
      { path: 'projects/:projectId?', beforeEnter: () => creationEnabled || '/home', name: 'creationprojects', component: () => import('./views/CreationProjects.vue') },
      { path: 'materials', name: 'materials', component: () => import('./views/Materials.vue') },
      { path: 'home', name: 'home', component: () => import('./views/Home.vue') },
      { path: 'account', name: 'account', component: () => import('./views/Account.vue') },
      { path: 'account/channels', redirect: to => ({ path: '/dl/channels', query: to.query }) },
      { path: 'dl/channels', name: 'dlchannels', component: () => import('./views/Account.vue'), props: { channels: true } },
      { path: 'download', name: 'download', component: () => import('./views/Download.vue') },
      { path: 'video-to-text', name: 'videototext', redirect: '/materials' },
      { path: 'video-to-prompt', name: 'videotoprompt', component: () => import('./views/VideoToPrompt.vue') },
      { path: 'video-insights', name: 'videoinsights', component: () => import('./views/VideoInsights.vue') },
      { path: 'voice-library', name: 'voicelibrary', component: () => import('./views/VoiceLibrary.vue') },
      { path: 'workbench', name: 'workbench', component: () => import('./views/Workbench.vue') },
      // AI 创作 Hub：侧栏只留这一个一级入口，十几个 AI 工具在这里按素材类型平铺后再选
      { path: 'ai', name: 'aihub', component: () => import('./views/AiHub.vue') },
      // 「一键成片」「广告工坊」入口已从侧栏与首页下线（见 navCatalog.sideMenu 的注释）：
      // 与「数字人合成」这条主线重复。路由保留，老书签仍可直达、既有数据不受影响。
      { path: 'auto-produce', name: 'autoproduce', component: () => import('./views/AutoProduce.vue') },
      { path: 'ad-studio', name: 'adstudio', component: () => import('./views/AdStudio.vue') },
      // 数字人统一为 Wan3，平台代付与自带 Key 共用素材台和自动时长。
      { path: 'digital-human', name: 'digitalhuman', component: () => import('./views/DigitalHuman.vue') },
      { path: 'rewrite', name: 'rewrite', redirect: to => ({ path: '/digital-human', query: to.query }) },
      { path: 'upscale', name: 'upscale', component: () => import('./views/VideoUpscale.vue') },
      { path: 'video-watermark', name: 'videowatermark', component: () => import('./views/VideoWatermark.vue') },
      { path: 'media-tools', name: 'mediatools', component: () => import('./views/MediaTools.vue') },
      { path: 'text-to-video', name: 'texttovideo', component: () => import('./views/TextToVideo.vue') },
      { path: 'image-to-video', name: 'imagetovideo', component: () => import('./views/ImageToVideo.vue') },
      { path: 'text-to-image', name: 'texttoimage', component: () => import('./views/TextToImage.vue') },
      { path: 'video-extend', name: 'videoextend', component: () => import('./views/VideoExtend.vue') },
      { path: 'image-editor', name: 'imageeditor', component: () => import('./views/ImageEditor.vue') },
      { path: 'product-image', name: 'productimage', component: () => import('./views/ProductImage.vue') },
      { path: 'title-topics', name: 'titletopics', component: () => import('./views/TitleTopics.vue') },
      { path: 'publish', name: 'publish', component: () => import('./views/Publish.vue') },
      // 全能下载工作台（仅 SVIP）：Hub 卡片墙 + 内嵌本机后端页面。门禁在 Hub/Embed 组件内自持。
      { path: 'dl', name: 'dlhub', component: () => import('./views/DlHub.vue') },
      { path: 'dl/embed', name: 'dlembed', component: () => import('./views/DlEmbed.vue') },
      { path: 'merge', redirect: '/digital-human' },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/home' },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
})

router.beforeEach((to) => {
  const authed = !!getToken()
  if (to.name !== 'login' && !authed) return '/login'
  if (to.name === 'login' && authed) return '/home'
  // 构建时关闭下载工作台时，除了隐藏菜单，也阻止旧书签直达。
  if (!DL_WORKBENCH_ENABLED && to.path.startsWith('/dl')) return '/home'
})

export default router
