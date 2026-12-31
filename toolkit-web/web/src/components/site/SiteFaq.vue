<script setup>
// 官网各页的常见问题：数据来自 site/siteContent.js 的 FAQ（按页面归类）。
import { ArrowRight } from '../../icons/index.js'
defineProps({
  items: { type: Array, required: true },
  title: { type: String, default: '常见问题' },
  columns: { type: Number, default: 2 },
})
</script>

<template>
  <section v-if="items.length" id="faq" class="sec sec-alt">
    <div class="wrap">
      <div class="sec-head"><h2>{{ $t(title) }}</h2></div>
      <div class="faq-grid" :style="{ '--faq-cols': columns }">
        <el-collapse>
          <el-collapse-item v-for="(item, i) in items" :key="item.q" :title="$t(item.q)" :name="i">
            <div class="faq-a">{{ $t(item.a) }}</div>
            <a v-if="item.linkUrl" class="faq-link" :href="$localePath(item.linkUrl)" target="_blank" rel="noopener">{{ $t(item.linkText) }} <ArrowRight :size="14" /></a>
          </el-collapse-item>
        </el-collapse>
      </div>
    </div>
  </section>
</template>

<style scoped>
.faq-grid :deep(.el-collapse) { display: grid; grid-template-columns: repeat(var(--faq-cols, 2), minmax(0, 1fr)); gap: 12px; align-items: start; border: none; }
.faq-grid :deep(.el-collapse-item) { border: 1px solid var(--dark-border); border-radius: var(--radius-m); background: var(--color-fill-white); overflow: hidden; }
.faq-grid :deep(.el-collapse-item__header) { height: auto; min-height: 56px; line-height: 1.55; padding: 14px 16px; border-bottom: none; background: transparent;
  font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); align-items: flex-start; }
.faq-grid :deep(.el-collapse-item__arrow) { margin-top: 2px; flex-shrink: 0; }
.faq-grid :deep(.el-collapse-item__wrap) { border-bottom: none; background: transparent; }
.faq-grid :deep(.el-collapse-item__content) { padding: 0 16px 16px; }
.faq-a { font-size: var(--font-size-body); line-height: 1.7; color: var(--color-text-secondary); }
.faq-link { display: inline-flex; align-items: center; gap: 4px; margin-top: 10px; font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-brand); }
.faq-link:hover { text-decoration: underline; }
@media (max-width: 760px) { .faq-grid :deep(.el-collapse) { grid-template-columns: 1fr; } }
</style>
