<script setup>
import { t as uiText } from '../i18n/index.js'

import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { useUser } from '../store'
import { getBaseUrl, DL_WORKBENCH_ENABLED } from '../config'
import { User } from '../icons/index.js'
import DlEmbed from './DlEmbed.vue'

const props = defineProps({ channels: Boolean })
const user = useUser()
const loading = ref(true), confirmed = ref(''), error = ref('')
let revision = 0, timer
const session = () => JSON.stringify([getBaseUrl(), user.token])
const owner = () => JSON.stringify([getBaseUrl(), user.token, user.me?.id])
const allowed = computed(() => !!user.token && confirmed.value === owner() && user.me?.user_level === 'svip' && DL_WORKBENCH_ENABLED)

async function verify() {
  const ticket = ++revision, snapshot = session()
  loading.value = true
  error.value = ''
  try {
    if (!user.token) throw Error(uiText("请重新登录"))
    const me = await user.loadMe()
    if (ticket !== revision || snapshot !== session()) return
    const proof = user.meSession
    confirmed.value = (me?.id && me.id === user.me?.id)
      || (proof?.token === user.token && proof?.apiOrigin === getBaseUrl() && proof?.userId === user.me?.id)
      ? owner() : ''
  } catch (_) {
    if (ticket === revision && snapshot === session()) {
      confirmed.value = ''
      error.value = '暂时无法核验账号状态，请稍后重试。'
    }
  } finally {
    if (ticket === revision) loading.value = false
  }
}
function reset() { confirmed.value = ''; verify() }
watch(() => [user.token, props.channels], reset, { immediate: true })
watch(() => user.meSession, proof => {
  confirmed.value = proof?.token === user.token && proof?.apiOrigin === getBaseUrl()
    && proof?.userId === user.me?.id ? owner() : ''
})
onMounted(() => {
  window.addEventListener('focus', verify)
  window.addEventListener('tk-api-origin-changed', reset)
  timer = setInterval(verify, 30000)
})
onBeforeUnmount(() => { revision++;clearInterval(timer);window.removeEventListener('focus', verify);window.removeEventListener('tk-api-origin-changed', reset) })
</script>

<template>
  <div class="account-page">
    <header v-if="!channels"><h2>{{ $t("个人中心") }}</h2><p>{{ $t("查看账号信息与当前可用服务。") }}</p></header>
    <template v-if="!channels">
      <section class="account-card"><User :size="32" /><div><h3>{{ user.me?.username || $t("当前账号") }}</h3><p>{{ $t(user.userLevelLabel) }}</p></div><el-button :loading="loading" @click="verify">{{ $t("刷新账号") }}</el-button></section>
      <p v-if="error" role="alert">{{ $t(error) }}</p>
    </template>
    <template v-else>
      <DlEmbed v-if="allowed" channels-only />
      <p v-else-if="loading" role="status">{{ $t("正在核验账号状态…") }}</p>
      <section v-else class="account-card"><p role="status">{{ $t(error) || $t("该功能当前不可用。") }}</p><router-link to="/dl">{{ $t("返回工作台") }}</router-link></section>
    </template>
  </div>
</template>

<style scoped>
.account-page { padding:24px; }
h2 { font-size:var(--font-page-title); font-weight:700; margin:0 0 8px; }
header { margin-bottom:24px; } p { color:var(--color-text-secondary); line-height:1.6; }
.account-card,.service { display:flex; align-items:center; gap:16px; padding:24px; border:1px solid var(--color-border-secondary); border-radius:16px; background:white; max-width:800px; }
.account-card h3 { margin:0; font-size:var(--font-card-title); }.account-card p { margin:8px 0 0; }.account-card button { margin-left:auto; }
.service { margin-top:24px; color:var(--color-text-primary); text-decoration:none; }.service span { flex:1; }.service strong { font-size:var(--font-card-title); font-weight:600; }.service small { display:block; margin-top:8px; color:var(--color-text-secondary); font-size:var(--font-meta); }
.service:focus-visible { outline:3px solid #6941C6; outline-offset:3px; }
@media(max-width:640px) {.account-page {padding:16px}.account-card {flex-wrap:wrap}}
</style>
