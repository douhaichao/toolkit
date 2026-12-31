<script setup>
import { ref, computed } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { HelpCircle } from '../icons/index.js'
import api, { apiErr } from '../api'
import { useUser } from '../store'
import { yuan } from '../money'

const props = defineProps({ modelValue: Boolean })
const emit = defineEmits(['update:modelValue', 'paid'])
const store = useUser()

// 在线支付渠道全集；哪个可用由服务端 /api/config.methods 决定，未开放的置灰
const ONLINE_METHODS = [
  { value: 'wechat', label: '微信' },
  { value: 'alipay', label: '支付宝' },
]

const amount = ref(10)
const method = ref('wechat')
const qr = ref('')
const loading = ref(false)
let timer = null

const realPay = computed(() => store.config.payment_enabled && !store.config.recharge_test_mode)
function isMobile() { return /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent) || window.innerWidth <= 768 }

function close() {
  if (timer) { clearInterval(timer); timer = null }
  qr.value = ''
  emit('update:modelValue', false)
}

async function confirm() {
  const amt = Number(amount.value)
  if (!amt || amt < 5 || amt > 1000) { ElMessage.warning('单次充值金额需在 5 - 1000 元之间'); return }
  loading.value = true
  try {
    if (!realPay.value) {
      const { data } = await api.post('/api/recharge', { amount: Number(amount.value) })
      ElMessage.success(data.message || '充值成功')
      emit('paid'); close()
      return
    }
    const { data } = await api.post('/api/recharge/create', { amount: Number(amount.value), method: method.value })
    if (isMobile()) { location.href = data.url; return }
    qr.value = data.url_qrcode || data.url
    timer = setInterval(() => poll(data.order_no), 3000)
  } catch (e) {
    ElMessage.error(apiErr(e, '充值失败'))
  } finally { loading.value = false }
}

async function poll(orderNo) {
  try {
    const { data } = await api.get('/api/recharge/status/' + encodeURIComponent(orderNo))
    if (data.status === 'paid') {
      ElMessage.success('充值到账 ' + yuan(data.amount))
      emit('paid'); close()
    }
  } catch (e) {}
}
</script>

<template>
  <el-dialog :model-value="modelValue" :title="$t(&quot;充值&quot;)" width="360px" @update:model-value="close">
    <el-input v-model="amount" type="number" :min="5" :max="1000" :placeholder="$t(&quot;5 - 1000 元&quot;)">
      <template #prepend>¥</template>
    </el-input>
    <div class="rc-hint">{{ $t("单次充值 5 - 1000 元") }}</div>
    <!-- 渠道可用性以服务端 /api/config.methods 为准（支付宝待对接，置灰不隐藏） -->
    <el-radio-group v-if="realPay" v-model="method" style="margin-top:12px">
      <el-radio v-for="m in ONLINE_METHODS" :key="m.value" :value="m.value"
                :disabled="!store.canPayBy(m.value)">
        {{ $t(m.label) }}
        <el-tooltip v-if="!store.canPayBy(m.value)" :content="$t(&quot;尚未开通，敬请期待&quot;)" placement="top">
          <HelpCircle :size="14" class="rc-help" />
        </el-tooltip>
      </el-radio>
    </el-radio-group>

    <div v-if="qr" class="qr">
      <p>{{ $t("请用") }}{{ $t((ONLINE_METHODS.find((m) => m.value === method) || {}).label || '微信') }}{{ $t("扫码支付") }}</p>
      <img :src="qr" />
      <p class="hint">{{ $t("支付完成后自动到账") }}</p>
    </div>

    <template #footer>
      <el-button @click="close">{{ $t("取消") }}</el-button>
      <el-button type="primary" :loading="loading" @click="confirm">{{ $t("确认充值") }}</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.qr { text-align: center; margin-top: 14px; }
.qr img { width: 200px; height: 200px; }
.qr .hint { color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.rc-hint { color: var(--color-text-tertiary); font-size: var(--font-size-meta); margin-top: 6px; }
.rc-help { margin-left: 4px; color: var(--color-text-tertiary); vertical-align: -2px; cursor: help; }
</style>
