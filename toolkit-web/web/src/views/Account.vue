<script setup>
import { localePath } from '../i18n/index.js'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useUser } from '../store'
import { money } from '../money'
import { User, Wallet, Crown, ReceiptText, CreditCard, CalendarClock, Share2, Plug, MonitorSmartphone, HelpCircle, Home, LogOut, Download, ArrowRight } from '../icons/index.js'
import RechargeDialog from '../components/RechargeDialog.vue'

const store = useUser(), router = useRouter()
const refreshing = ref(false), verified = ref(false), error = ref(''), rechargeVisible = ref(false)
let epoch = 0
const canOpenPrivateDownload = computed(() => verified.value && store.me?.user_level === 'svip')
const accountLinks = computed(() => [
  { path: '/console/usage', icon: ReceiptText, label: '使用记录', detail: '查看工具使用情况' },
  { path: '/console/billing', icon: CreditCard, label: '余额与账单', detail: '查询充值和消费' },
  { path: '/console/membership', icon: CalendarClock, label: '会员记录', detail: '查看权益与兑换码' },
  { path: '/console/referral', icon: Share2, label: '分销推广', detail: '管理邀请与佣金' },
  ...(verified.value ? [{ path: '/console/open', icon: Plug, label: '开放平台', detail: '查看接口文档与管理 API 密钥' }] : []),
])
async function refreshIdentity() {
  const ticket = ++epoch
  verified.value = false; refreshing.value = true; error.value = ''
  try { await store.loadMe(); if (ticket === epoch) verified.value = true }
  catch { if (ticket === epoch) error.value = '账号状态暂时无法读取，请重新读取。' }
  finally { if (ticket === epoch) refreshing.value = false }
}
async function openPrivateDownload() {
  await refreshIdentity()
  if (canOpenPrivateDownload.value) router.push('/console/tool/video-download')
}
function logout() { store.logout(); router.push(localePath('/login')) }
onMounted(refreshIdentity)
onBeforeUnmount(() => { epoch++ })
</script>

<template>
  <div class="account-page">
    <header class="account-heading"><div><h1>{{ $t("个人中心") }}</h1><p>{{ $t("管理账号、会员权益与使用记录。") }}</p></div><button class="quiet-button" :disabled="refreshing" @click="refreshIdentity">{{ $t(refreshing ? '正在读取…' : '刷新账号') }}</button></header>
    <div v-if="error" class="account-error" role="alert"><span>{{ $t(error) }}</span><button class="quiet-button" @click="refreshIdentity">{{ $t("重新读取") }}</button></div>
    <section class="profile-card">
      <span class="profile-symbol"><User :size="32" weight="fill" /></span>
      <div class="profile-copy"><h2>{{ store.me?.username || $t('当前账号') }}</h2><p>{{ $t(verified ? store.userLevelLabel : '正在确认账号状态') }}</p></div>
      <div class="balance"><span>{{ $t("账户余额") }}</span><strong>¥{{ $t(money(store.total)) }}</strong></div>
      <div class="profile-actions"><button class="primary-button" @click="rechargeVisible = true"><Wallet :size="20" />{{ $t("余额充值") }}</button><button class="quiet-button" @click="store.openPlan()"><Crown :size="20" />{{ $t(store.membership.isVip ? '会员续费' : '查看会员权益') }}</button></div>
    </section>
    <section class="account-section" aria-labelledby="account-services"><h2 id="account-services">{{ $t("账号服务") }}</h2><div class="account-links"><router-link v-for="item in accountLinks" :key="item.path" :to="item.path" class="service-link"><component :is="item.icon" :size="24" /><span><strong>{{ $t(item.label) }}</strong><small>{{ $t(item.detail) }}</small></span><ArrowRight :size="20" /></router-link></div></section>
    <section v-if="canOpenPrivateDownload" class="private-card" aria-labelledby="private-download-title"><span class="private-symbol"><Download :size="32" weight="fill" /></span><div><h2 id="private-download-title">{{ $t("视频号导出") }}</h2><p>{{ $t("当前账号可使用此项专属工具。") }}</p></div><button class="quiet-button" data-test="private-download-entry" :disabled="refreshing" @click="openPrivateDownload">{{ $t("进入工具") }}<ArrowRight :size="20" /></button></section>
    <section class="account-section"><h2>{{ $t("客户端与帮助") }}</h2><div class="utility-actions"><button class="quiet-button" @click="store.openDesktopLogin()"><MonitorSmartphone :size="20" />{{ $t("登录桌面客户端") }}</button><a class="quiet-button" :href="$localePath('/help/')"><HelpCircle :size="20" />{{ $t("帮助中心") }}</a><router-link class="quiet-button" :to="$localePath('/')"><Home :size="20" />{{ $t("返回官网") }}</router-link><button class="quiet-button" @click="logout"><LogOut :size="20" />{{ $t("退出登录") }}</button></div></section>
    <RechargeDialog v-model="rechargeVisible" @paid="refreshIdentity" />
  </div>
