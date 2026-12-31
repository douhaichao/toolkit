<script setup>
// 产品页：素材采集与视频理解（原首页 #collect 与「文案提取支持的平台」）。
import { ref, onMounted } from 'vue'
import { ArrowRight, Database, Download } from '../../icons/index.js'
import api from '../../api'
import SiteNav from '../../components/site/SiteNav.vue'
import SiteFooter from '../../components/site/SiteFooter.vue'
import SiteFaq from '../../components/site/SiteFaq.vue'
import SiteCta from '../../components/site/SiteCta.vue'
import { consoleTarget } from '../../site/sitePages.js'
import { PLATFORM_LOGO, COLLECT_PLATFORMS, FALLBACK_TOOLS, cardName, faqFor } from '../../site/siteContent.js'

const loggedIn = typeof localStorage !== 'undefined' && !!localStorage.getItem('tk')
const startTarget = consoleTarget('/console/ai/video-insights', loggedIn)
const tools = ref(FALLBACK_TOOLS)

onMounted(async () => {
  try {
    const t = (await api.get('/api/tools')).data.tools
    // 官网始终是公开宣传页；SVIP 登录后返回的私有工具也不得出现在这里。
    const pub = (t || []).filter((tool) => tool.id !== 'video-download')
    if (pub.length) tools.value = pub
  } catch (e) {}
})
</script>

<template>
  <div class="site">
    <SiteNav />

    <section class="page-hero">
      <div class="wrap page-hero-in">
        <div>
          <span class="kicker"><Database :size="14" />{{ $t("素材采集 · 视频理解") }}</span>
          <h1>{{ $t("把素材和") }}<span class="nobr">{{ $t("创作参考") }}</span><span class="nobr">{{ $t("整理在一起") }}</span></h1>
          <p class="lead">{{ $t("在桌面端集中采集素材，按作者整理和批量处理；通过视频理解按需提取对白、生成提示词与镜头参考，再进入创作。") }}</p>
          <div class="hero-btns">
            <router-link :to="$localePath(startTarget)" class="btn btn-primary btn-lg">{{ $t("开始视频理解") }}<ArrowRight :size="16" /></router-link>
            <router-link :to="$localePath('/client')" class="btn btn-glass btn-lg"><Download :size="16" />{{ $t("获取桌面客户端") }}</router-link>
          </div>
        </div>
        <div class="hero-visual" aria-hidden="true">
          <div class="logo-wall">
            <img v-for="id in ['douyin', 'xhs', 'bilibili', 'kuaishou'].filter(id => PLATFORM_LOGO[id])" :key="id" class="platform-logo" :src="PLATFORM_LOGO[id]" alt="" width="72" height="72" />
          </div>
          <div class="flow-chips"><em>{{ $t("链接") }}</em><ArrowRight :size="14" /><em>{{ $t("对白") }}</em><ArrowRight :size="14" /><em>{{ $t("提示词") }}</em><ArrowRight :size="14" /><em>{{ $t("镜头参考") }}</em></div>
        </div>
      </div>
    </section>

    <section class="sec">
      <div class="wrap">
        <div class="sec-head"><h2>{{ $t("覆盖主流内容平台") }}</h2><p>{{ $t("一套工作台集中处理多个平台的素材，按作者整理，批量处理。") }}</p></div>
        <div class="collect-grid">
          <article v-for="p in COLLECT_PLATFORMS" :key="p.name" class="card collect-card">
            <span class="platform-logos" aria-hidden="true">
              <img v-for="id in p.logos.filter(id => PLATFORM_LOGO[id])" :key="id" class="platform-logo" :src="PLATFORM_LOGO[id]" alt="" width="56" height="56" />
            </span>
            <div><h3>{{ $t(p.name) }}</h3><p>{{ $t(p.desc) }}</p></div>
          </article>
        </div>
        <p class="hint credit">{{ $t("快手标志图片来源：快手网站（kuaishou.com）") }}</p>
        <div class="flow-line" :aria-label="$t(&quot;素材与理解能力&quot;)">
          <span>{{ $t("平台素材与本地视频") }}</span><ArrowRight :size="16" />
          <span>{{ $t("对白与内容梳理") }}</span><ArrowRight :size="16" />
          <span>{{ $t("提示词与镜头参考") }}</span><ArrowRight :size="16" />
          <span>{{ $t("进入 AI / 数字人口播创作") }}</span>
        </div>
      </div>
    </section>

    <section class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head"><h2>{{ $t("三端视频理解，各有侧重") }}</h2><p>{{ $t("功能按需选择，只运行对应阶段；报价在开始前展示。") }}</p></div>
        <div class="grid grid-3">
          <article class="card feat"><h3>{{ $t("Web：轻量视频理解") }}</h3><p>{{ $t("按需选择原文对白、整体视频提示词、主要镜头参考。云端模型直接理解视频，无需安装本地处理工具。") }}</p></article>
          <article class="card feat"><h3>{{ $t("APP：随时提取灵感") }}</h3><p>{{ $t("与 Web 使用相同的云端理解方式，自由选择所需结果；需要更完整的分镜与动作分析，可转到 Desktop。") }}</p></article>
          <article class="card feat"><h3>{{ $t("Desktop：完整分析") }}</h3><p>{{ $t("本地处理视频，提取对白、分镜、表情动作和可编辑的生成提示词。官方模式无需自带 Key，也可选择 CYOK。") }}</p></article>
        </div>
        <p class="hint center">{{ $t("Web / APP 的主要镜头参考不提供精确切镜时间。") }}</p>

        <div class="sub-head">
          <h3>{{ $t("文案提取支持的平台") }}</h3>
          <p>{{ $t("粘贴分享链接即可把视频口播提取成文字，持续扩展更多平台。") }}</p>
        </div>
        <div class="plat-row">
          <span v-for="t in tools" :key="t.id" class="plat">
            <img v-if="PLATFORM_LOGO[t.id]" class="plat-logo" :src="PLATFORM_LOGO[t.id]" alt="" width="24" height="24" />
            {{ $t(cardName(t)) }}
          </span>
        </div>
      </div>
    </section>

    <SiteFaq :items="faqFor('collect')" />
    <SiteCta :title="$t(&quot;从一条素材开始&quot;)" :sub="$t(&quot;提取对白、生成提示词与镜头参考，再进入 AI / 数字人口播创作。&quot;)" :action="$t(&quot;开始视频理解&quot;)" :to="startTarget" />
    <SiteFooter />
  </div>
