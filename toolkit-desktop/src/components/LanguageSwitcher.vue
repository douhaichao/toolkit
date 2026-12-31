<script setup>
import { locale, setLocale } from '../i18n/index.js'
</script>

<template>
  <label class="language-switcher">
    <span class="sr-only">{{ locale === 'en' ? 'Language' : '语言' }}</span>
    <select :value="locale" :aria-label="locale === 'en' ? 'Language' : '语言'" @change="setLocale($event.target.value)">
      <option value="zh-CN" lang="zh-CN">中文</option>
      <option value="en" lang="en">English</option>
    </select>
  </label>
</template>

<style scoped>
.language-switcher { display: inline-flex; flex: none; align-items: center; }
select { min-height: 44px; max-width: 114px; padding: 8px 10px; border: 1px solid var(--color-border-primary); border-radius: var(--radius-m, 8px); background: var(--color-fill-white); color: var(--color-text-primary); font: inherit; font-size: 14px; cursor: pointer; }
select:focus-visible { outline: 2px solid var(--color-text-brand); outline-offset: 3px; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; }
</style>
