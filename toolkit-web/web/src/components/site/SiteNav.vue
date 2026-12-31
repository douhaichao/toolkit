<script setup>
import { useSiteMetadata } from '../../site/useSiteMetadata.js'
useSiteMetadata()
// 官网顶部导航（参照 vidu.cn）：页头上方透明、滚动后压暗；「产品功能」悬停或聚焦展开，
// 展开时整页模糊压暗；窄屏收进右侧抽屉。页面清单统一来自 site/sitePages.js。
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowRight, ChevronDown, ChevronRight, Menu as MenuIcon, X } from '../../icons/index.js'
import LanguageSwitcher from '../LanguageSwitcher.vue'
import BrandLogo from '../BrandLogo.vue'
import { PRODUCT_PAGES, SERVICE_PAGES, HELP_URL } from '../../site/sitePages.js'
import { stripSiteLocale } from '../../site/localePaths.mjs'
import { localePath } from '../../i18n/index.js'

const router = useRouter()
const route = useRoute()
const loggedIn = ref(typeof localStorage !== 'undefined' && !!localStorage.getItem('tk'))
const scrolled = ref(false)
const productOpen = ref(false)
const drawerOpen = ref(false)
const menuEl = ref(null)
let closeTimer = null

const publicPath = computed(() => stripSiteLocale(route.path))
const productActive = computed(() => publicPath.value.startsWith('/product/'))

function onScroll() { scrolled.value = window.scrollY > 8 }
function openProducts() { clearTimeout(closeTimer); productOpen.value = true }
// 从按钮移到面板之间有缝隙，稍等再收，避免鼠标经过缝隙时闪一下
function closeProductsSoon() { clearTimeout(closeTimer); closeTimer = setTimeout(() => { productOpen.value = false }, 140) }
function onMenuFocusOut(e) { if (!menuEl.value?.contains(e.relatedTarget)) productOpen.value = false }
function onKey(e) { if (e.key === 'Escape') productOpen.value = false }
function go(path) { drawerOpen.value = false; productOpen.value = false; router.push(localePath(path)) }

watch(() => route.fullPath, () => { productOpen.value = false; drawerOpen.value = false })
onMounted(() => {
  window.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('keydown', onKey)
  onScroll()
})
onBeforeUnmount(() => {
  window.removeEventListener('scroll', onScroll)
  window.removeEventListener('keydown', onKey)
  clearTimeout(closeTimer)
})
</script>

<template>
  <header class="site-nav" :class="{ 'is-solid': scrolled || productOpen }">
    <div class="wrap nav-in">
      <router-link :to="$localePath('/')" class="logo" :aria-label="$t(&quot;Toolkit 官网首页&quot;)"><BrandLogo :size="26" text /></router-link>
      <nav class="links" :aria-label="$t(&quot;官网导航&quot;)">
        <div ref="menuEl" class="menu" @mouseenter="openProducts" @mouseleave="closeProductsSoon" @focusout="onMenuFocusOut">
          <button type="button" class="nav-link" :class="{ on: productActive || productOpen }" aria-haspopup="true"
                  :aria-expanded="productOpen" aria-controls="site-product-menu" @click="productOpen = !productOpen">{{ $t("产品功能") }}<ChevronDown :size="16" class="caret" :class="{ up: productOpen }" />
          </button>
          <div v-show="productOpen" id="site-product-menu" class="menu-panel">
            <router-link v-for="p in PRODUCT_PAGES" :key="p.path" :to="$localePath(p.path)" class="menu-item" active-class="on">
              <span class="menu-txt"><b>{{ $t(p.label) }}</b><em>{{ $t(p.desc) }}</em></span>
              <ChevronRight :size="16" class="menu-go" />
            </router-link>
          </div>
        </div>
        <router-link v-for="p in SERVICE_PAGES" :key="p.path" :to="$localePath(p.path)" class="nav-link" active-class="on">{{ $t(p.label) }}</router-link>
        <a :href="$localePath(HELP_URL)" class="nav-link">{{ $t("帮助中心") }}</a>
      </nav>
      <LanguageSwitcher class="site-language" />
      <div class="nav-cta">
        <router-link v-if="loggedIn" to="/console" class="btn-pill btn-pill-sm">{{ $t("进入工作台") }}<ArrowRight :size="16" /></router-link>
        <template v-else>
          <router-link :to="$localePath('/login')" class="nav-login">{{ $t("登录") }}</router-link>
          <router-link :to="$localePath('/login')" class="btn-pill btn-pill-sm">{{ $t("注册账号") }}</router-link>
        </template>
      </div>
      <button type="button" class="nav-menu" :aria-label="$t(&quot;打开菜单&quot;)" @click="drawerOpen = true"><MenuIcon :size="24" /></button>
    </div>
  </header>
  <!-- 产品菜单展开时整页模糊压暗（vidu.cn 同款），点一下即收起 -->
  <div v-if="productOpen" class="nav-backdrop" aria-hidden="true" @click="productOpen = false" />

  <el-drawer v-model="drawerOpen" direction="rtl" size="300px" :with-header="false">
    <div class="drawer-head">
      <BrandLogo :size="26" text />
      <button type="button" class="nav-menu is-shown" :aria-label="$t(&quot;关闭菜单&quot;)" @click="drawerOpen = false"><X :size="22" /></button>
    </div>
    <nav class="drawer-nav" :aria-label="$t(&quot;官网导航&quot;)">
      <p class="drawer-group">{{ $t("产品功能") }}</p>
      <a v-for="p in PRODUCT_PAGES" :key="p.path" :href="$localePath(p.path)" :class="{ on: publicPath === p.path }" @click.prevent="go(p.path)">{{ $t(p.label) }}</a>
      <p class="drawer-group">{{ $t("服务") }}</p>
      <a v-for="p in SERVICE_PAGES" :key="p.path" :href="$localePath(p.path)" :class="{ on: publicPath === p.path }" @click.prevent="go(p.path)">{{ $t(p.label) }}</a>
      <a :href="$localePath(HELP_URL)">{{ $t("帮助中心") }}</a>
    </nav>
    <div class="drawer-cta">
      <a v-if="loggedIn" href="/console" class="btn-pill" @click.prevent="go('/console')">{{ $t("进入工作台") }}<ArrowRight :size="16" /></a>
      <template v-else>
        <a :href="$localePath('/login')" class="btn-pill" @click.prevent="go('/login')">{{ $t("注册账号") }}</a>
        <a :href="$localePath('/login')" class="drawer-login" @click.prevent="go('/login')">{{ $t("登录") }}</a>
      </template>
    </div>
  </el-drawer>
