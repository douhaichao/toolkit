<script setup>
import { ref, computed, onUnmounted } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { MonitorSmartphone, Copy, RefreshCw } from '../icons/index.js'
import api, { apiErr } from '../api'

const props = defineProps({ modelValue: Boolean })
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const code = ref('')
const loading = ref(false)
const left = ref(0)      // 剩余有效秒数
let timer = null

function stopTimer() { if (timer) { clearInterval(timer); timer = null } }

async function gen() {
  loading.value = true
  code.value = ''
  try {
    const { data } = await api.post('/api/auth/handoff/create')
    code.value = data.code
    left.value = data.expires_in || 180
    stopTimer()
    timer = setInterval(() => {
      left.value -= 1
      if (left.value <= 0) { stopTimer(); code.value = '' }   // 过期后清空，提示重新生成
    }, 1000)
  } catch (e) {
    ElMessage.error(apiErr(e, '生成登录码失败'))
  } finally {
    loading.value = false
  }
}

async function copyCode() {
  if (!code.value) return
  try {
    await navigator.clipboard.writeText(code.value)
    ElMessage.success('登录码已复制')
  } catch (_) {
    ElMessage.warning('复制失败，请手动复制：' + code.value)
  }
}

// 打开时自动生成一枚登录码
function onOpen() { gen() }
function onClose() { stopTimer(); code.value = ''; left.value = 0 }

onUnmounted(stopTimer)
</script>

<template>
  <el-dialog :model-value="visible" :title="$t(&quot;登录桌面客户端&quot;)" width="440px"
    @update:model-value="visible = $event" @open="onOpen" @close="onClose">
    <div class="dl">
      <div class="dl-icon"><MonitorSmartphone :size="26" /></div>
      <p class="dl-lead">{{ $t("在桌面客户端登录页选择「从网页一键登录」，输入下方登录码即可，无需重新输入密码。") }}</p>

      <div class="dl-code" :class="{ empty: !code }">
        <span v-if="code" class="code-val">{{ $t(code) }}</span>
        <span v-else class="code-empty">{{ $t(loading ? '生成中…' : '登录码已过期，请重新生成') }}</span>
      </div>
      <div v-if="code" class="dl-left">{{ $t("有效期剩余 ") }}{{ $t(left) }}{{ $t(" 秒 · 仅可使用一次") }}</div>

      <div class="dl-actions">
        <el-button :disabled="!code" @click="copyCode">
          <template #icon><Copy :size="15" /></template>{{ $t("复制登录码 ") }}</el-button>
        <el-button type="primary" :loading="loading" @click="gen">
          <template #icon><RefreshCw :size="15" /></template>{{ $t("重新生成 ") }}</el-button>
      </div>

      <ol class="dl-steps">
        <li>{{ $t("打开桌面客户端，进入登录页") }}</li>
        <li>{{ $t("展开「从网页一键登录」，粘贴上面的登录码") }}</li>
        <li>{{ $t("点击登录即可用同一账号进入（网页端仍保持在线）") }}</li>
      </ol>
    </div>
  </el-dialog>
</template>

<style scoped>
.dl { text-align: center; }
.dl-icon { width: 52px; height: 52px; border-radius: var(--radius-lg); margin: 0 auto 14px;
  display: flex; align-items: center; justify-content: center; background: var(--grad-primary); color: #fff; box-shadow: var(--grad-shadow); }
.dl-lead { font-size: var(--font-size-body); color: var(--color-text-secondary); line-height: 1.6; margin: 0 auto 18px; max-width: 340px; }
.dl-code { height: 60px; display: flex; align-items: center; justify-content: center;
  border: 1px dashed var(--color-border-secondary); border-radius: var(--radius-lg); background: var(--color-fill-primary); }
.dl-code.empty { border-style: solid; }
.code-val { font-size: var(--font-size-page-title); font-weight: 600; letter-spacing: 6px; color: var(--color-text-primary);
  font-variant-numeric: tabular-nums; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.code-empty { font-size: var(--font-size-body); color: var(--color-text-tertiary); }
.dl-left { margin-top: 8px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.dl-actions { display: flex; gap: 10px; justify-content: center; margin: 18px 0 6px; }
.dl-steps { text-align: left; margin: 14px auto 0; padding-left: 20px; max-width: 360px;
  font-size: var(--font-size-meta); color: var(--color-text-secondary); line-height: 1.9; }
</style>
