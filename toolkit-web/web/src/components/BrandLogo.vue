<script setup>
// 品牌 logo：左边 Logo 图片 + 右边 Toolkit 文字。
// variant：auto 按所在层自动切换（深色秀场层 .theme-dark 下用反白标记）；color / inverse 固定其一，
// 例如深色页里的浅色卡片上需要彩色标记时显式传 color。
defineProps({
  size: { type: [Number, String], default: 30 },
  text: { type: Boolean, default: false },
  brand: { type: String, default: 'Toolkit' },
  variant: { type: String, default: 'auto', validator: v => ['auto', 'color', 'inverse'].includes(v) },
})
</script>

<template>
  <span class="brand-logo" :class="[`is-${variant}`, { 'has-text': text }]">
    <span class="brand-name">{{ brand }}</span>
  </span>
</template>

<style scoped>
.brand-logo { display: inline-flex; align-items: center; min-width: 0; max-width: 100%; }
.brand-logo.has-text { gap: 9px; }
.brand-img { display: block; width: auto; flex: none; }
.brand-name { font-size: var(--font-size-card-title); font-weight: 600; color: var(--color-text-primary); letter-spacing: .2px; white-space: nowrap; min-width: 0; overflow: hidden; text-overflow: ellipsis; }
</style>

<style>
/* auto 同时渲染两张、按祖先的 .theme-dark 显示其一，所以写在非 scoped 块；display:none 的那张不进入无障碍树 */
.brand-logo.is-auto .brand-img--inverse { display: none; }
.theme-dark .brand-logo.is-auto .brand-img--color { display: none; }
.theme-dark .brand-logo.is-auto .brand-img--inverse { display: block; }
</style>
