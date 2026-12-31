<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { locale, setLocale } from '../i18n/index.js'
import { getSiteLocale, localizeSitePath } from '../site/localePaths.mjs'
const route = useRoute()
const nextLocale = computed(() => locale.value === 'en' ? 'zh-CN' : 'en')
const publicTarget = computed(() => getSiteLocale(route?.path) ? {
  path: localizeSitePath(route.path, nextLocale.value), query: route.query, hash: route.hash,
} : null)
</script>

<template>
  <router-link
    v-if="publicTarget"
    :to="publicTarget"
    class="language-switcher"
    :lang="nextLocale"
  >{{ locale === 'en' ? '中文' : 'English' }}</router-link>
  <button v-else
    type="button"
    class="language-switcher"
    :lang="locale === 'en' ? 'zh-CN' : 'en'"
    @click="setLocale(locale === 'en' ? 'zh-CN' : 'en')"
  >{{ locale === 'en' ? '中文' : 'English' }}</button>
</template>

<style scoped>
.language-switcher { display: inline-flex; flex: none; align-items: center; justify-content: center; min-width: 84px; min-height: 44px; padding: 8px 12px; border: 1px solid var(--color-border); border-radius: var(--radius-m, 8px); background: var(--color-control-bg); color: var(--color-text-primary); font: inherit; font-size: var(--font-size-label, 15px); font-weight: 600; white-space: nowrap; text-decoration: none; cursor: pointer; }
.language-switcher:hover { background: var(--color-list-hover); }
.language-switcher:focus-visible { outline: 2px solid var(--color-primary, #6941C6); outline-offset: 3px; }
</style>
