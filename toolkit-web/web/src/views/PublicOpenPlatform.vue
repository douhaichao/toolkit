<script setup>
import OpenPlatform from './OpenPlatform.vue'
import BrandLogo from '../components/BrandLogo.vue'
</script>

<template>
  <div class="open-site">
    <header class="open-nav">
      <router-link to="/" :aria-label="$t(&quot;Toolkit 首页&quot;)"><BrandLogo /></router-link>
      <nav><router-link to="/">{{ $t("首页") }}</router-link><a :href="$localePath('/help/')">{{ $t("帮助中心") }}</a><router-link :to="$localePath('/login?redirect=%2Fconsole%2Fopen')">{{ $t("管理密钥") }}</router-link></nav>
    </header>
    <main><OpenPlatform public-only /></main>
  </div>
</template>

<style scoped>
.open-site{min-height:100vh;background:#f7faff;color:#0e1318}
.open-nav{display:flex;align-items:center;justify-content:space-between;gap:20px;flex-wrap:wrap;padding:20px max(24px,calc((100% - 1120px)/2));background:#fff;border-bottom:1px solid #e1eaff}
.open-nav nav{display:flex;gap:24px;flex-wrap:wrap}.open-nav a{color:#2563eb;text-decoration:none}
main{max-width:1120px;margin:auto;padding:40px 24px}
a:focus-visible{outline:3px solid #2563eb;outline-offset:4px}
</style>
