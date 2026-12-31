<script setup>
// 官网页脚：多列链接（产品 / 服务 / 联系我们）＋版权与协议，页面清单来自 site/sitePages.js。

import BrandLogo from '../BrandLogo.vue'
import { PRODUCT_PAGES, SERVICE_PAGES, HELP_URL } from '../../site/sitePages.js'
import { BRAND, ALIYUN_REGISTER_URL } from '../../site/siteContent.js'
</script>

<template>
  <footer class="site-foot">
    <div class="wrap foot-in">
      <div class="foot-brand">
        <BrandLogo :size="28" text />
        <div class="fb-name">{{ $t(BRAND) }}</div>
        <p>{{ $t("素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。各端与版本的可用范围见功能说明。") }}</p>
      </div>
      <nav class="foot-col" :aria-label="$t(&quot;产品功能&quot;)">
        <h4>{{ $t("产品功能") }}</h4>
        <router-link v-for="p in PRODUCT_PAGES" :key="p.path" :to="$localePath(p.path)">{{ $t(p.label) }}</router-link>
      </nav>
      <nav class="foot-col" :aria-label="$t(&quot;服务与支持&quot;)">
        <h4>{{ $t("服务与支持") }}</h4>
        <router-link v-for="p in SERVICE_PAGES" :key="p.path" :to="$localePath(p.path)">{{ $t(p.label) }}</router-link>
        <a :href="$localePath(HELP_URL)">{{ $t("帮助中心") }}</a>
        <a :href="ALIYUN_REGISTER_URL" target="_blank" rel="noopener">{{ $t("注册阿里云账号") }}</a>
      </nav>






    </div>
    <div class="wrap foot-bottom">
      <span>© 2026 {{ $t(BRAND) }}{{ $t("· 请遵守各平台内容使用规范，数字人形象须为本人或已获授权 / AI 生成") }}</span>
      <span class="foot-legal"><router-link :to="$localePath('/terms')">{{ $t("用户协议") }}</router-link><router-link :to="$localePath('/privacy')">{{ $t("隐私政策") }}</router-link></span>
    </div>
  </footer>
</template>

<style scoped>
.site-foot { border-top: 1px solid var(--dark-border); background: var(--dark-bg); padding-top: 56px; }
.foot-in { display: grid; grid-template-columns: 2fr 1fr 1fr 1.3fr; gap: 32px; padding-bottom: 40px; }
.fb-name { margin: 14px 0 10px; font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.foot-brand p { margin: 0; max-width: 340px; font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-tertiary); }
.foot-col h4 { margin: 0 0 14px; font-size: var(--font-size-label); color: var(--color-text-primary); }
.foot-col a { display: block; margin-bottom: 10px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); text-decoration: none; }
.foot-col a:hover { color: var(--color-text-primary); }
.foot-col p { margin: 0 0 8px; font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-tertiary); }
.foot-col p b { color: var(--color-text-secondary); }
.footer-contact { padding: 12px; gap: 12px; }
.footer-contact :deep(.el-image) { width: 120px; height: 120px; }
.footer-contact :deep(h3) { font-size: var(--font-size-body); }
.footer-contact :deep(p) { font-size: var(--font-size-meta); }
.foot-col .foot-mail { font-weight: 600; color: var(--color-text-brand); word-break: break-all; }
.foot-bottom { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 24px; padding-top: 20px; padding-bottom: 24px;
  border-top: 1px solid var(--dark-border); font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.foot-legal { display: inline-flex; gap: 16px; }
.foot-legal a { color: var(--color-text-tertiary); text-decoration: none; }
.foot-legal a:hover { color: var(--color-text-primary); }
@media (max-width: 900px) { .foot-in { grid-template-columns: 1fr 1fr; } }
@media (max-width: 640px) { .foot-in { grid-template-columns: 1fr; } }
</style>
