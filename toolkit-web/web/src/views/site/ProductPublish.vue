<script setup>
// 产品页：发布与互动（原首页 #publish / #engagement 与版本说明）。发布与评论都在桌面客户端本机执行。
import { ArrowRight, Download, ListChecks, MessageSquare, Send } from '../../icons/index.js'
import SiteNav from '../../components/site/SiteNav.vue'
import SiteFooter from '../../components/site/SiteFooter.vue'
import SiteFaq from '../../components/site/SiteFaq.vue'
import SiteCta from '../../components/site/SiteCta.vue'
import { faqFor } from '../../site/siteContent.js'

const COMMENT_PLATFORMS = ['今日头条', '小红书', '抖音', '快手', '哔哩哔哩']
</script>

<template>
  <div class="site">
    <SiteNav />

    <section class="page-hero">
      <div class="wrap page-hero-in">
        <div>
          <span class="kicker"><Send :size="14" />{{ $t("发布与互动") }}</span>
          <h1>{{ $t("内容做好后，继续发布与互动") }}</h1>
          <p class="lead">{{ $t("两个独立入口，让发布任务和账号互动各有清楚的操作位置。发布与评论都在桌面客户端本机执行，网页端提供说明与客户端指引。") }}</p>
          <div class="hero-btns">
            <router-link :to="$localePath('/client')" class="btn btn-primary btn-lg"><Download :size="16" />{{ $t("下载桌面客户端") }}</router-link>
            <a :href="$localePath('/help/desktop.html#engagement')" class="btn btn-glass btn-lg">{{ $t("评论与账号名额说明") }}<ArrowRight :size="16" /></a>
          </div>
        </div>
        <div class="hero-visual" aria-hidden="true">
          <div class="hv-row"><span class="vtile vt-amber"><Send :size="28" weight="fill" /></span><div><b>{{ $t("多平台发布") }}</b><em>{{ $t("账号管理 · 发布任务 · 结果查看") }}</em></div></div>
          <div class="hv-row"><span class="vtile vt-rose"><MessageSquare :size="28" weight="fill" /></span><div><b>{{ $t("多平台评论") }}</b><em>{{ $t("逐账号生成、编辑，一次提交执行") }}</em></div></div>
          <div class="hv-tags"><em v-for="p in COMMENT_PLATFORMS" :key="p">{{ $t(p) }}</em></div>
        </div>
      </div>
    </section>

    <section class="sec">
      <div class="wrap">
        <div class="grid grid-2">
          <article id="publish" class="card feat">
            <div class="vtile vt-amber"><Send :size="32" weight="fill" /></div>
            <h3>{{ $t("多平台发布") }}</h3>
            <p>{{ $t("在桌面客户端管理发布账号，组织待发布内容并查看任务结果。具体平台与内容类型以客户端当前版本为准。") }}</p>
            <ul class="delivery-list"><li>{{ $t("账号管理与发布任务集中查看") }}</li><li>{{ $t("本机执行，需要相应平台登录状态") }}</li><li>{{ $t("网页端提供说明与客户端指引") }}</li></ul>
          </article>
          <article id="engagement" class="card feat">
            <div class="vtile vt-rose"><MessageSquare :size="32" weight="fill" /></div>
            <h3>{{ $t("多平台评论") }}<span class="release-tag">Windows · VIP</span></h3>
            <p>{{ $t("管理账号，为每个账号生成、编辑评论，点击一次「立即执行」即可提交。任务与日志显示逐账号结果。") }}</p>
            <ul class="delivery-list"><li>{{ $t("今日头条 / 小红书 / 抖音 / 快手 / 哔哩哔哩：评论已开放") }}</li><li>{{ $t("点赞、收藏、关注按平台能力提供，具体支持情况以客户端为准") }}</li><li>{{ $t("每个平台默认 1 个账号；每 10 元为每个平台各增加 1 个永久名额，可叠加") }}</li><li>{{ $t("任务中心按新到旧显示最近 30 条，每页 10 条、最多 3 页") }}</li></ul>
          </article>
        </div>
        <div class="release-note"><ListChecks :size="18" /><p><b>{{ $t("版本与使用范围：") }}</b>{{ $t("评论需要有效 VIP 及包含评论工作台的 Windows 版本，下载版本以发布说明为准。网页端提供引导；macOS 与 Android 暂不支持评论工作台。大量账号请添加客服微信咨询。") }}<a :href="$localePath('/help/desktop.html#engagement')">{{ $t("查看评论与账号名额说明") }}<ArrowRight :size="14" /></a></p></div>
      </div>
    </section>

    <SiteFaq :items="faqFor('publish')" :columns="3" />
    <SiteCta :title="$t(&quot;在桌面客户端完成发布与互动&quot;)" :sub="$t(&quot;Windows 版含评论工作台；macOS 与 Android 暂不支持互动工作台。&quot;)" :action="$t(&quot;下载客户端&quot;)" to="/client" />
    <SiteFooter />
  </div>
</template>

<style scoped>
.hero-visual { display: grid; gap: 14px; padding: 28px; border-radius: var(--radius-media); border: 1px solid var(--dark-border);
  background: radial-gradient(80% 80% at 90% 0%, rgba(239, 123, 36, .22), transparent 70%), radial-gradient(70% 70% at 10% 100%, rgba(238, 55, 162, .2), transparent 70%), var(--dark-surface); }
.hv-row { display: flex; align-items: center; gap: 16px; padding: 16px; border-radius: var(--radius-lg); background: rgba(255, 255, 255, .04); border: 1px solid var(--dark-border); }
.hv-row div { display: flex; flex-direction: column; gap: 4px; }
.hv-row b { font-size: var(--font-size-card-title); color: var(--color-text-primary); }
.hv-row em { font-style: normal; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.hv-tags { display: flex; flex-wrap: wrap; gap: 8px; }
.hv-tags em { font-style: normal; font-size: var(--font-size-meta); color: var(--color-text-secondary); padding: 4px 12px;
  border-radius: var(--radius-pill); background: rgba(255, 255, 255, .06); border: 1px solid var(--dark-border); }
.delivery-list { margin: 16px 0 0; padding-left: 20px; color: var(--color-text-secondary); font-size: var(--font-size-body); line-height: 1.8; }
.release-tag { display: inline-block; margin-left: 4px; padding: 3px 8px; border-radius: var(--radius-pill); font-size: var(--font-size-meta); font-weight: 600;
  color: var(--color-warning-normal); background: var(--color-warning-bg); vertical-align: middle; }
.release-note { display: flex; align-items: flex-start; gap: 12px; margin-top: 24px; padding: 24px; border-radius: var(--radius-lg); background: var(--color-info-bg); color: var(--color-text-secondary); }
.release-note > svg { flex-shrink: 0; margin-top: 3px; color: var(--color-info-normal); }
.release-note p { margin: 0; font-size: var(--font-size-body); line-height: 1.8; }
.release-note b { color: var(--color-text-primary); }
.release-note a { display: inline-flex; align-items: center; gap: 4px; margin-left: 8px; color: var(--color-info-normal); }
</style>
