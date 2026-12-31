<script setup>
import { useSiteMetadata } from '../site/useSiteMetadata.js'
useSiteMetadata()
// 法律文档通用布局（用户协议 / 隐私协议共用）：顶部品牌 + 标题 + 更新日期 + 正文插槽。
import { useRouter } from 'vue-router'
import LanguageSwitcher from './LanguageSwitcher.vue'
import BrandLogo from './BrandLogo.vue'

defineProps({ title: String })
const router = useRouter()
</script>

<template>
  <div class="legal">
    <header class="legal-top">
      <router-link :to="$localePath('/')" class="brand-link"><BrandLogo :size="34" text /></router-link>
      <LanguageSwitcher class="legal-language" />
      <el-button text @click="router.back()">{{ $t("返回") }}</el-button>
    </header>

    <main class="legal-body">
      <h1 class="doc-title">{{ $t(title) }}</h1>
      <p class="doc-updated">{{ $t("待填写，尚未生效") }}</p>
      <article class="doc"><slot /></article>
    </main>

    <footer class="legal-foot">{{ $t("部署前请由实际运营方完成审查。") }}</footer>
  </div>
</template>

<style scoped>
.legal { min-height: 100vh; background: var(--color-page-bg); color: var(--color-text-primary); }
.legal-top {
  position: sticky; top: 0; z-index: 5;
  display: flex; align-items: center; justify-content: space-between;
  padding: 14px 24px; background: var(--color-fill-white);
  border-bottom: 1px solid var(--color-border-primary);
}
.legal-language { margin-left: auto; margin-right: 12px; }
.brand-link { text-decoration: none; }
.legal-body { max-width: 820px; margin: 0 auto; padding: 40px 24px 64px; }
.doc-title { font-size: var(--font-size-page-title); font-weight: 600; margin: 0 0 8px; }
.doc-updated { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin: 0 0 28px; }

.doc { font-size: var(--font-size-reading); line-height: var(--line-height-reading); color: var(--color-text-secondary); }
.doc :deep(h3) {
  font-size: var(--font-size-card-title); font-weight: 600; color: var(--color-text-primary);
  margin: 30px 0 10px; padding-left: 12px; border-left: 3px solid var(--color-selected-text);
}
.doc :deep(p) { margin: 0 0 12px; }
.doc :deep(ul) { margin: 0 0 14px; padding-left: 22px; }
.doc :deep(li) { margin: 4px 0; }
.doc :deep(strong) { color: var(--color-text-primary); font-weight: 600; }
.doc :deep(.tip) {
  background: var(--color-info-bg); border: 1px solid var(--color-border-secondary); border-radius: 10px;
  padding: 12px 16px; margin: 14px 0; color: var(--color-text-secondary);
}
.legal-foot { text-align: center; color: var(--color-text-tertiary); font-size: var(--font-size-meta); padding: 24px 16px 40px; }

@media (max-width: 640px) {
  .legal-body { padding: 28px 18px 48px; }
  .doc-title { font-size: var(--font-size-page-title); }
}
</style>
