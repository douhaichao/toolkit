<script setup>
import { onBeforeUnmount, onMounted, watch } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import { CircleAlert, LoaderCircle, RefreshCw, LayoutDashboard, Users, MessageSquare, ListChecks, FileText, Settings } from '../icons/index.js'
import { useAppStore } from './stores/app.js'
import { useEntitlementsStore } from './stores/entitlements.js'
import { useUser } from '../store.js'
import { revokeEngagement } from './session.js'
import { engagementTabs } from './routes.js'

const tabIcons = { overview: LayoutDashboard, accounts: Users, interaction: MessageSquare, tasks: ListChecks, audit: FileText, settings: Settings }
const app = useAppStore()
const entitlements = useEntitlementsStore()
const user = useUser()
let entitlementTimer = null

async function checkAccess() {
  const epoch = entitlements.sessionEpoch
  try {
    await entitlements.load()
    if (epoch !== entitlements.sessionEpoch) return
    if (entitlements.vipActive) {
      if (!app.sidecarReady && app.startup.state !== 'starting') await app.startSidecar()
    } else if (app.startup.state !== 'idle' || app.sidecar.ready) {
      await revokeEngagement().catch(() => {})
      app.revokeSession()
    }
  } catch (_) { /* store presents the server error */ }
}

onMounted(() => {
  checkAccess()
  entitlementTimer = setInterval(checkAccess, 60_000)
})
onBeforeUnmount(() => clearInterval(entitlementTimer))
// A verified-account change resets stores even if this route stays mounted.
// The session broker validates the new identity before starting any service.
watch(() => app.startup.state, state => {
  if (state === 'idle' && entitlements.loaded && entitlements.vipActive) app.startSidecar()
}, { flush: 'post' })
watch(() => entitlements.sessionEpoch, () => checkAccess(), { flush: 'post' })
</script>

<template>
  <section class="engagement-workspace" :aria-label="$t(&quot;多平台账号互动&quot;)">
    <header class="engagement-heading">
      <div><h1>{{ $t("多平台账号互动") }}</h1><p>{{ $t("支持抖音、小红书、头条、快手、哔哩哔哩的评论、点赞、收藏和关注；具体可用动作以平台能力为准。选择账号，一键执行。") }}</p></div>
      <el-tag :type="app.sidecarReady ? 'success' : 'info'">{{ app.sidecarReady ? $t("本地服务已连接") : $t("本地服务未连接") }}</el-tag>
    </header>
    <nav v-if="entitlements.vipActive" class="engagement-tabs" :aria-label="$t(&quot;多平台账号互动内部导航&quot;)">
      <RouterLink v-for="tab in engagementTabs" :key="tab.path" :to="`/engagement/${tab.path}`" active-class="is-active" v-slot="link"><component :is="tabIcons[tab.path]" :size="20" :weight="link?.isActive ? 'fill' : 'regular'" aria-hidden="true" /><span>{{ $t(tab.label) }}</span></RouterLink>
    </nav>
    <div v-if="entitlements.loading && !entitlements.loaded" class="engagement-startup" role="status">
      <LoaderCircle :size="24" :stroke-width="1.33" aria-hidden="true" />
      <p>{{ $t("正在检查互动工作台权益…") }}</p>
    </div>
    <div v-else-if="entitlements.error && !entitlements.loaded" class="engagement-startup is-error" role="alert">
      <CircleAlert :size="24" :stroke-width="1.33" aria-hidden="true" />
      <h2>{{ $t("互动权益检查失败") }}</h2><p>{{ $t(entitlements.error) }}</p>
      <el-button type="primary" @click="checkAccess"><RefreshCw :size="20" :stroke-width="1.33" />{{ $t("重新检查") }}</el-button>
    </div>
    <div v-else-if="entitlements.loaded && !entitlements.vipActive" class="engagement-startup engagement-gate" role="alert">
      <CircleAlert :size="24" :stroke-width="1.33" aria-hidden="true" />
      <h2>{{ $t("互动工作台需要有效 VIP") }}</h2>
      <p>{{ $t("会员到期后账号与永久扩容名额仍会保留，续费后可继续使用。") }}</p>
      <div class="engagement-gate__actions"><el-button type="primary" @click="user.openSubscribe('plans')">{{ $t("开通会员") }}</el-button><el-button @click="checkAccess">{{ $t("重新检查") }}</el-button></div>
    </div>
    <div v-else-if="app.startup.state === 'failed'" class="engagement-startup is-error" role="alert">
      <CircleAlert :size="24" :stroke-width="1.33" aria-hidden="true" />
      <h2>{{ $t("互动服务启动失败") }}</h2>
      <p>{{ $t(app.startup.error) }}</p>
      <p>{{ $t("请确认已登录桌面客户端，再重试连接。") }}</p>
      <el-button type="primary" @click="app.startSidecar()"><RefreshCw :size="20" :stroke-width="1.33" />{{ $t("重试连接") }}</el-button>
    </div>
    <div v-else-if="!app.sidecarReady" class="engagement-startup" role="status">
      <LoaderCircle :size="24" :stroke-width="1.33" aria-hidden="true" />
      <p>{{ $t("正在启动当前账户的本地互动服务…") }}</p>
    </div>
    <RouterView v-else />
  </section>
</template>

<style scoped>
.engagement-workspace { min-width: 0; display: grid; gap: var(--space-xl); padding: 24px; }
.engagement-heading { display: flex; justify-content: space-between; align-items: flex-start; gap: var(--space-lg); }
.engagement-heading h1 { margin: 0 0 var(--space-sm); color: var(--color-text-primary); font-size: var(--font-page-title); line-height: var(--line-page-title); font-weight: 700; }
.engagement-heading p { margin: 0; color: var(--color-text-secondary); font-size:var(--font-body); line-height:var(--line-body); font-weight:400; }
.engagement-tabs { display: flex; flex-wrap: wrap; gap: var(--space-sm); padding-bottom: var(--space-md); border-bottom: 1px solid var(--color-border-secondary); }
.engagement-tabs a { display:inline-flex; align-items:center; gap:8px; font-size:var(--font-menu); font-weight:500; line-height:var(--line-menu); padding: var(--space-sm) var(--space-lg); border-radius: var(--radius-m); text-decoration: none; color: var(--color-text-secondary); }
.engagement-tabs a svg { flex:none; color:var(--color-nav-icon); }
.engagement-tabs a.is-active svg { color:var(--color-selected-text); }
.engagement-tabs a:hover { background: var(--color-list-hover); }
.engagement-tabs a.is-active { background: var(--color-selected-bg); color: var(--color-selected-text); font-weight: 600; }
.engagement-tabs a:focus-visible { outline: 2px solid var(--color-info-normal); outline-offset: 2px; }
.engagement-startup { padding: var(--space-2xl); display: grid; justify-items: center; gap: var(--space-md); border-radius: var(--radius-lg); background: var(--color-fill-white); text-align: center; }
.engagement-startup h2, .engagement-startup p { margin: 0; }
.engagement-startup.is-error { color: var(--color-error-normal); }
.engagement-gate { border: 1px solid var(--color-border-secondary); background: linear-gradient(135deg, #eff4ff, #f5f0ff); }
.engagement-gate__actions { display: flex; gap: var(--space-sm); }
@media (max-width: 720px) { .engagement-heading { flex-direction: column; } .engagement-tabs a { display:inline-flex; align-items:center; gap:8px; font-size:var(--font-menu); font-weight:500; line-height:var(--line-menu); padding: var(--space-sm); } }
</style>
