<script setup>
import { ChevronDown } from '../icons/index.js'

defineProps({
  name: { type: String, required: true },
  title: { type: String, required: true },
  required: { type: Boolean, default: false },
  step: { type: Number, default: 0 },
  summary: { type: String, default: '' },
  tone: { type: String, default: '' },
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
      <ChevronDown class="dhs-chev" :size="20" aria-hidden="true" />
    </button>
    <div v-show="open" :id="`dh-sec-${name}`" class="dhs-body"><slot /></div>
  </section>
</template>

<style scoped>
.dhs { border: 1px solid var(--color-border-secondary); border-radius: var(--radius-lg); background: var(--color-fill-white); }
.dhs.required { border-color: var(--color-text-brand); }
.dhs-head { width: 100%; display: flex; align-items: center; gap: 8px; min-height: 48px; padding: 10px 16px;
  border: 0; border-radius: inherit; background: transparent; cursor: pointer; text-align: left; color: var(--color-text-primary); }
.dhs-head:hover { background: var(--color-list-hover); }
.dhs-head:focus-visible { outline: 2px solid var(--color-text-brand); outline-offset: 3px; }
.dhs-step { flex: 0 0 auto; width: 24px; height: 24px; border-radius: 999px; display: inline-flex; align-items: center;
  justify-content: center; font-size: var(--font-meta); font-weight: 600; background: var(--color-text-brand); color: var(--color-fill-white); }
.dhs-title { flex: 0 0 auto; font-size: var(--font-label); font-weight: 600; }
.dhs-badge { flex: 0 0 auto; padding: 1px 7px; border-radius: 6px; font-size: var(--font-meta); line-height: 20px;
  color: var(--color-text-tertiary); border: 1px solid var(--color-border-primary); }
.dhs-badge.must { color: var(--color-error-normal); border-color: currentColor; }
.dhs-sum { flex: 1 1 auto; min-width: 0; text-align: right; font-size: var(--font-meta); color: var(--color-text-secondary); overflow-wrap: anywhere; }
.dhs-sum.ok { color: var(--color-success-normal); }
.dhs-sum.warn { color: var(--color-warning-normal); }
.dhs-chev { flex: 0 0 auto; color: var(--color-text-tertiary); transition: transform .15s; }
.dhs.open .dhs-chev { transform: rotate(180deg); }
.dhs-body { padding: 0 16px 16px; }
@media (max-width: 600px) { .dhs-head { flex-wrap: wrap; } .dhs-sum { order: 1; flex-basis: 100%; text-align: left; } }
@media (prefers-reduced-motion: reduce) { .dhs-chev { transition: none; } }
</style>
