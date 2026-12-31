<script setup>
import { localePath } from '../i18n/index.js'
import { t, locale } from '../i18n/index.js'

import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Menu as MenuIcon, LogOut, BarChart3, SlidersHorizontal, ArrowLeft, ShieldCheck, Code2, MessageSquare, FileText, Ticket, PackageOpen, ShieldAlert, CircleDollarSign } from '../icons/index.js'
import { useUser } from '../store'
import BrandLogo from '../components/BrandLogo.vue'
import LanguageSwitcher from '../components/LanguageSwitcher.vue'

const store = useUser()
const router = useRouter()
const route = useRoute()

const isMobile = ref(window.innerWidth <= 768)
const drawer = ref(false)

const menus = [
  { path: '/admin/dashboard', title: '数据看板', icon: BarChart3 },
  { path: '/admin/manage', title: '运营管理', icon: SlidersHorizontal },
  { path: '/admin/redemption', title: '兑换码', icon: Ticket },
  { path: '/admin/proxy-prices', title: '代理价格', icon: CircleDollarSign },
  { path: '/admin/sk-usage', title: 'SK 消耗', icon: ShieldAlert },
  // 风格库、广告样板库与作品广场审核管理页已下线；热点工作台及其采集能力已退役。
  { path: '/admin/feedback', title: '问题反馈', icon: MessageSquare },
  { path: '/admin/content', title: '关于/帮助', icon: FileText },
  { path: '/admin/versions', title: '应用管理', icon: PackageOpen },
  { path: '/admin/devtools', title: '开发工具', icon: Code2 },
]
const brand = computed(() => store.config.brand || t("Toolkit 工具平台"))

function onResize() { isMobile.value = window.innerWidth <= 768 }
onMounted(async () => {
  window.addEventListener('resize', onResize)
  try { await store.loadConfig() } catch (e) {}
  try { await store.loadMe() } catch (e) {}
})
onUnmounted(() => window.removeEventListener('resize', onResize))

function go(path) { router.push(path); drawer.value = false }
function logout() { store.logout(); router.push(localePath('/login')) }
</script>

<template>
  <div class="shell toolkit-shell admin-shell">
    <!-- 桌面侧栏 -->
    <aside v-if="!isMobile" class="sider">
      <div class="brand">
        <BrandLogo :size="32" text :brand="brand" />
        <span class="brand-badge"><ShieldCheck :size="12" /> {{ $t('超级管理后台') }} </span>
      </div>
      <nav class="nav">
        <router-link v-for="m in menus" :key="m.path" :to="m.path" :title="$t(m.title)" class="item" :class="{ active: route.path === m.path }" @click="go(m.path)">
          <component :is="m.icon" :size="24" :weight="route.path === m.path ? 'fill' : 'regular'" /><span>{{ $t(m.title) }}</span>
        </router-link>
      </nav>
      <div class="acct">
        <div class="user">{{ store.me && store.me.username }}
          <a class="logout" @click="logout"><LogOut :size="20" /> {{ $t('退出') }} </a>
        </div>
        <a class="back-link" @click="go('/console')"><ArrowLeft :size="20" /> {{ $t('返回用户中心') }} </a>
      </div>
    </aside>

    <!-- 移动顶栏 -->
    <header v-if="isMobile" class="mtop">
      <button type="button" class="icon-button" :aria-label="$t('打开导航菜单')" @click="drawer = true"><MenuIcon :size="24" /></button>
      <span class="brand-m"> {{ $t('超级管理后台') }} </span>
      <span class="sp" />
      <LanguageSwitcher />
      <button type="button" class="icon-button" :aria-label="$t('返回用户中心')" @click="go('/console')"><ArrowLeft :size="24" /></button>
    </header>

    <main class="work" :class="{ mobile: isMobile }">
      <div v-if="!isMobile" class="admin-language"><LanguageSwitcher /></div>
      <router-view />
    </main>

    <el-drawer class="toolkit-nav-drawer" v-model="drawer" direction="ltr" size="240px" :with-header="false">
      <div class="brand">
        <BrandLogo :size="32" text :brand="brand" />
        <span class="brand-badge"><ShieldCheck :size="12" /> {{ $t('超级管理后台') }} </span>
      </div>
      <nav class="nav">
        <router-link v-for="m in menus" :key="m.path" :to="m.path" :title="$t(m.title)" class="item" :class="{ active: route.path === m.path }" @click="go(m.path)">
          <component :is="m.icon" :size="24" :weight="route.path === m.path ? 'fill' : 'regular'" /><span>{{ $t(m.title) }}</span>
        </router-link>
      </nav>
      <div class="acct">
        <a class="back-link" @click="go('/console')"><ArrowLeft :size="20" /> {{ $t('返回用户中心') }} </a>
        <a class="logout" @click="logout"><LogOut :size="20" /> {{ $t('退出') }} </a>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.admin-language { display: flex; justify-content: flex-end; margin-bottom: 12px; }
.brand-badge { white-space: normal; }
</style>
