<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("AI 图像与视频") }}</h2>
        <p class="subtitle">
          {{ $t("面向自媒体图片与视频创作：图生图、图生视频、视频画质增强，也可生成标题与文案。按你手上的图片、视频或想法选择工具。 全部走平台代理计费，按次从余额扣、失败自动退回。") }}
        </p>
      </div>
    </header>

    <section v-for="g in groups" :key="g.key" class="grp">
      <div class="grp-head">
        <h3 class="grp-name">{{ $t(g.name) }}</h3>
        <span class="grp-desc">{{ $t(g.desc) }}</span>
      </div>
      <div class="grid">
        <button v-for="t in g.tools" :key="t.to" type="button"
          class="tool" :class="'vc-' + toolColor(t.to)" @click="router.push(t.to)">
          <span class="vtile tile" :class="'vt-' + toolColor(t.to)">
            <component :is="t.icon" :size="32" weight="fill" />
          </span>
          <span class="t-name">{{ $t(t.name) }}</span>
          <span class="t-desc">{{ $t(t.desc) }}</span>
        </button>
      </div>
    </section>
  </div>
</template>

<script setup>
// 「AI 创作」Hub：把十几个 AI 工具按「你手上有什么素材」分组平铺成卡片。
// 侧栏只留「AI 创作」一个一级入口，具体功能到这里选 —— 与网页端 /console/ai 同一套信息架构。
// 目录数据来自 navCatalog.js（侧栏也用同一份），新增工具只改那一处。
import { useRouter } from 'vue-router'
import { AI_GROUPS as groups } from '../navCatalog'

const router = useRouter()
const toolColor = path => path.includes('image') && !path.includes('to-video') ? 'rose' : ['/digital-human', '/rewrite', '/voice-library'].includes(path) ? 'purple' : ['/title-topics', '/video-to-prompt'].includes(path) ? 'blue' : 'amber'
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 1440px; }
.page-head { margin-bottom: var(--space-xl); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 680px; line-height: 1.6; }

/* 分组标题：左侧品牌色竖线 + 一句话说明（与网页端 AiHub 同一处理） */
.grp { margin-bottom: 26px; }
.grp-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
.grp-name { font-size: var(--font-section-title); font-weight: 700; margin: 0; line-height: 1.2;
  padding-left: 10px; border-left: 3px solid #2563eb; }
.grp-desc { font-size: var(--font-meta); color: var(--color-text-tertiary); }

.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(212px, 1fr)); gap: 20px; }

.tool {
  display: flex; flex-direction: column; align-items: flex-start; gap: 0;
  padding: 24px; text-align: left; font: inherit; cursor: pointer;
  border: 1px solid #1018280f; border-radius: 16px;
  box-shadow: none;
  transition: transform .16s, box-shadow .16s;
}
.tool:hover { border-color: #d6c8f2; box-shadow: 0 4px 16px rgba(31, 45, 80, .05); }
.tile { width: 56px; height: 56px; border-radius: 50%; color: #fff; margin-bottom: 12px; }
.t-name { font-size: var(--font-card-title); font-weight: 600; color: var(--color-text-primary); }
.t-desc { font-size: var(--font-body); line-height: var(--line-body); color: var(--color-text-secondary); margin-top: 8px;  font-weight: 400;}

/* 卡底与图标块的六色轮换直接复用全局 vivid.css 的 .vc-* / .vt-*，此处只补桌面端的排版 */
</style>
