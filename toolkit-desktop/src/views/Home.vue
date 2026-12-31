<template>
  <div class="page home-page">
    <header class="page-head">
      <div>
        <p class="greeting">{{ $t(greeting) }}，{{ user.me?.username || $t("创作者") }}</p><h1 class="title">{{ $t("今天，想创作点什么？") }}</h1>
        <p class="subtitle">{{ $t(workspaceIntro.description) }}</p>
      </div>
      <div class="header-actions">
        <el-button size="default" @click="user.openSubscribe('plans')">
          <template #icon><Crown :size="20" /></template>
          {{ $t("开通套餐") }}
        </el-button>
      </div>
    </header>

    <section class="platform-overview" :aria-label="$t(&quot;面向的内容平台&quot;)">
      <strong>{{ $t(workspaceIntro.title) }}</strong>
      <div class="platform-chips"><span v-for="name in workspaceIntro.platforms" :key="name"><img v-if="platformLogoForName(name)" :src="platformLogoForName(name)" alt="" aria-hidden="true" />{{ $t(name) }}</span></div>
      <p>{{ $t(workspaceIntro.platformNote) }}</p>
      <p v-if="workspaceIntro.platforms.includes('快手')" class="platform-attribution">{{ $t("快手标志图片来源：快手网站（kuaishou.com）。") }}</p>
    </section>

    <RecentProjects :enabled="creationEnabled" :client="creationClient" :owner-id="user.me?.id" :scope-key="getBaseUrl()" @open="id => router.push(id ? `/projects/${id}` : '/projects')" />

    <!-- 核心功能：彩色渐变卡 + 彩色图标块，与网页端控制台首页同一套观感 -->
    <section class="sec">
      <div class="sec-head">
        <h2 class="sec-title">{{ $t("从素材开始，把想法变成作品") }}</h2><p class="sec-sub">{{ $t("选择一个工具，继续你的创作流程") }}</p>
      </div>
      <div class="grid caps">
        <el-card v-for="c in caps" :key="c.key" class="vivid-card" :class="'vc-' + c.color"
          shadow="never" @click="go(c.to)">
          <div class="vtile" :class="'vt-' + c.color"><ToolkitIcon :name="categoryIcon(c.key)" :size="32" weight="fill" /></div>
          <small class="module-group">{{ $t(c.group) }}</small><div class="name">{{ $t(c.title) }}</div>
          <div class="desc">{{ $t(c.desc) }}</div>
          <div class="entries">
            <button class="entry" @click.stop="go(c.to)">
              <span class="e-main"><component :is="c.icon" :size="20" /><span>{{ $t("打开 {name}", { name: $t(c.cta) }) }}</span></span>
              <span class="e-hint">{{ $t(c.hint) }}</span>
            </button>
          </div>
        </el-card>
      </div>
    </section>

    <!-- 支持的平台：一平台一张卡，卡内直接给「一键下载」入口（对齐网页端工具卡） -->
    <section class="sec">
      <div class="sec-head plain">
        <h3 class="sec-title-plain">{{ $t("按平台下载视频") }}</h3>
        <span class="sec-sub">{{ $t("粘贴分享链接，导出无水印视频") }}</span>
      </div>
      <div v-loading="loading" class="grid plats">
        <el-card v-for="t in downloadTools" :key="t.id" class="vivid-card vc-green"
          shadow="never" @click="goDownload(t.id)">
          <div class="platform-logo-tile">
            <img v-if="platformLogoForTool(t.id)" :src="platformLogoForTool(t.id)" alt="" aria-hidden="true" />
            <span v-else class="platform-wordmark" aria-hidden="true">{{ $t(platName(t)) }}</span>
          </div>
          <div class="name">{{ $t(platName(t)) }}</div>
          <div class="desc">{{ $t("下载无水印视频，保存到本机") }}</div>
          <div class="entries">
            <button class="entry" @click.stop="goDownload(t.id)">
              <span class="e-main"><Download :size="20" /><span>{{ $t("一键下载") }}</span></span>
              <span class="e-hint">{{ $t(dlHint(t)) }}</span>
            </button>
          </div>
        </el-card>
        <el-empty v-if="!loading && !downloadTools.length" :description="$t(&quot;暂无可用平台&quot;)" :image-size="60" />
      </div>
      <p v-if="downloadTools.length" class="platform-attribution">{{ $t("平台标志归对应平台所有。") }}<template v-if="downloadTools.some(t => t.id === 'kuaishou')">{{ $t("快手图片来源：快手网站（kuaishou.com）。") }}</template></p>
    </section>

    <div class="vip-banner" :class="{ warn: nearExpiry }" @click="user.openSubscribe('plans')">
      <div class="vb-icon"><Crown :size="24" /></div>
      <div class="vb-main">
        <div class="vb-title">
          {{ user.isAllPlatformVip ? $t("全平台VIP · 会员有效中") : $t("开通全平台VIP") }}
          <span v-if="user.isAllPlatformVip && membership.daysLeft != null" class="vb-days" :class="{ warn: nearExpiry }">
            {{ membership.daysLeft === 0 ? $t("今天到期") : $t("剩 ") + membership.daysLeft + $t(" 天") }}
          </span>
        </div>
        <div class="vb-sub">
          <template v-if="user.isAllPlatformVip">
            {{ $t("有效期至") }} {{ membership.expireAt }}{{ nearExpiry ? $t(" · 即将到期，请及时续费以免功能中断") : '' }}
          </template>
          <template v-else>{{ $t("查看素材下载与创作套餐，具体平台权益和计费以套餐说明为准") }}</template>
        </div>
      </div>
      <button class="vb-cta">{{ user.isAllPlatformVip ? $t("续费 / 管理") : $t("立即开通") }} <ArrowRight :size="20" /></button>
    </div>

    <!-- 联系方式：与网页端控制台首页同一张卡，登录后每次进首页都能看到 -->
    <ContactCard />
  </div>
