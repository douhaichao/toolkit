<script setup>
// 官网页尾的收尾行动区：光晕＋细网格背景，白色胶囊主按钮；未登录去登录页，已登录进工作台。
import { computed } from 'vue'
import { ArrowRight } from '../../icons/index.js'
const props = defineProps({
  title: { type: String, default: '从下一条素材，开始你的内容工作' },
  sub: { type: String, default: '在网页端开始理解与创作，按需转到桌面客户端完成发布。' },
  action: { type: String, default: '' },
  to: { type: String, default: '' },
})
const loggedIn = typeof localStorage !== 'undefined' && !!localStorage.getItem('tk')
const target = computed(() => props.to || (loggedIn ? '/console' : '/login'))
const label = computed(() => props.action || (loggedIn ? '进入工作台' : '注册并开始创作'))
</script>

<template>
  <section class="site-cta">
    <div class="wrap cta-in">
      <h2>{{ $t(title) }}</h2>
      <p>{{ $t(sub) }}</p>
      <div class="cta-btns">
        <router-link :to="$localePath(target)" class="btn-pill btn-pill-lg">{{ $t(label) }} <ArrowRight :size="18" /></router-link>
        <slot />
      </div>
    </div>
  </section>
</template>

<style scoped>
.site-cta { padding: 104px 0; border-top: 1px solid var(--dark-border); background: var(--glow-brand), var(--grid-lines), var(--dark-bg); }
.cta-in { text-align: center; }
.cta-in h2 { margin: 0 0 12px; font-size: var(--font-size-display); line-height: 1.25; font-weight: 700; color: var(--color-text-primary); }
.cta-in p { margin: 0 0 28px; font-size: var(--font-size-body); color: var(--color-text-secondary); }
.cta-btns { display: flex; justify-content: center; flex-wrap: wrap; gap: 12px; }
.btn-pill-lg { min-height: 52px; padding: 0 28px; font-size: var(--font-size-body); }
@media (max-width: 640px) { .site-cta { padding: 72px 0; } }
</style>