</template>

<style scoped>
.hero-visual { display: flex; flex-direction: column; align-items: center; gap: 24px; padding: 40px 24px; border-radius: var(--radius-media);
  border: 1px solid var(--dark-border); background: radial-gradient(80% 80% at 50% 0%, rgba(37, 99, 235, .3), transparent 70%), var(--dark-surface); }
.logo-wall { display: grid; grid-template-columns: repeat(4, 72px); gap: 16px; }
.logo-wall .platform-logo { width: 72px; height: 72px; border-radius: 18px; padding: 8px; }
.flow-chips { display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 8px; color: var(--color-text-tertiary); }
.flow-chips em { font-style: normal; font-size: var(--font-size-meta); color: var(--color-text-secondary); padding: 4px 12px;
  border-radius: var(--radius-pill); background: rgba(255, 255, 255, .06); border: 1px solid var(--dark-border); }
.collect-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.collect-card { display: flex; align-items: flex-start; gap: 14px; padding: 20px; }
.platform-logos { display: inline-flex; gap: 8px; flex: none; }
.collect-card h3 { margin: 1px 0 6px; color: var(--color-text-primary); font-size: var(--font-size-card-title); }
.collect-card p { margin: 0; color: var(--color-text-secondary); font-size: var(--font-size-meta); line-height: 1.65; }
.credit { margin: 12px 0 0; }
.center { margin: 16px 0 0; text-align: center; }
.flow-line { display: flex; align-items: center; justify-content: center; flex-wrap: wrap; gap: 14px; margin-top: 24px; padding: 16px 20px;
  border-radius: var(--radius-lg); border: 1px solid var(--dark-border); background: var(--grad-page); color: var(--color-text-secondary); font-size: var(--font-size-meta); }
.flow-line span { display: inline-flex; align-items: center; gap: 7px; }
.plat-row { display: flex; flex-wrap: wrap; gap: 10px; }
.plat { display: inline-flex; align-items: center; gap: 8px; padding: 8px 14px; border: 1px solid var(--dark-border); border-radius: var(--radius-pill);
  background: var(--color-fill-white); font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.plat-logo { width: 24px; height: 24px; object-fit: contain; border-radius: 6px; flex: none; background: #fff; padding: 2px; }
@media (max-width: 900px) { .collect-grid { grid-template-columns: 1fr 1fr; } }
@media (max-width: 640px) {
  .collect-grid { grid-template-columns: 1fr; }
  .logo-wall { grid-template-columns: repeat(4, 56px); gap: 10px; }
  .logo-wall .platform-logo { width: 56px; height: 56px; }
  .flow-line { align-items: flex-start; flex-direction: column; }
  .flow-line > :deep(svg) { transform: rotate(90deg); margin-left: 20px; }
}
</style>
