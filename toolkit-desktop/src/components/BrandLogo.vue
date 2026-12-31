<script setup>
// 品牌 logo：左边 Logo 图片 + 右边 ToolKit 文字。
defineProps({
  size: { type: [Number, String], default: 30 },
  text: { type: Boolean, default: false },
  brand: { type: String, default: 'Toolkit' },
})
</script>

<template>
  <span class="brand-logo" :class="{ 'has-text': text }">
    <span class="brand-name">{{ brand }}</span>
  </span>
</template>

<style scoped>
.brand-logo { display: inline-flex; align-items: center; }
.brand-logo.has-text { gap: 9px; }
.brand-img { display: block; width: auto; }
.brand-name { font-size: 18px; font-weight: 700; color: var(--color-text-primary); letter-spacing: .2px; white-space: nowrap; }
</style>