</template>

<script setup>
import { locale as displayLocale } from '../i18n/index.js'
import { createLocaleRequestGuard } from '../i18n/metadata-request.mjs'
import { watch as watchDisplayLocale, onBeforeUnmount as disposeDisplayMetadata } from 'vue'
const displayMetadata = createLocaleRequestGuard(() => displayLocale.value)
disposeDisplayMetadata(() => displayMetadata.dispose())

import { t as uiText } from '../i18n/index.js'

import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { Download, Clapperboard, ScanText, Sparkles, Send, MessageSquare, ArrowRight, Crown, Folders, Video as VideoIcon } from '../icons/index.js'
import { api } from '../api'
import { useUser } from '../store'
import RecentProjects from '../../../toolkit-web/web/src/creation/RecentProjects.vue'
import { creationClient } from '../creationClient'
import { creationEnabled } from '../../../toolkit-web/web/src/creation/features.mjs'
import { DOWNLOAD_PLATFORMS } from '../../../toolkit-web/web/src/shared/download-links.mjs'
import { platformLogos } from '../platformLogos'
import { getBaseUrl } from '../config'
import ContactCard from '../components/ContactCard.vue'
import ToolkitIcon from '../components/ToolkitIcon.vue'
import { platformLogoForTool, platformLogoForName } from '../platformLogos'
const categoryIcon = id => ({ projects: 'Folders', materials: 'download', insights: 'video-insights', human: 'digital-human', ai: 'image', publish: 'publish', engagement: 'engagement' }[id] || 'home')
import { navigation, workspaceIntro } from '../../../shared/navigation.mjs'

const router = useRouter()
const user = useUser()

const loading = ref(false)
const tools = ref([])

const greeting = computed(() => {
  const h = new Date().getHours()
  return h < 6 ? uiText("凌晨好") : h < 12 ? uiText("早上好") : h < 14 ? uiText("中午好") : h < 18 ? uiText("下午好") : uiText("晚上好")
})

// 会员到期信息 + 临期（≤7 天）判断，用于「有效期至 / 剩余天数 + 续费引导」
const membership = computed(() => user.membership)
const nearExpiry = computed(() => membership.value.isVip
  && membership.value.daysLeft != null && membership.value.daysLeft <= 7)

const icons = { projects: Folders, materials: Download, insights: ScanText, human: Clapperboard, ai: Sparkles, publish: Send, engagement: MessageSquare }
const caps = navigation('desktop').filter(item => item.id !== 'home').map(item => ({
  key: item.id, group: item.group, title: item.label, desc: item.description, icon: icons[item.id], color: ({ projects: 'purple', materials: 'green', insights: 'blue', human: 'purple', ai: 'rose', publish: 'amber', engagement: 'indigo' }[item.id] || item.color), to: item.path, cta: item.label, hint: item.scope,
}))


// 平台名去掉「下载/导出」等动作后缀，动作交给卡片里的按钮表达（与网页端口径一致）
const platName = (t) => (t.name || '').replace(/(一键下载|下载|导出)$/, '').trim() || t.name
// 价格提示：订阅型显 SVIP，按次型显单价（字段来自同一个 /api/tools）
const dlHint = (t) => t.price_label || (t.billing_mode === 'subscription' ? 'SVIP' : uiText("¥{p0}/次", { p0: t.price }))

const downloadTools = computed(() => tools.value.filter(t => DOWNLOAD_PLATFORMS.some(p => p.id === t.id)))

function go(to) { router.push(to) }
function goDownload(id) { router.push({ path: '/download', query: { tool: id } }) }

async function load() {
  const request = displayMetadata.begin()
  loading.value = true
  try {
    const data = await api.get('/api/tools')
    if (request.isCurrent()) tools.value = data.tools || []
  } catch (_) {
    if (request.isCurrent()) tools.value = []
  } finally {
    if (request.isCurrent()) loading.value = false
  }
}
watchDisplayLocale(displayLocale, load)
onMounted(load)
</script>





