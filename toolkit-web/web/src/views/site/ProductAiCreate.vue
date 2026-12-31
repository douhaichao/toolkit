<script setup>
// 产品页：AI 创作（原首页 #more 的能力清单与宣传片）。
import { ArrowRight, Check, Film, Sparkles } from '../../icons/index.js'
import SiteNav from '../../components/site/SiteNav.vue'
import SiteFooter from '../../components/site/SiteFooter.vue'
import SiteFaq from '../../components/site/SiteFaq.vue'
import SiteCta from '../../components/site/SiteCta.vue'
import { consoleTarget } from '../../site/sitePages.js'
import {
  AI_TOOLS, PROMO_VIDEO, PROMO_POSTER, PROMO_CAPTIONS_ZH, PROMO_CAPTIONS_EN,
  PROMO_DESCRIPTION, PROMO_ARIA_LABEL, color, faqFor,
} from '../../site/siteContent.js'
import { locale } from '../../i18n/index.js'

const loggedIn = typeof localStorage !== 'undefined' && !!localStorage.getItem('tk')
const startTarget = consoleTarget('/console/ai', loggedIn)
const reduceMotion = typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
function toDemo() {
  document.getElementById('demo')?.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth' })
}
</script>

<template>
  <div class="site">
    <SiteNav />

    <section class="page-hero">
      <div class="wrap page-hero-in">
        <div>
          <span class="kicker"><Sparkles :size="14" />{{ $t("AI 创作") }}</span>
          <h1>{{ $t("AI 创作，让内容有更多表达") }}</h1>
          <p class="lead">{{ $t("生成视频与配图、处理产品图、打磨选题与口播稿；视频理解从独立入口使用。网页端按量计费，费用在任务开始前说明。") }}</p>
          <div class="hero-btns">
            <router-link :to="$localePath(startTarget)" class="btn btn-primary btn-lg">{{ $t("开始创作") }}<ArrowRight :size="16" /></router-link>
            <a v-if="PROMO_VIDEO" href="#demo" class="btn btn-glass btn-lg" @click.prevent="toDemo"><Film :size="16" />{{ $t("看演示") }}</a>
          </div>
        </div>
        <div class="hero-visual" aria-hidden="true">
          <span v-for="(t, i) in AI_TOOLS" :key="t.name" class="tool-tag" :class="'tt-' + color(i)"><component :is="t.icon" :size="16" /> {{ $t(t.name) }}</span>
        </div>
      </div>
    </section>

    <section class="sec">
      <div class="wrap">
        <div class="sec-head"><h2>{{ $t("一套工具覆盖常用创作") }}</h2><p>{{ $t("从一句描述到成片、配图与产品图，按需选用，每次生成前明示金额。") }}</p></div>
        <div class="tool-grid">
          <article v-for="(t, i) in AI_TOOLS" :key="t.name" class="card tool">
            <span class="vtile" :class="'vt-' + color(i)"><component :is="t.icon" :size="28" weight="fill" /></span>
            <h3>{{ $t(t.name) }}</h3>
            <p>{{ $t(t.desc) }}</p>
          </article>
        </div>
      </div>
    </section>

    <section v-if="PROMO_VIDEO" id="demo" class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head"><h2>{{ $t("看看从文案到成片的演示") }}</h2><p>{{ $t(PROMO_DESCRIPTION) }}</p></div>
        <div class="promo">
          <video class="promo-video" :src="PROMO_VIDEO" :poster="PROMO_POSTER" controls preload="none" playsinline
                 :aria-label="$t(PROMO_ARIA_LABEL)">
            <track kind="subtitles" :src="PROMO_CAPTIONS_ZH" srclang="zh-CN" :label="$t('中文字幕')" :default="locale === 'zh-CN'" />
            <track kind="subtitles" :src="PROMO_CAPTIONS_EN" srclang="en" :label="$t('英文字幕')" :default="locale === 'en'" />
            {{ $t("当前浏览器不支持内嵌播放，请更新浏览器后重试。") }}
          </video>
        </div>
      </div>
    </section>

    <section class="sec">
      <div class="wrap">
        <div class="bill-card">
          <h2>{{ $t("按量计费，用多少扣多少") }}</h2>
          <ul class="check-list">
            <li><Check :size="15" /> <span><b>{{ $t("生成前明示金额") }}</b>{{ $t("：每次任务开始前说明本次费用，确认后才扣。") }}</span></li>
            <li><Check :size="15" /> <span><b>{{ $t("从钱包余额实时扣") }}</b>{{ $t("：失败自动退回，不重复计费。") }}</span></li>
            <li><Check :size="15" /> <span><b>{{ $t("与会员订阅相互独立") }}</b>{{ $t("：开通会员不等于赠送创作余额，AI 创作需单独充值钱包。") }}</span></li>
          </ul>
          <router-link :to="$localePath('/pricing')" class="btn btn-outline">{{ $t("查看订阅套餐与计费说明") }}<ArrowRight :size="16" /></router-link>
        </div>
      </div>
    </section>

    <SiteFaq :items="faqFor('ai-create')" :columns="1" />
    <SiteCta :title="$t(&quot;从一句描述开始创作&quot;)" :sub="$t(&quot;文生视频、图生视频、文生图与更多 AI 工具，网页端登录即可使用。&quot;)" :action="$t(&quot;开始创作&quot;)" :to="startTarget" />
    <SiteFooter />
  </div>
</template>

<style scoped>
.hero-visual { display: flex; flex-wrap: wrap; justify-content: center; align-content: center; gap: 12px; min-height: 320px; padding: 32px;
  border-radius: var(--radius-media); border: 1px solid var(--dark-border);
  background: radial-gradient(80% 80% at 80% 0%, rgba(238, 55, 162, .22), transparent 70%), radial-gradient(70% 70% at 10% 100%, rgba(37, 99, 235, .24), transparent 70%), var(--dark-surface); }
.tool-tag { display: inline-flex; align-items: center; gap: 8px; padding: 10px 16px; border-radius: var(--radius-pill); border: 1px solid var(--dark-border-strong);
  background: rgba(255, 255, 255, .05); font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-primary); }
.tt-blue, .tt-indigo { color: var(--color-category-insights); }
.tt-green { color: var(--color-category-download); }
.tt-purple { color: var(--color-category-human); }
.tt-amber { color: var(--color-category-video); }
.tt-rose { color: var(--color-category-image); }
.tool-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 16px; }
.tool h3 { margin: 16px 0 6px; font-size: var(--font-size-card-title); color: var(--color-text-primary); }
.tool p { margin: 0; font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-secondary); }
.promo { max-width: 900px; margin: 0 auto; border-radius: var(--radius-media); overflow: hidden; border: 1px solid var(--dark-border); background: #000; }
.promo-video { display: block; width: 100%; aspect-ratio: 16 / 9; height: auto; background: #000; }
.bill-card { max-width: 820px; margin: 0 auto; padding: 32px; border-radius: var(--radius-media); border: 1px solid var(--dark-border);
  background: radial-gradient(80% 90% at 0% 0%, rgba(37, 99, 235, .2), transparent 70%), var(--dark-surface); }
.bill-card h2 { margin: 0 0 20px; font-size: var(--font-size-section-title); font-weight: 700; color: var(--color-text-primary); }
.bill-card .check-list { margin-bottom: 24px; }
@media (max-width: 1040px) { .tool-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 640px) {
  .tool-grid { grid-template-columns: 1fr 1fr; }
  .hero-visual { min-height: 0; padding: 24px; }
  .bill-card { padding: 24px; }
}
</style>
