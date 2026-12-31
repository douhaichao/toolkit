<script setup>
// 代理扣费功能页顶部常驻余额条：展示钱包余额 + 充值入口。自带充值弹窗，可复用于任意功能页。
// 暴露 refresh()，页面在扣费/结算后调用以刷新余额。
import { ref, onMounted } from 'vue'
import { Wallet } from '../icons/index.js'
import RechargeDialog from './RechargeDialog.vue'
import { getWallet } from '../proxyClient'
import { useUser } from '../store'

const store = useUser()
const balance = ref(null)
const rechargeVisible = ref(false)

async function refresh() {
  try {
    const w = await getWallet()
    balance.value = w.total_balance
  } catch (_) {
    balance.value = store.total
  }
}
async function onPaid() {
  await store.loadMe()
  await refresh()
}
onMounted(refresh)
defineExpose({ refresh })
</script>

<template>
  <div class="wallet-bar">
    <div class="wb-left">
      <Wallet :size="16" class="wb-icon" />
      <span class="wb-label">{{ $t("账户余额") }}</span>
      <span class="wb-amount">{{ $t(balance == null ? '—' : '¥' + Number(balance).toFixed(2)) }}</span>
    </div>
    <el-button size="small" @click="rechargeVisible = true">{{ $t("充值") }}</el-button>
    <RechargeDialog v-model="rechargeVisible" @paid="onPaid" />
  </div>
</template>

<style scoped>
.wallet-bar {
  display: flex; align-items: center; justify-content: space-between;
  gap: 12px; padding: 10px 16px; margin-bottom: 16px;
  border: 1px solid var(--color-border, #E5E7EB); border-radius: 10px;
  background: var(--color-bg-soft, #fafafa);
}
.wb-left { display: flex; align-items: center; gap: 8px; }
.wb-icon { color: var(--color-primary, #2563EB); }
.wb-label { color: var(--color-text-secondary, #686b70); font-size: var(--font-size-label); }
.wb-amount { font-weight: 600; font-variant-numeric: tabular-nums; }
</style>