</template>

<style scoped>
.site-nav { position: fixed; inset: 0 0 auto; z-index: 40; border-bottom: 1px solid transparent; transition: background-color .18s, border-color .18s; }
.site-nav.is-solid { background: rgba(5, 5, 8, .8); border-bottom-color: var(--dark-border); -webkit-backdrop-filter: blur(16px); backdrop-filter: blur(16px); }
.site-language { margin-left: auto; flex: none; }
.nav-in { height: 64px; display: flex; align-items: center; gap: 18px; }
.logo { display: inline-flex; text-decoration: none; }
.links { display: flex; align-items: center; gap: 4px; flex: 1; }
.nav-link { position: relative; display: inline-flex; align-items: center; gap: 4px; height: 64px; padding: 0 12px; border: 0; background: transparent;
  color: var(--color-text-secondary); font: inherit; font-size: var(--font-size-label); font-weight: 500; text-decoration: none; cursor: pointer; }
.nav-link:hover, .nav-link.on { color: var(--color-text-primary); }
/* 当前页／展开项：文字下方短横线（vidu.cn 同款） */
.nav-link.on::after { content: ''; position: absolute; left: 12px; right: 12px; bottom: 14px; height: 2px; border-radius: 1px; background: var(--color-text-primary); }
.caret { transition: transform .16s; }
.caret.up { transform: rotate(180deg); }
.menu { position: relative; }
.menu-panel { position: absolute; top: 60px; left: 0; width: 400px; padding: 8px; border-radius: var(--radius-lg);
  border: 1px solid var(--dark-border-strong); background: rgba(16, 16, 20, .96); box-shadow: var(--shadow-top); }
.menu-item { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: var(--radius-m); text-decoration: none; }
.menu-item:hover, .menu-item:focus-visible, .menu-item.on { background: var(--color-list-hover); }
.menu-txt { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.menu-txt b { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.menu-txt em { font-style: normal; font-size: var(--font-size-meta); line-height: 1.5; color: var(--color-text-tertiary); }
.menu-go { flex: none; color: var(--color-text-tertiary); }
.nav-backdrop { position: fixed; inset: 64px 0 0; z-index: 30; background: rgba(5, 5, 8, .55); -webkit-backdrop-filter: blur(14px); backdrop-filter: blur(14px); }
.nav-cta { display: flex; align-items: center; gap: 18px; }
.nav-login { color: var(--color-text-primary); font-size: var(--font-size-label); font-weight: 600; text-decoration: none; }
.btn-pill-sm { min-height: 40px; padding: 0 18px; }
.nav-menu { display: none; width: 44px; height: 44px; align-items: center; justify-content: center; border: 0; border-radius: var(--radius-m);
  background: transparent; color: var(--color-text-primary); cursor: pointer; }
.nav-menu:hover { background: var(--color-list-hover); }
.nav-menu.is-shown { display: inline-flex; }
.drawer-head { display: flex; align-items: center; justify-content: space-between; padding: 4px 4px 12px; }
.drawer-nav { display: flex; flex-direction: column; }
.drawer-group { margin: 16px 12px 6px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.drawer-nav a { display: flex; align-items: center; min-height: 48px; padding: 0 12px; border-radius: var(--radius-m);
  color: var(--color-text-primary); font-size: var(--font-size-menu); text-decoration: none; }
.drawer-nav a:hover, .drawer-nav a.on { background: var(--color-list-hover); }
.drawer-nav a.on { font-weight: 600; }
.drawer-cta { display: grid; gap: 10px; margin-top: 20px; padding: 20px 4px 0; border-top: 1px solid var(--dark-border); }
.drawer-cta .btn-pill { justify-content: center; }
.drawer-login { display: flex; align-items: center; justify-content: center; min-height: 44px; border-radius: var(--radius-pill);
  border: 1px solid var(--dark-border-strong); color: var(--color-text-primary); font-weight: 600; text-decoration: none; }
@media (max-width: 1040px) {
  .links, .nav-cta { display: none; }
  .nav-menu { display: inline-flex; margin-left: 0; }
}
</style>