<style scoped>
.page { padding:32px; max-width:1440px; margin:0 auto; }
.page-head { display:flex; justify-content:space-between; align-items:flex-start; gap:24px; padding:40px; border-radius:24px; background:var(--grad-hero); margin-bottom:24px; }
.greeting { margin:0 0 12px; font-size: var(--font-body); color:var(--color-text-secondary);  font-weight: 400;}
.home-page .page-head .title { font-size: var(--font-display); line-height:var(--line-display); font-weight:700; margin:0; }
.subtitle { margin:16px 0 0; max-width:720px; color:var(--color-text-secondary); }
.header-actions { flex:none; }.header-actions .el-button { background:#fff; }
.platform-overview { margin-bottom:32px; }.platform-overview strong { font-size:18px; line-height:26px; font-weight:600; color:var(--color-text-primary); }
.platform-chips { display:flex; flex-wrap:wrap; gap:8px; margin:12px 0; }.platform-chips span { display:inline-flex; align-items:center; gap:8px; font-size: var(--font-label); padding:4px 12px; background:#f8f9fc; border-radius:999px; color:var(--color-text-secondary); }
.platform-chips img { display:block; width:20px; height:20px; object-fit:contain; flex:none; }
.platform-overview p { margin:0; font-size: var(--font-meta); color:var(--color-text-tertiary); }
.platform-overview .platform-attribution { margin-top:8px; }
.sec { margin-bottom:32px; }.sec-head { margin-bottom:20px; }.sec-head.plain { display:flex; align-items:baseline; flex-wrap:wrap; gap:12px; }
.sec-title,.sec-title-plain { font-size: var(--font-section-title); line-height:32px; font-weight: 700; margin:0; }.sec-sub { font-size: var(--font-meta); color:var(--color-text-tertiary); margin:8px 0 0; }
.grid { display:grid; gap:20px; }.grid.caps { grid-template-columns:repeat(3,minmax(0,1fr)); }.grid.plats { grid-template-columns:repeat(auto-fill,minmax(220px,1fr)); }
.vivid-card { height:100%; cursor:pointer; }.vivid-card :deep(.el-card__body) { display:flex; flex-direction:column; height:100%; padding:24px; }
.vtile { margin-bottom:16px; }.module-group { font-size: var(--font-meta); line-height: var(--line-meta); color:var(--color-text-tertiary); margin-bottom:4px; }
.platform-logo-tile { width:56px; height:56px; margin-bottom:16px; display:flex; align-items:center; justify-content:center; }
.platform-logo-tile img { display:block; width:100%; height:100%; object-fit:contain; }
.platform-wordmark { font-size:14px; font-weight:600; color:var(--color-text-secondary); overflow-wrap:anywhere; text-align:center; }
.platform-attribution { margin:16px 0 0; font-size:var(--font-meta); color:var(--color-text-tertiary); }
.name { font-size: var(--font-card-title); line-height:26px; font-weight:600; color:var(--color-text-primary); }.desc { margin:8px 0 20px; font-size: var(--font-body); line-height: var(--line-body); color:var(--color-text-secondary);  font-weight: 400;}
.entries { margin-top:auto; }.entry { display:flex; flex-direction:column; align-items:flex-start; width:100%; gap:4px; padding:12px 0 0; border:0; border-top:1px solid #e4e7ec; background:transparent; cursor:pointer; }
.e-main { display:flex; align-items:center; gap:8px; font-size: var(--font-label); line-height:22px; color:#6941c6; font-weight:600; }.e-hint { font-size: var(--font-meta); line-height: var(--line-meta); color:var(--color-text-tertiary); text-align:left; }
.vip-banner { display:flex; align-items:center; gap:16px; padding:20px 24px; margin:8px 0 32px; border:1px solid #e4e7ec; border-radius:16px; background:#faf8ff; cursor:pointer; }.vip-banner.warn { background:#fff7e5; border-color:#f5dfae; }
.vb-icon { display:flex; color:#6941c6; }.vb-main { flex:1; min-width:0; }.vb-title { font-size: var(--font-body); font-weight:600; color:var(--color-text-primary); display:flex; flex-wrap:wrap; gap:8px; }.vb-days { font-size: var(--font-meta); font-weight:400; color:#6941c6; }.vb-sub { font-size: var(--font-meta); color:var(--color-text-tertiary); margin-top:4px; }.vb-cta { display:flex; align-items:center; gap:8px; padding:10px 14px; border:1px solid #d6c8f2; border-radius:10px; color:#6941c6; background:#fff; font-size: var(--font-label); font-weight:600; cursor:pointer; }
@media(max-width:1180px) { .page { padding:24px; }.page-head { padding:32px; }.grid.caps { grid-template-columns:repeat(2,minmax(0,1fr)); } }
@media(max-width:760px) { .page-head { padding:24px; flex-direction:column; }.home-page .page-head .title { font-size: var(--font-page-title); line-height:40px; }.grid.caps { grid-template-columns:1fr; }.vip-banner { flex-wrap:wrap; } }
</style>
