<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Menu as MenuIcon, ShieldCheck, CalendarClock, Wallet, ChevronDown, User } from '../icons/index.js'
import { useUser } from '../store'
import { money } from '../money'
import RechargeDialog from '../components/RechargeDialog.vue'
import PlanDialog from '../components/PlanDialog.vue'
import DesktopLoginDialog from '../components/DesktopLoginDialog.vue'
import { webMenus, activeWebModule } from '../navCatalog'
import BrandLogo from '../components/BrandLogo.vue'

const store = useUser()
const router = useRouter()
const route = useRoute()
const isWorkspace = computed(() => !!route.meta.workspace)

const isMobile = ref(window.innerWidth <= 768)
const drawer = ref(false)
const rechargeVisible = ref(false)

// 账户服务统一从个人中心进入，专属工具不在导航和下拉菜单展示。
const menus = computed(() => webMenus())
const accountMenus = [{ command: '/console/account', icon: User, title: '个人中心' }]
// 身份标签（游客 / VIP / SVIP）颜色
const levelTagType = computed(() => ({ 游客: 'info', VIP: 'warning', SVIP: 'success' }[store.userLevelLabel] || 'info'))
const brand = computed(() => store.config.brand || 'Toolkit 工具平台')

// 会员到期提醒 / 续费引导：取当前全平台VIP 到期状态
const membership = computed(() => store.membership)
// 临期（含到期日 ≤7 天）横幅：已是会员且剩余天数不多时，明显提示续费，避免服务中断
const showRenewBanner = computed(() => membership.value.isVip
  && membership.value.daysLeft != null && membership.value.daysLeft <= 7)

function reloadAccount() { store.loadMe(); store.loadMembership() }

function onResize() { isMobile.value = window.innerWidth <= 768 }
onMounted(async () => {
  window.addEventListener('resize', onResize)
  try { await store.loadConfig() } catch (e) {}
  try { await store.loadMe() } catch (e) {}
  try { await store.loadMembership() } catch (e) {}
})
onUnmounted(() => window.removeEventListener('resize', onResize))

function go(path) { router.push(path); drawer.value = false }
function accountCommand(command) {
  drawer.value = false
  if (command === '/console/account') go(command)
}
</script>

