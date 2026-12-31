<script setup>
// 数字人左栏的一个折叠分组：标题 + 必填/可选标记 + 当前取值摘要。
// 收起时只看摘要就知道这一项现在是什么，不用点开；内容用 v-show，收起不丢状态
// （待上传的附件、正在编辑的内容都还在）。
import { ChevronDown } from '../icons/index.js'

defineProps({
  name: { type: String, required: true },          // 用于 aria-controls 的 id
  title: { type: String, required: true },
  required: { type: Boolean, default: false },
  step: { type: Number, default: 0 },              // 必填项按顺序编号，可选项不编号
  summary: { type: String, default: '' },
  tone: { type: String, default: '' },             // '' | 'ok' | 'warn'
  open: { type: Boolean, default: false },
})
const emit = defineEmits(['update:open'])
</script>

<template>
  <section class="dhs" :class="{ open, required }">
    <button type="button" class="dhs-head" :aria-expanded="open" :aria-controls="`dh-sec-${name}`"
      @click="emit('update:open', !open)">
      <span v-if="step" class="dhs-step" aria-hidden="true">{{ step }}</span>
      <span class="dhs-title">{{ $t(title) }}</span>
      <span class="dhs-badge" :class="{ must: required }">{{ $t(required ? '必填' : '可选') }}</span>
      <span class="dhs-sum" :class="tone">{{ $t(summary) }}</span>
      <ChevronDown class="dhs-chev" :size="16" aria-hidden="true" />
    </button>
    <div v-show="open" :id="`dh-sec-${name}`" class="dhs-body">
      <slot />
    </div>
  </section>
</template>

<style scoped>
.dhs { border: 1px solid var(--dark-border); border-radius: var(--radius-lg); background: var(--dark-surface); }
.dhs.required { border-color: rgba(199, 210, 254, .55); }
.dhs-head { width: 100%; display: flex; align-items: center; gap: 8px; min-height: 48px; padding: 0 14px;
  border: 0; background: transparent; cursor: pointer; text-align: left; color: var(--color-text-primary); }
.dhs-step { flex: 0 0 auto; width: 20px; height: 20px; border-radius: 999px; display: inline-flex; align-items: center;
  justify-content: center; font-size: var(--font-size-meta); font-weight: 600; background: var(--color-text-brand); color: #fff; }
.dhs-title { flex: 0 0 auto; font-size: var(--font-size-label); font-weight: 600; }
.dhs-badge { flex: 0 0 auto; padding: 0 6px; border-radius: 6px; font-size: var(--font-size-meta); line-height: 18px;
  color: var(--color-text-tertiary); border: 1px solid var(--dark-border); }
.dhs-badge.must { color: var(--color-error-normal); border-color: currentColor; }
.dhs-sum { flex: 1 1 auto; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; text-align: right;
  font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.dhs-sum.ok { color: var(--color-success-normal); }
.dhs-sum.warn { color: var(--color-warning-normal); }
.dhs-chev { flex: 0 0 auto; color: var(--color-text-tertiary); transition: transform .15s; }
.dhs.open .dhs-chev { transform: rotate(180deg); }
.dhs-body { padding: 0 14px 14px; }
</style>
