<script setup>
// 创作工作台版式（参照 vidu.cn 工作台）：左侧参数面板（模式标签 / 可滚动表单 / 底部固定行动）＋右侧画布。
// 路由 meta.workspace 为 true 时外壳去掉内边距，本组件铺满可视高度；窄屏上下堆叠。
defineProps({ canvasLabel: { type: String, default: '预览与结果' } })
</script>

<template>
  <div class="ws">
    <section class="ws-panel" :aria-label="$t(&quot;创作参数&quot;)">
      <div v-if="$slots.tabs" class="ws-tabs-wrap"><slot name="tabs" /></div>
      <div class="ws-scroll"><slot /></div>
      <div v-if="$slots.action" class="ws-action"><slot name="action" /></div>
    </section>
    <section class="ws-canvas" :aria-label="$t(canvasLabel)"><slot name="canvas" /></section>
  </div>
</template>

<style scoped>
.ws { display: grid; grid-template-columns: minmax(360px, 480px) minmax(0, 1fr); gap: 16px; height: 100%; min-height: 0; }
.ws-panel { display: flex; flex-direction: column; min-height: 0; }
.ws-tabs-wrap { flex: none; margin-bottom: 12px; }
.ws-scroll { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; padding-bottom: 12px; }
.ws-action { flex: none; padding-top: 12px; border-top: 1px solid var(--dark-border); }
.ws-canvas { position: relative; min-height: 0; overflow-y: auto; border-radius: var(--radius-hero); border: 1px solid var(--dark-border);
  background: radial-gradient(70% 50% at 50% 0%, rgba(37, 99, 235, .1), transparent 70%), #111116; }
@media (max-width: 1100px) { .ws { grid-template-columns: minmax(320px, 400px) minmax(0, 1fr); } }
@media (max-width: 768px) {
  .ws { display: flex; flex-direction: column; height: auto; }
  .ws-scroll { overflow: visible; }
  .ws-canvas { min-height: 420px; overflow: visible; }
}
</style>