</template>

<style scoped>
/* 个人中心：颜色全部取语义变量，深色工作台下自动变深（DESIGN-SYSTEM.md 第9章） */
.account-page{max-width:1120px;margin:0 auto;color:var(--color-text-primary)}
.account-heading{display:flex;justify-content:space-between;align-items:center;gap:20px;flex-wrap:wrap;margin-bottom:28px}
h1{font-size:var(--font-size-page-title);line-height:1.3;font-weight:700;margin:0 0 8px}h2{font-size:var(--font-size-section-title);font-weight:700;margin:0 0 8px}p{font-size:var(--font-size-body);line-height:1.6;color:var(--color-text-secondary);margin:0}
.profile-card,.private-card{display:flex;align-items:center;flex-wrap:wrap;gap:24px;padding:28px;background:var(--color-fill-white);border:1px solid var(--color-border-secondary);border-radius:var(--radius-hero)}
.profile-card{background:radial-gradient(70% 140% at 0% 0%,rgba(37,99,235,.22),transparent 60%),radial-gradient(60% 140% at 100% 100%,rgba(147,51,234,.18),transparent 60%),var(--color-fill-white)}
.profile-symbol,.private-symbol{display:grid;place-items:center;width:56px;height:56px;flex:none;background:var(--color-selected-bg);color:var(--color-selected-text);border-radius:50%}
.profile-copy{flex:1;min-width:180px}.profile-copy h2{overflow-wrap:anywhere}.balance{display:flex;flex-direction:column;gap:8px}.balance>span{color:var(--color-text-tertiary);font-size:var(--font-size-meta)}.balance strong{font-size:var(--font-size-section-title);font-weight:700;font-variant-numeric:tabular-nums}
.profile-actions,.utility-actions{display:flex;gap:12px;flex-wrap:wrap}.profile-actions{flex-basis:100%;padding-top:4px}
.quiet-button,.primary-button{display:inline-flex;justify-content:center;align-items:center;gap:8px;min-height:44px;padding:10px 18px;border:1px solid var(--color-border-secondary);border-radius:var(--radius-pill);font:inherit;font-size:var(--font-size-label);font-weight:600;cursor:pointer;text-decoration:none;background:var(--color-control-bg);color:var(--color-text-primary);transition:background-color .16s}
.primary-button{background:var(--color-cta-bg,var(--grad-primary));border-color:transparent;color:var(--color-cta-text,#fff)}.primary-button:hover{background:var(--color-cta-bg-hover,var(--grad-primary-hover))}.quiet-button:hover{background:var(--color-list-hover)}
.quiet-button:focus-visible,.primary-button:focus-visible,.service-link:focus-visible{outline:3px solid var(--color-focus-ring);outline-offset:3px}button:disabled{opacity:.6;cursor:wait}
.account-section{margin-top:32px}.account-section>h2{margin-bottom:16px}.account-links{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.service-link{display:flex;align-items:center;gap:16px;border:1px solid var(--color-border-secondary);border-radius:var(--radius-lg);padding:20px;background:var(--color-fill-white);color:var(--color-text-brand);text-decoration:none;transition:background-color .16s,border-color .16s}
.service-link>span{display:flex;flex:1;flex-direction:column;gap:6px}.service-link strong{font-size:var(--font-size-card-title);font-weight:600;color:var(--color-text-primary)}.service-link small{font-size:var(--font-size-meta);color:var(--color-text-tertiary)}.service-link:hover{background:var(--color-list-hover);border-color:var(--color-card-hover-border)}
.private-card{margin-top:24px}.private-card>div{flex:1;min-width:160px}.private-card h2{font-size:var(--font-size-card-title);font-weight:600}.private-symbol{background:var(--color-info-bg);color:var(--color-category-download)}
.account-error{display:flex;align-items:center;gap:16px;flex-wrap:wrap;background:var(--color-error-bg);color:var(--color-error-normal);padding:16px;border-radius:var(--radius-lg);margin-bottom:20px}
@media(max-width:600px){h1{font-size:28px}.account-links{grid-template-columns:1fr}.profile-card,.private-card{padding:20px}.profile-copy{min-width:120px}.balance{flex-basis:100%}.profile-actions>*{flex:1}.private-card>button{width:100%}}
</style>
