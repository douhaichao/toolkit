<script setup>
// 工作台模式标签（vidu.cn 同款分段样式）：同一类创作的不同模式各自是一条路由。
defineProps({ items: { type: Array, required: true } })   // [{ label, to }]
</script>

<template>
  <nav class="ws-tabs" :aria-label="$t(&quot;创作模式&quot;)">
    <router-link v-for="t in items" :key="t.to" :to="t.to" class="ws-tab" active-class="on" exact-active-class="on">{{ $t(t.label) }}</router-link>
  </nav>
</template>

<style scoped>
.ws-tabs { display: flex; gap: 4px; padding: 4px; border-radius: var(--radius-lg); background: rgba(255, 255, 255, .05); border: 1px solid var(--dark-border); }
.ws-tab { flex: 1; display: flex; align-items: center; justify-content: center; min-height: 44px; padding: 0 12px; border-radius: 12px;
  color: var(--color-text-secondary); font-size: var(--font-size-label); font-weight: 600; text-decoration: none; white-space: nowrap; transition: background-color .16s, color .16s; }
.ws-tab:hover { color: var(--color-text-primary); }
.ws-tab.on { background: rgba(255, 255, 255, .12); color: var(--color-text-primary); }
</style>
