<script setup>
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { locale } from '../i18n/index.js'
import { createLocaleRequestGuard } from '../i18n/metadata-request.mjs'
import { ElMessage } from '../i18n/messages.js'
import { Crown, Infinity as InfinityIcon, HelpCircle } from '../icons/index.js'
import api, { apiErr } from '../api'
import { useUser } from '../store'
import { money } from '../money'

// 在线支付渠道全集；哪个可用由服务端 /api/config.methods 决定，未开放的置灰
const ONLINE_METHODS = [
  { value: 'wechat', label: '微信支付' },
  { value: 'alipay', label: '支付宝' },
]

const props = defineProps({
  modelValue: Boolean,
  tool: { type: String, default: '' },
  toolName: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'opened'])
const store = useUser()

const plans = ref([])
const plansRequests = createLocaleRequestGuard(() => locale.value)
onBeforeUnmount(() => plansRequests.dispose())
let needsInitialPlans = false
async function loadPlans() {
  const request = plansRequests.begin()
  try {
    const rows = (await api.get('/api/plans')).data.rows || []
    if (!request.isCurrent() || !props.modelValue) return
    if (needsInitialPlans) {
      plans.value = rows
      picked.value = allPlan.value ? allPlan.value.code : (platformPlans.value[0]?.code || '')
      needsInitialPlans = false
    } else {
      // A language change must not replace the selected plan or payment quote.
      plans.value = plans.value.map(plan => ({ ...plan, name: rows.find(row => row.code === plan.code)?.name || plan.name }))
    }
  } catch (e) {
    if (request.isCurrent() && props.modelValue && needsInitialPlans) ElMessage.error(apiErr(e, '套餐加载失败'))
  }
}
watch(locale, () => {
  if (props.modelValue) loadPlans()
})
const period = ref('monthly')
const picked = ref('')
const qr = ref('')
const method = ref('wechat')
const loading = ref(false)
let timer = null

const isTest = computed(() => store.config.recharge_test_mode)           // 测试模式：直接开通
const canOnline = computed(() => store.config.payment_enabled && !isTest.value)  // 微信/支付宝可用
function isMobile() { return /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent) || window.innerWidth <= 768 }

const allPlan = computed(() => plans.value.find((p) => p.scope === 'all') || null)
const platformPlans = computed(() => plans.value.filter((p) => p.scope === 'platform'))

function priceOf(p) { return period.value === 'yearly' ? p.yearly_price : p.monthly_price }
function originOf(p) { return period.value === 'yearly' ? p.original_yearly : p.original_monthly }
const unit = computed(() => (period.value === 'yearly' ? '/年' : '/月'))
const pickedPlan = computed(() => plans.value.find((p) => p.code === picked.value) || null)
const currentPrice = computed(() => (pickedPlan.value ? priceOf(pickedPlan.value) : 0))
const confirmText = computed(() => {
  if (isTest.value) return '立即开通'
  if (method.value === 'balance') return `余额支付 ¥${money(currentPrice.value)}`
  return '去支付'
})

watch(() => props.modelValue, async (v) => {
  if (!v) { plansRequests.begin(); return }
  needsInitialPlans = true
  qr.value = ''
  if (!store.config.payment_enabled) method.value = 'balance'   // 未配在线支付时默认余额支付
  // 选中的渠道若已被服务端下架（如支付宝未对接），退回第一个可用渠道，避免提交必失败的请求
  else if (method.value !== 'balance' && !store.canPayBy(method.value)) {
    method.value = store.payMethods[0] || 'balance'
  }
  await loadPlans()
})

function close() {
  plansRequests.begin()
  if (timer) { clearInterval(timer); timer = null }
  qr.value = ''
  emit('update:modelValue', false)
}

async function confirm() {
  if (!picked.value) { ElMessage.warning('请选择要开通的平台'); return }
  const payload = { tool: picked.value, plan_code: picked.value, period: period.value }
  loading.value = true
  try {
    if (isTest.value) {                     // 测试模式：直接开通
      await api.post('/api/subscribe/test', payload)
      ElMessage.success('已开通（测试模式）')
      store.loadMe(); emit('opened'); close(); return
    }
    if (method.value === 'balance') {       // 余额支付：立即扣余额开通 / 续费
      await api.post('/api/subscribe/balance', payload)
      ElMessage.success('已用余额开通')
      store.loadMe(); emit('opened'); close(); return
    }
    const { data } = await api.post('/api/subscribe/create', { ...payload, method: method.value })
    if (isMobile()) { location.href = data.url; return }
    qr.value = data.url_qrcode || data.url
    timer = setInterval(() => poll(data.order_no), 3000)
  } catch (e) {
    ElMessage.error(apiErr(e, '开通失败'))
  } finally { loading.value = false }
}

async function poll(orderNo) {
  try {
    const { data } = await api.get('/api/recharge/status/' + encodeURIComponent(orderNo))
    if (data.status === 'paid') { ElMessage.success('开通成功'); emit('opened'); close() }
  } catch (e) {}
}
</script>

