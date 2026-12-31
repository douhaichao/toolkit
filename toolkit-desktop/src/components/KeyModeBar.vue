<template>
  <!-- Key 模式提示条：常驻在各 AI 生成页顶部，让用户一眼知道当前走哪条链路、钱从哪扣、这次要扣多少。 -->
  <div class="kmb" :class="official ? 'is-official' : 'is-cyok'">
    <component :is="official ? ShieldCheck : KeyRound" :size="20" class="kmb-ic" />
    <template v-if="official">
      <span class="kmb-name">{{ $t("官方Key · 代理模式") }}</span>
      <!-- 本次金额：随页面当前选择（模型/时长/张数）实时变化；实际扣费仍以确认框的服务端报价为准 -->
      <span v-if="est" class="kmb-cost">{{ $t("本次") }}{{ est.isHold ? $t("最多") : '' }}{{ $t("扣") }} <b>¥{{ est.cost.toFixed(2) }}</b><template v-if="est.isHold">{{ $t("（按量结算多退）") }}</template></span>
      <span v-else-if="model && priced === false" class="kmb-low"><AlertCircle :size="13" /> {{ $t("代理模式不支持该模型（无法报价）") }}</span>
      <span class="kmb-bal" v-if="balance !== null">{{ $t("余额") }} <b>¥{{ balance.toFixed(2) }}</b></span>
      <span v-if="opsDisabled && props.kind !== 'video-insights'" class="kmb-low"><AlertCircle :size="13" /> {{ $t("运营暂未开放代理模式，请切换为自己的 Key") }}</span>
      <span v-else-if="insufficient" class="kmb-low strong">
        <AlertCircle :size="13" /> {{ $t("余额不足（本次需 ¥") }}{{ est.cost.toFixed(2) }}）<a class="kmb-charge" @click="goRecharge">{{ $t("去充值") }}</a>
      </span>
      <span v-else-if="lowBalance" class="kmb-low"><AlertCircle :size="13" /> {{ $t("余额偏低") }} <a class="kmb-charge" @click="goRecharge">{{ $t("去充值") }}</a></span>
    </template>
    <template v-else>
      <span class="kmb-name">{{ $t("自己的Key · CYOK模式") }}</span>
      <span class="kmb-desc">{{ $t("模型费用走你的阿里云账户；附件费用按平台规则另计") }}</span>
      <span class="kmb-bal" :class="{ miss: !cyokReady }">
        {{ cyokReady ? $t("已配置百炼 Key") : $t("未配置百炼 Key") }}
      </span>
    </template>
    <a class="kmb-switch" @click="openModelSettings()">{{ $t("切换模式") }}</a>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { ShieldCheck, KeyRound, AlertCircle } from '../icons/index.js'
import { isOfficialMode, onKeyModeChanged } from '../keyMode'
import { hasSecret } from '../localKeys'
import { proxyStatus, estimateLocalCost } from '../proxyGen'
import { openExternal } from '../api'
import { openModelSettings, onKeysSaved } from '../uiBus'

// 页面把当前选择传进来（都可选）：kind 仅语义占位；model + params(duration/n) 用于实时估价。
const props = defineProps({
  kind: { type: String, default: '' },
  model: { type: String, default: '' },
  params: { type: Object, default: () => ({}) },
})

const official = ref(isOfficialMode())
const cyokReady = ref(!official.value && hasSecret('key_qwen'))
const balance = ref(null)
const lowBalance = ref(false)
const opsDisabled = ref(true)   // 运营侧 proxy_enabled=false：官方模式下高亮提醒切换
const prices = ref(null)         // /api/proxy/status 的价目（{model: {unit, price}}）

// 实时估价：模型/参数变化即重算（与后端同规则，向上取整；chat/asr/vl 为预扣上限）
const est = computed(() => {
  if (!official.value || !prices.value) return null
  if (props.kind !== 'asr' && !props.model) return null
  return estimateLocalCost(prices.value, props.model, { ...(props.params || {}), kind: props.kind })
})
// 传了模型但报不出价（不在价目表/自定义 model id）；asr 不按 model 报价，跳过此判断
const priced = computed(() => {
  if (props.kind === 'asr' || !prices.value || !props.model) return null
  return !!prices.value[(props.model || '').trim()]
})
const insufficient = computed(() => !!(est.value && balance.value !== null && est.value.cost > balance.value))

const RECHARGE_URL = 'https://site.example.invalid/console'
function goRecharge() { openExternal(RECHARGE_URL).catch(() => window.open(RECHARGE_URL, '_blank')) }

async function refresh() {
  official.value = isOfficialMode()
  cyokReady.value = !official.value && hasSecret('key_qwen')
  if (!official.value || props.kind === 'video-insights') return
  try {
    const s = await proxyStatus()
    balance.value = Number(s.total_balance || 0)
    lowBalance.value = balance.value < 5
    opsDisabled.value = s.enabled !== true || s.key_configured !== true
    prices.value = s.prices || null
  } catch (_) { opsDisabled.value = true; balance.value = null; prices.value = null }
}

// 生成一次后余额变了，供页面主动刷新（run 完成后调用）。
defineExpose({ refresh })

let offMode = null
let offKeys = null
onMounted(() => { refresh(); offMode = onKeyModeChanged(refresh); offKeys = onKeysSaved(refresh) })
onBeforeUnmount(() => { offMode?.(); offKeys?.() })
</script>

<style scoped>
.kmb {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  padding: 7px 12px; margin-bottom: var(--space-lg);
  border-radius: var(--radius-m); font-size: var(--font-meta);
  border: 1px solid var(--color-border-primary);
}
/* 官方代理：浅蓝紫渐变底（对齐设计规范的浅渐变卡），一眼与 CYOK 区分 */
.kmb.is-official { background: linear-gradient(135deg, #eff4ff 0%, #f5f0ff 100%); }
.kmb.is-official .kmb-ic { color: #5645a1; }
.kmb.is-cyok { background: var(--color-fill-white, #fff); }
.kmb.is-cyok .kmb-ic { color: var(--color-text-secondary); }
.kmb-name { font-weight: 600; color: var(--color-text-primary); }
.kmb-desc { color: var(--color-text-tertiary); }
.kmb-cost { color: var(--color-text-secondary); font-variant-numeric: tabular-nums; }
.kmb-cost b { font-weight: 700; color: #5645a1; }
.kmb-bal { color: var(--color-text-secondary); font-variant-numeric: tabular-nums; }
.kmb-bal b { font-weight: 600; color: var(--color-text-primary); }
.kmb-bal.miss { color: var(--color-warning-normal, #af7b0b); }
.kmb-low { display: inline-flex; align-items: center; gap: 3px; color: var(--color-warning-normal, #af7b0b); }
.kmb-low.strong { color: var(--color-error-normal, #b53333); font-weight: 600; }
.kmb-charge { color: var(--color-text-brand); cursor: pointer; font-weight: 600; margin-left: 2px; }
.kmb-switch { margin-left: auto; color: var(--color-text-brand); cursor: pointer; font-weight: 600; white-space: nowrap; }
</style>
