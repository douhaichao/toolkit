<template>
  <el-config-provider :locale="elementLocale"><router-view /></el-config-provider>
</template>

<script setup>
import { computed } from 'vue'
import { ElConfigProvider } from 'element-plus'
import en from 'element-plus/es/locale/lang/en'
import zh from 'element-plus/es/locale/lang/zh-cn'
import { locale } from './i18n/index.js'
const elementLocale = computed(() => locale.value === 'en' ? en : zh)
</script>