<template>
  <el-dialog :model-value="modelValue" :title="$t(&quot;开通全平台VIP&quot;)" width="560px" @update:model-value="close">
    <template v-if="!qr">
      <div class="period">
        <el-radio-group v-model="period" size="default">
          <el-radio-button value="monthly">{{ $t("按月") }}</el-radio-button>
          <el-radio-button value="yearly">{{ $t("按年 · 更省") }}</el-radio-button>
        </el-radio-group>
      </div>

      <div class="list">
        <!-- 全平台VIP：具体权益以当前购买页和服务端规则为准 -->
        <div v-if="allPlan" class="row row-all on">
          <div class="row-l">
            <div class="pn"><Crown :size="15" /> {{ $t(allPlan.name) }} <span class="unlimited"><InfinityIcon :size="12" />{{ $t(" 无限次") }}</span></div>
            <div class="tagline">{{ $t("已开放平台文案提取不限次 · 相应桌面客户端权益") }}</div>
          </div>
          <div class="row-r">
            <div class="price">¥{{ $t(money(priceOf(allPlan))) }}<span class="u">{{ $t(unit) }}</span></div>
            <div v-if="originOf(allPlan) > priceOf(allPlan)" class="origin">¥{{ $t(money(originOf(allPlan))) }}</div>
          </div>
        </div>
      </div>

      <div class="note note-info">{{ $t(" 会员可按月 ¥") }}{{ $t(money(allPlan ? allPlan.monthly_price : 39.9)) }}{{ $t(" 或按年 ¥") }}{{ $t(money(allPlan ? allPlan.yearly_price : 399)) }}{{ $t(" 开通；AI 创作按量计费，具体权益以当前规则为准。 ") }}</div>

      <el-radio-group v-if="!isTest" v-model="method" class="pay-method">
        <!-- 渠道可用性以服务端 /api/config.methods 为准：未开放的置灰不隐藏，
             让用户知道有这个渠道、只是暂未开通（支付宝待对接） -->
        <template v-if="canOnline">
          <el-radio v-for="m in ONLINE_METHODS" :key="m.value" :value="m.value"
                    :disabled="!store.canPayBy(m.value)">
            {{ $t(m.label) }}
            <el-tooltip v-if="!store.canPayBy(m.value)" :content="$t(&quot;尚未开通，敬请期待&quot;)" placement="top">
              <HelpCircle :size="14" class="pm-help" />
            </el-tooltip>
          </el-radio>
        </template>
        <el-radio value="balance">{{ $t("余额支付（余额 ¥") }}{{ $t(money(store.total)) }}）</el-radio>
      </el-radio-group>
    </template>

    <div v-else class="qr">
      <p>{{ $t("请用") }}{{ $t((ONLINE_METHODS.find((m) => m.value === method) || {}).label || '微信支付') }}{{ $t("扫码支付") }}</p>
      <img :src="qr" />
      <p class="hint">{{ $t("支付完成后自动开通") }}</p>
    </div>

    <template #footer>
      <el-button @click="close">{{ $t("取消") }}</el-button>
      <el-button v-if="!qr" type="primary" :loading="loading" @click="confirm">
        {{ $t(confirmText) }}
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.period { margin-bottom: 16px; }
.list { display: flex; flex-direction: column; gap: 10px; }
/* 「无限次」卖点强调：实心品牌蓝胶囊（弹窗内主按钮已是渐变，避免堆叠渐变故用纯色） */
.unlimited { display: inline-flex; align-items: center; gap: 3px; vertical-align: middle;
  margin-left: 6px; padding: 2px 8px; border-radius: var(--radius-pill);
  font-size: var(--font-size-meta); font-weight: 600; color: #fff; background: #2563eb;
  box-shadow: 0 2px 6px rgba(37, 99, 235, .28); }
.unlimited svg { flex-shrink: 0; }
.row { position: relative; display: flex; align-items: center; justify-content: space-between;
  border: 1px solid var(--color-border-secondary); border-radius: var(--radius-lg);
  padding: 16px 18px; cursor: pointer; transition: border-color .15s, box-shadow .15s, background .15s; }
.row:hover { border-color: var(--color-text-secondary); }
.row.on { border-color: var(--color-text-primary); box-shadow: 0 0 0 1px var(--color-text-primary) inset; }
.row-all { background: var(--color-nav-bg); }
.row .check { position: absolute; top: 10px; left: 10px; width: 20px; height: 20px; border-radius: 50%;
  background: var(--color-text-primary); color: #fff; display: flex; align-items: center; justify-content: center; }
.row-l { min-width: 0; }
.pn { display: flex; align-items: center; gap: 6px; font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.pn :deep(svg) { color: var(--color-text-brand); }
.tagline { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-top: 3px; }
.row-r { text-align: right; flex: none; }
.price { font-size: var(--font-size-card-title); font-weight: 600; color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.price .u { font-size: var(--font-size-meta); font-weight: 400; color: var(--color-text-tertiary); margin-left: 1px; }
.origin { font-size: var(--font-size-meta); color: var(--color-text-quaternary); text-decoration: line-through; font-variant-numeric: tabular-nums; }
.note { margin-top: 16px; padding: 12px 14px; border-radius: var(--radius-m); font-size: var(--font-size-meta); line-height: 1.6;
  color: var(--color-error-normal); background: var(--color-error-bg); }
.note-info { color: var(--color-info-normal, #2c84db); background: var(--color-info-bg, #eef5fd); }
.pay-method { margin-top: 16px; }
.pm-help { margin-left: 4px; color: var(--color-text-tertiary); vertical-align: -2px; cursor: help; }
.qr { text-align: center; }
.qr img { width: 200px; height: 200px; }
.qr .hint { color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
</style>
