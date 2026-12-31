<script setup>
// 官网：客户端下载与版本说明（原首页 #desktop）。路由用 /client：/download 前缀是后端成品视频下载接口。安装包地址与控制台「素材采集」引导页共用 desktopDownloads.js，
// 固定下载地址的实际版本由发布流程维护，页面不推断远端包是否已更新。
import { ref } from 'vue'
import { ArrowRight, Check, MonitorSmartphone, Sparkles } from '../../icons/index.js'
import { DESKTOP_DOWNLOADS } from '../../desktopDownloads'
import SiteNav from '../../components/site/SiteNav.vue'
import SiteFooter from '../../components/site/SiteFooter.vue'
import SiteFaq from '../../components/site/SiteFaq.vue'
import SiteCta from '../../components/site/SiteCta.vue'
import { DESK_SHOTS, ALIYUN_REGISTER_URL, faqFor } from '../../site/siteContent.js'
import { consoleTarget } from '../../site/sitePages.js'

const deskActive = ref(0)

</script>

<template>
  <div class="site">
    <SiteNav />

    <section class="page-hero">
      <div class="wrap page-hero-in is-center">
        <span class="kicker"><MonitorSmartphone :size="14" />{{ $t("客户端下载") }}</span>
        <h1>{{ $t("客户端与版本说明") }}</h1>
        <p class="lead"><b>{{ $t("「全平台VIP」专享") }}</b>{{ $t("：在电脑上跑数字人合成与 AI 创作的长任务、批量任务，并可用 CYOK 绑定你自己的模型 Key，调用与费用走你的云账户。") }}</p>
        <div class="hero-btns">
          <a v-for="d in DESKTOP_DOWNLOADS" :key="d.key" :href="d.url" download :class="['btn', 'btn-lg', d.primary ? 'btn-primary' : 'btn-glass']">
            <component :is="d.icon" :size="16" /> {{ $t(d.label) }}
          </a>
        </div>
        <p class="hero-note">{{ $t("下载免费，使用需开通全平台VIP（免费版不支持客户端）· 下载版本以发布说明为准") }}</p>
        <p>本版本仅提供源码，不含安装包。 / Source code only. No installers are included.</p>
      </div>
    </section>





    <section class="sec">
      <div class="wrap">
        <div class="sec-head"><h2>{{ $t("各端能力与版本说明") }}</h2></div>
        <ul class="check-list notes">
          <li><Check :size="15" /> <span><b>{{ $t("下载版本以发布说明为准。") }}</b>{{ $t("多平台评论需要包含评论工作台的 Windows 版本及有效 VIP；点赞、收藏、关注按平台能力提供，具体支持情况以客户端为准。") }}</span></li>
          <li><Check :size="15" /> <span>{{ $t("各端功能不同：互动工作台面向 Windows，macOS 与 Android 暂不支持；Mac 安装包仅支持 Apple M 系列芯片。") }}</span></li>
          <li><Check :size="15" /> <span><b>{{ $t("桌面端") }}</b>{{ $t("的视频理解与 AI 创作可用官方代理模式，无需自带 Key；选择 CYOK 时，调用与费用走自己的阿里云百炼账号。") }}<a class="reg-link" :href="ALIYUN_REGISTER_URL" target="_blank" rel="noopener">{{ $t("需要自带 Key？注册阿里云账号") }}</a></span></li>
          <li><Check :size="15" /> <span><b>{{ $t("Android 版") }}</b>{{ $t("的 AI 生成全部在云端完成、按量扣平台余额，不需要自己准备任何 Key。") }}</span></li>
        </ul>
      </div>
    </section>

    <SiteFaq :items="faqFor('download')" />
    <SiteCta :title="$t(&quot;先在网页端试一试&quot;)" :sub="$t(&quot;网页端免安装，登录即可开始理解与创作；需要长任务与批量时再用客户端。&quot;)" />
    <SiteFooter />
  </div>
</template>

<style scoped>
.lead b { color: var(--color-text-primary); }
.hero-note { margin: 20px 0 0; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.center { margin: 16px 0 0; text-align: center; }
/* 截图为浅色应用界面，放在深色窗口框里 */
.desk-show { display: grid; grid-template-columns: minmax(0, 300px) minmax(0, 1fr); gap: 24px; max-width: 1040px; margin: 0 auto; align-items: start; }
.desk-nav { display: flex; flex-direction: column; gap: 8px; }
.desk-nav-item { display: block; width: 100%; text-align: left; cursor: pointer; padding: 14px 16px; border-radius: var(--radius-m);
  border: 1px solid transparent; background: transparent; font: inherit; transition: background .16s ease, border-color .16s ease; }
.desk-nav-item b { display: block; font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-secondary); }
.desk-nav-item span { display: block; margin-top: 4px; font-size: var(--font-size-meta); line-height: 1.55; color: var(--color-text-tertiary); }
.desk-nav-item:hover { background: var(--color-list-hover); }
.desk-nav-item.on { background: var(--color-fill-white); border-color: var(--dark-border-strong); }
.desk-nav-item.on b { color: var(--color-text-primary); }
.desk-stage { margin: 0; border: 1px solid var(--dark-border); border-radius: var(--radius-lg); overflow: hidden; background: var(--dark-surface); }
.shot-bar { height: 34px; display: flex; align-items: center; gap: 7px; padding: 0 12px; background: var(--dark-surface-raised); border-bottom: 1px solid var(--dark-border); }
.shot-bar > span { width: 9px; height: 9px; border-radius: 50%; background: rgba(255, 255, 255, .2); }
.shot-url { margin-left: 8px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); background: rgba(255, 255, 255, .05);
  border: 1px solid var(--dark-border); border-radius: 6px; padding: 2px 10px; }
.desk-stage-img { display: block; position: relative; width: 100%; aspect-ratio: 16 / 10; background: var(--dark-surface-raised); }
.desk-stage-img:focus-visible { outline: 2px solid var(--color-text-brand); outline-offset: -3px; }
.shot-caption { padding: 10px 16px; color: var(--color-text-tertiary); font-size: var(--font-size-meta); text-align: center; }
.desk-stage-img img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; object-position: center top; opacity: 0; transition: opacity .18s ease; }
.desk-stage-img img.on { opacity: 1; }
.notes { max-width: 860px; margin: 0 auto; }
.reg-link { margin-left: 4px; color: var(--color-text-brand); font-weight: 600; }
.skill-jump { display: inline-flex; align-items: center; gap: 6px; margin-top: 12px; font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-brand); }
.skill-steps { list-style: none; margin: 0; padding: 0; }
.skill-steps h3 { margin: 14px 0 6px; font-size: var(--font-size-card-title); color: var(--color-text-primary); }
.skill-steps p { margin: 0; font-size: var(--font-size-body); line-height: 1.65; color: var(--color-text-secondary); }
.step-no { display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px; border-radius: 50%;
  font-weight: 700; color: var(--color-cta-text); background: var(--color-cta-bg); font-variant-numeric: tabular-nums; }
.skill-cta { display: flex; justify-content: center; flex-wrap: wrap; gap: 12px; margin-top: 28px; }
@media (prefers-reduced-motion: reduce) { .desk-stage-img img { transition: none; } }
@media (max-width: 640px) {
  .desk-show { grid-template-columns: 1fr; gap: 16px; }
  .desk-nav { flex-direction: row; overflow-x: auto; gap: 8px; padding-bottom: 4px; }
  .desk-nav-item { flex: 0 0 200px; }
}
</style>
