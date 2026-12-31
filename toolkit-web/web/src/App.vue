<template>
  <el-config-provider :locale="elementLocale"><router-view /></el-config-provider>
</template>

<script setup>
import { useRoute } from 'vue-router'
import { computed, onMounted, onBeforeUnmount, watch } from 'vue'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import en from 'element-plus/es/locale/lang/en'
import { locale } from './i18n/index.js'
import { useUser } from './store'
import { usesCloudTheme } from './ui/cloudTheme.mjs'
import { digitalHumanTasks, setDigitalHumanApplicationOwner } from './digitalHuman/taskCoordinator.js'

const user = useUser()
const route = useRoute()
// Scope the palette on html so Element Plus teleported menus/dialogs inherit it too.
watch(() => route.path, path => {
  if (typeof document !== 'undefined') document.documentElement.classList.toggle('theme-cloud', usesCloudTheme(path))
}, { immediate: true, flush: 'sync' })
onBeforeUnmount(() => document.documentElement.classList.remove('theme-cloud'))
const elementLocale = computed(() => locale.value === 'en' ? en : zhCn)
watch(() => user.meSession, session => {
  const owner = session?.userId && session.userId === user.me?.id
    && session.apiOrigin === location.origin && session.token === localStorage.getItem('tk')
    ? `${session.apiOrigin}|${session.userId}` : ''
  setDigitalHumanApplicationOwner(owner, session?.token)
  if (owner) void digitalHumanTasks.bootstrap(owner).catch(() => {})
}, { immediate: true, flush: 'sync' })

function onSessionStorage(event) {
  if (event.storageArea && event.storageArea !== localStorage) return
  if (event.key !== null && event.key !== 'tk') return
  if (user.meSession?.token === localStorage.getItem('tk')) return
  user.invalidateSession()
  if (localStorage.getItem('tk')) void user.loadMe().catch(() => {})
}
onMounted(() => window.addEventListener('storage', onSessionStorage))
onBeforeUnmount(() => window.removeEventListener('storage', onSessionStorage))
</script>