<template>
  <div class="shell toolkit-shell console-shell">
    <!-- 桌面侧栏 -->
    <aside v-if="!isMobile" class="sider">
      <router-link :to="$localePath('/')" class="brand" :title="$t(&quot;返回官网&quot;)"><BrandLogo :size="26" text /></router-link>
      <nav class="nav">
        <template v-for="m in menus" :key="m.path || m.heading">
          <div v-if="m.heading" class="nav-head">{{ $t(m.heading) }}</div>
          <router-link v-else :to="m.path" :title="m.title + ' · ' + m.summary" :aria-label="m.title" class="item" :class="{ active: activeWebModule(route.path) === m.id }" @click="go(m.path)">
            <component :is="m.icon" :size="24" :weight="activeWebModule(route.path) === m.id ? 'fill' : 'regular'" /><span class="nav-copy"><span>{{ $t(m.title) }}</span></span>
          </router-link>
        </template>
      </nav>
      <div class="acct">
        <div class="account-summary">
          <span class="account-name" :title="store.me?.username">{{ store.me?.username }}</span>
          <el-tag size="small" :type="levelTagType" effect="light" round>{{ $t(store.userLevelLabel) }}</el-tag>
        </div>
        <div class="account-balance">{{ $t("余额 ") }}<b>¥{{ $t(money(store.total)) }}</b><span v-if="showRenewBanner" class="account-expiry" :title="`${membership.expireAt} 到期`">{{ membership.daysLeft === 0 ? '今天到期' : membership.daysLeft + ' 天后到期' }}</span></div>
        <el-dropdown trigger="click" placement="top-start" @command="accountCommand">
          <button class="account-trigger" type="button" :aria-label="$t(&quot;个人账户菜单&quot;)"><Wallet :size="20" />{{ $t("个人账户") }}<ChevronDown :size="20" class="account-chevron" /></button>
          <template #dropdown>
            <el-dropdown-menu class="account-menu">
              <el-dropdown-item v-for="item in accountMenus" :key="item.command" :command="item.command" :divided="item.divided" :class="{ 'is-current': route.path === item.command }"><component :is="item.icon" :size="20" :weight="route.path === item.command ? 'fill' : 'regular'" /><span>{{ $t(item.title) }}</span></el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </aside>

    <!-- 移动顶栏 -->
    <header v-if="isMobile" class="mtop">
      <button type="button" class="icon-button" :aria-label="$t(&quot;打开导航菜单&quot;)" @click="drawer = true"><MenuIcon :size="24" /></button>
      <span class="brand-m">{{ brand }}</span>
      <span class="sp" />
      <button v-if="store.isAdmin" type="button" class="icon-button" :aria-label="$t(&quot;进入管理后台&quot;)" @click="go('/admin')"><ShieldCheck :size="24" /></button>
      <el-tag type="warning" @click="rechargeVisible = true">¥{{ $t(money(store.total)) }}</el-tag>
    </header>

    <main class="work" :class="{ mobile: isMobile }">
      <!-- 会员临期提醒：明显告知到期时间并引导续费（外部端到期提醒） -->
      <div v-if="showRenewBanner" class="renew-banner">
        <CalendarClock :size="16" />
        <span>{{ $t("全平台VIP ") }}{{ $t(membership.daysLeft === 0 ? '今天到期' : '还有 ' + membership.daysLeft + ' 天到期') }}（{{ $t(membership.expireAt) }}{{ $t("），为避免功能中断请及时续费。") }}</span>
        <el-button size="small" type="primary" @click="store.openPlan()">{{ $t("立即续费") }}</el-button>
      </div>
      <!-- 桌面顶部条：右上角管理后台入口（仅超管可见） -->
      <header v-if="!isMobile" class="topbar">
        <span class="topbar-label">{{ $t("你的创作空间") }}</span>
        <span class="sp" />
        <el-button v-if="store.isAdmin" type="primary" plain size="small" @click="go('/admin')">
          <ShieldCheck :size="20" style="margin-right:5px;vertical-align:-3px" />{{ $t("进入管理后台 ") }}</el-button>
      </header>
      <div class="content" :class="{ mobile: isMobile, 'is-workspace': isWorkspace && !isMobile }">
        <router-view @changed="reloadAccount()" @paid="reloadAccount()" />
      </div>
    </main>

    <el-drawer class="toolkit-nav-drawer" v-model="drawer" direction="ltr" size="240px" :with-header="false">
      <router-link :to="$localePath('/')" class="brand" :title="$t(&quot;返回官网&quot;)"><BrandLogo :size="26" text /></router-link>
      <nav class="nav">
        <template v-for="m in menus" :key="m.path || m.heading">
          <div v-if="m.heading" class="nav-head">{{ $t(m.heading) }}</div>
          <router-link v-else :to="m.path" :title="m.title + ' · ' + m.summary" :aria-label="m.title" class="item" :class="{ active: activeWebModule(route.path) === m.id }" @click="go(m.path)">
            <component :is="m.icon" :size="24" :weight="activeWebModule(route.path) === m.id ? 'fill' : 'regular'" /><span class="nav-copy"><span>{{ $t(m.title) }}</span></span>
          </router-link>
        </template>
        <a v-if="store.isAdmin" class="item" @click="go('/admin')">
          <ShieldCheck :size="24" /><span>{{ $t("进入管理后台") }}</span>
        </a>
      </nav>
      <div class="acct">
        <div class="account-summary">
          <span class="account-name" :title="store.me?.username">{{ store.me?.username }}</span>
          <el-tag size="small" :type="levelTagType" effect="light" round>{{ $t(store.userLevelLabel) }}</el-tag>
        </div>
        <div class="account-balance">{{ $t("余额 ") }}<b>¥{{ $t(money(store.total)) }}</b><span v-if="showRenewBanner" class="account-expiry" :title="`${membership.expireAt} 到期`">{{ membership.daysLeft === 0 ? '今天到期' : membership.daysLeft + ' 天后到期' }}</span></div>
        <el-dropdown trigger="click" placement="top-start" @command="accountCommand">
          <button class="account-trigger" type="button" :aria-label="$t(&quot;个人账户菜单&quot;)"><Wallet :size="20" />{{ $t("个人账户") }}<ChevronDown :size="20" class="account-chevron" /></button>
          <template #dropdown>
            <el-dropdown-menu class="account-menu">
              <el-dropdown-item v-for="item in accountMenus" :key="item.command" :command="item.command" :divided="item.divided" :class="{ 'is-current': route.path === item.command }"><component :is="item.icon" :size="20" :weight="route.path === item.command ? 'fill' : 'regular'" /><span>{{ $t(item.title) }}</span></el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </el-drawer>

    <RechargeDialog v-model="rechargeVisible" @paid="store.loadMe()" />
    <PlanDialog v-model="store.planOpen" tool="" @opened="reloadAccount()" />
    <DesktopLoginDialog v-model="store.desktopLoginOpen" />
  </div>
</template>

<style scoped>
.content.is-workspace { padding: 16px; overflow: hidden; }
.content.is-workspace > :deep(:first-child) { height: 100%; }
</style>
