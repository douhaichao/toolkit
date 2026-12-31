<script setup>
import { localePath } from '../i18n/index.js'
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Menu as MenuIcon, LogOut, LayoutGrid, Plug, ListChecks, ReceiptText, Share2, BarChart3, Users, Home, Wallet } from '../icons/index.js'
import { useUser } from '../store'
import { platformLogoFor } from '../platformLogos'
import { legacyPlatformMenus } from './legacyPlatformMenus'
import { money } from '../money'
import RechargeDialog from '../components/RechargeDialog.vue'
import LanguageSwitcher from '../components/LanguageSwitcher.vue'

const store = useUser()
const router = useRouter()
const route = useRoute()

const isMobile = ref(window.innerWidth <= 768)
const drawer = ref(false)
const rechargeVisible = ref(false)

// 合规按等级分口径：一/二级→「提取文本」；三级 / 管理员→「导出」「采集任务」
const act = computed(() => (store.canDownload ? '导出' : '提取文本'))
const tasksTitle = computed(() => (store.canDownload ? '采集任务' : '提取文本任务'))
const menus = computed(() => {
  const m = [
    { path: '/app', title: '首页', icon: LayoutGrid },
    ...legacyPlatformMenus(store.userLevel, act.value),
    { path: '/app/tasks', title: tasksTitle.value, icon: ListChecks },
    { path: '/app/open', title: '开放平台', icon: Plug },
    { path: '/app/usage', title: '使用记录', icon: ReceiptText },
    { path: '/app/referral', title: '分销推广', icon: Share2 },
  ]
  if (store.isAdmin) {
    m.push({ path: '/app/dashboard', title: '数据看板', icon: BarChart3 })
    m.push({ path: '/app/admin', title: '用户管理', icon: Users })
  }
  return m
})
const brand = computed(() => store.config.brand || 'Toolkit 工具平台')

function onResize() { isMobile.value = window.innerWidth <= 768 }
onMounted(async () => {
  window.addEventListener('resize', onResize)
  try { await store.loadConfig() } catch (e) {}
  try { await store.loadMe() } catch (e) {}
})
onUnmounted(() => window.removeEventListener('resize', onResize))

function go(path) { router.push(localePath(path)); drawer.value = false }
function logout() { store.logout(); router.push(localePath('/login')) }
</script>

<template>
  <div class="shell toolkit-shell legacy-shell">
    <!-- 桌面侧栏 -->
    <aside v-if="!isMobile" class="sider">
      <div class="brand" @click="go('/')" :title="$t(&quot;返回官网&quot;)">{{ $t(brand) }}</div>
      <nav class="nav">
        <router-link v-for="m in menus" :key="m.path" :to="m.path" :title="$t(m.title)" class="item" :class="{ active: route.path === m.path }" @click="go(m.path)">
          <img v-if="m.platform" :src="platformLogoFor(m.platform)" alt="" class="platform-nav-logo" /><component v-else :is="m.icon" :size="24" :weight="route.path === m.path ? 'fill' : 'regular'" /><span>{{ $t(m.title) }}</span>
        </router-link>
      </nav>
      <small class="platform-credit">{{ $t("快手标志图片来源：快手网站（kuaishou.com）") }}</small>
      <div class="acct">
        <div class="bal">{{ $t("余额 ") }}<b>¥{{ $t(money(store.total)) }}</b></div>
        <el-button type="primary" size="small" style="width:100%" @click="rechargeVisible = true"><Wallet :size="20" style="margin-right:8px" />{{ $t("充值") }}</el-button>
        <div class="user">{{ store.me && store.me.username }}
          <a class="logout" @click="logout"><LogOut :size="20" />{{ $t(" 退出") }}</a>
        </div>
        <a class="site-link" @click="go('/')"><Home :size="20" />{{ $t(" 返回官网") }}</a>
      </div>
    </aside>

    <!-- 移动顶栏 -->
    <header v-if="isMobile" class="mtop">
      <button type="button" class="icon-button" :aria-label="$t(&quot;打开导航菜单&quot;)" @click="drawer = true"><MenuIcon :size="24" /></button>
      <span class="brand-m">{{ $t(brand) }}</span>
      <span class="sp" />
      <LanguageSwitcher />
      <el-tag type="warning" @click="rechargeVisible = true">¥{{ $t(money(store.total)) }}</el-tag>
    </header>

    <main class="work" :class="{ mobile: isMobile }">
      <div v-if="!isMobile" class="legacy-language"><LanguageSwitcher /></div>
      <router-view @changed="store.loadMe()" @paid="store.loadMe()" />
    </main>

    <el-drawer class="toolkit-nav-drawer" v-model="drawer" direction="ltr" size="240px" :with-header="false">
      <div class="brand" @click="go('/')" :title="$t(&quot;返回官网&quot;)">{{ $t(brand) }}</div>
      <nav class="nav">
        <router-link v-for="m in menus" :key="m.path" :to="m.path" :title="$t(m.title)" class="item" :class="{ active: route.path === m.path }" @click="go(m.path)">
          <img v-if="m.platform" :src="platformLogoFor(m.platform)" alt="" class="platform-nav-logo" /><component v-else :is="m.icon" :size="24" :weight="route.path === m.path ? 'fill' : 'regular'" /><span>{{ $t(m.title) }}</span>
        </router-link>
      </nav>
      <small class="platform-credit">{{ $t("快手标志图片来源：快手网站（kuaishou.com）") }}</small>
      <div class="acct">
        <el-button type="primary" size="small" style="width:100%" @click="rechargeVisible = true; drawer = false">{{ $t("充值") }}</el-button>
        <a class="site-link" @click="go('/')"><Home :size="20" />{{ $t(" 返回官网") }}</a>
        <a class="logout" @click="logout"><LogOut :size="20" />{{ $t(" 退出") }}</a>
      </div>
    </el-drawer>

    <RechargeDialog v-model="rechargeVisible" @paid="store.loadMe()" />
  </div>
</template>

<style scoped>
.legacy-language { display: flex; justify-content: flex-end; margin-bottom: 12px; }
.platform-nav-logo { width: 24px; height: 24px; flex: none; object-fit: contain; }
.platform-credit { display: block; padding: 6px 14px; color: var(--color-text-tertiary); font-size: 11px; line-height: 1.4; }
</style>
