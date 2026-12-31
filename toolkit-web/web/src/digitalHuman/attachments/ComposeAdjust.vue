<script setup>
// 结果页「调整插图」：改每张图的出现时间、版式、显示开关，提交后只重新渲染——
// 人物不重新生成，台词对齐也复用上次的结果（Web 时间线剪辑器上线前的轻量编辑）。
import { ref, watch } from 'vue'
import { ElMessage } from '../../i18n/messages.js'
import { composeStatus } from '../../dhClient'

const props = defineProps({
  composeId: { type: Number, default: 0 },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(['submit'])

const LAYOUTS = [
  { value: 'pip_top', label: '顶部卡片' },
  { value: 'split', label: '上半屏通栏' },
  { value: 'fullscreen', label: '全屏切入' },
]
const items = ref([])
const duration = ref(0)
const loading = ref(false)

async function load() {
  if (!props.composeId) return
  loading.value = true
  try {
    const st = await composeStatus(props.composeId)
    items.value = (st.items || []).map(it => ({ ...it }))
    duration.value = Number(st.duration) || 0
  } catch (e) { ElMessage.error(e?.response?.data?.detail || e?.message || '读取插图失败') }
  finally { loading.value = false }
}
watch(() => props.composeId, load, { immediate: true })

const valid = it => it.start >= 0 && it.end > it.start && (!duration.value || it.end <= duration.value + 0.5)
function submit() {
  if (!items.value.some(it => it.visible)) { ElMessage.warning('至少保留一张插图；都不要的话直接用无插图原片'); return }
  if (items.value.some(it => it.visible && !valid(it))) { ElMessage.warning('有插图的开始、结束时间不对，请检查'); return }
  emit('submit', items.value.map(({ label, start, end, layout, visible }) => ({ label, start, end, layout, visible })))
}
</script>

<template>
  <div class="ca">
    <p class="ca-tip">{{ $t('改时间、版式或隐藏某张图后重新合成：只重新渲染，人物不重新生成，按次收云端导出费。') }}</p>
    <p v-if="loading" class="ca-tip">{{ $t('正在读取插图…') }}</p>
    <div v-for="it in items" :key="it.label" class="ca-row" :class="{ off: !it.visible }">
      <b>{{ $t('图{n}', { n: String(it.label).replace(/^图/, '') }) }}</b>
      <span class="ca-shot">{{ $t('第{n}镜', { n: it.shot }) }}</span>
      <label>{{ $t('开始') }}
        <el-input-number v-model="it.start" :min="0" :max="duration || undefined" :step="0.1" :precision="1" size="small" controls-position="right" :disabled="busy || !it.visible" />
      </label>
      <label>{{ $t('结束') }}
        <el-input-number v-model="it.end" :min="0" :max="duration || undefined" :step="0.1" :precision="1" size="small" controls-position="right" :disabled="busy || !it.visible" />
      </label>
      <el-select v-model="it.layout" size="small" class="ca-layout" :disabled="busy || !it.visible" :aria-label="$t('版式')">
        <el-option v-for="l in LAYOUTS" :key="l.value" :value="l.value" :label="$t(l.label)" />
      </el-select>
      <el-switch v-model="it.visible" :disabled="busy" :aria-label="$t('显示')" />
    </div>
    <el-button type="primary" size="small" :loading="busy" :disabled="loading || !items.length" @click="submit">{{ $t('重新合成插图') }}</el-button>
  </div>
</template>

<style scoped>
.ca { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; text-align: left; }
.ca-tip { margin: 0; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.ca-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 6px 8px; border-radius: 8px; border: 1px solid var(--dark-border); }
.ca-row.off { opacity: .55; }
.ca-row b { font-size: var(--font-size-label); color: var(--color-text-brand); }
.ca-row label { display: inline-flex; align-items: center; gap: 4px; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.ca-row :deep(.el-input-number) { width: 96px; }
.ca-shot { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.ca-layout { width: 120px; }
</style>
