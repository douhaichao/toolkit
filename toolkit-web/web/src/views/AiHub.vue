<script setup>
// 「AI 创作」分区首页：按分组列出 AI 代理类工具卡片。已上线可点进功能页；未上线灰显「即将上线」。
// 分组口径 =「你手上有什么素材」（文本 / 图片 / 视频 / 音色），不是按技术分类——
// 十几张卡片平铺时用户得逐个读标题才能找到功能，按素材分组后扫一眼就知道去哪一组。
// 分组数据由后端 registry.AI_GROUPS 给出：新增工具只要在 registry 打上 group 就会自动归位，
// 忘了打 group 也不会从页面消失（后端兜底进「其它」组）。
// 纯代理模式：所有卡片指向的功能页扣费均走钱包，无 CYOK。
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import {
  Clapperboard, Film, Image as ImageIcon, Wand2, GalleryHorizontalEnd,
  FileSearch, Lightbulb, Mic, UserSquare, Sparkles, Boxes, Flame, ImagePlus, Eraser, Wrench,
} from '../icons/index.js'
import api from '../api'

const router = useRouter()
const groups = ref([])
const standalone = ref([])

// registry 图标名称通过本地 Phosphor 适配映射保持兼容。
const ICONS = {
  Clapperboard, Film, Image: ImageIcon, Wand2, GalleryHorizontalEnd,
  FileSearch, Lightbulb, Mic, UserSquare, Sparkles, Flame, ImagePlus, Eraser, Wrench,
}
const iconOf = (name) => ICONS[name] || Boxes
// Category colors follow the output, independent of catalog order.
const colorOf = (tool) => {
  const path = tool.path || ''
  if (/video-insights|video-to-prompt/.test(path)) return 'blue'
  if (/digital-human|voice/.test(path)) return 'purple'
  if (/image/.test(path) && !/image-to-video/.test(path)) return 'rose'
  if (/video/.test(path)) return 'amber'
  return 'indigo'
}

function go(t) {
  if (!t.enabled) return
  router.push(t.path)
}

onMounted(async () => {
  try {
    const { data } = await api.get('/api/ai-tools', { params: { include_disabled: true } })
    groups.value = data.groups || []
    standalone.value = data.standalone || []
  } catch (e) {}
})
</script>

<template>
  <div>
    <div class="head">
      <span class="vivid-badge">AI 创作</span>
      <h2 class="title">AI 图像与视频</h2>
      <p class="sub">面向自媒体图片与视频创作：图生图、图生视频、视频画质增强，也可生成标题与文案。按图片、视频或想法选择工具。</p>
    </div>

    <!-- 独立工作台：流程长、自成一套，单独摆最上面，不混进卡片墙 -->
    <div v-if="standalone.length" class="feature">
      <button v-for="t in standalone" :key="t.id" type="button" class="feat-card" :disabled="!t.enabled" @click="go(t)">
        <div class="feat-ic" :class="'vt-' + colorOf(t)"><component :is="iconOf(t.icon)" :size="32" weight="fill" /></div>
        <div class="feat-body">
          <div class="feat-name">{{ t.name }}<span class="feat-tag">独立工作台</span></div>
          <div class="feat-desc">{{ t.desc }}</div>
        </div>
        <span class="feat-go">进入 →</span>
      </button>
    </div>

    <section v-for="g in groups" :key="g.key" class="grp">
      <div class="grp-head">
        <h3 class="grp-name">{{ g.name }}</h3>
        <span class="grp-desc">{{ g.desc }}</span>
      </div>
      <div class="grid">
        <button type="button"
          v-for="t in g.tools" :key="t.id" :disabled="!t.enabled"
          class="tool vivid-card" :class="['vc-' + colorOf(t), { soon: !t.enabled }]"
          @click="go(t)">
          <div class="vtile" :class="t.enabled ? 'vt-' + colorOf(t) : 'soon-tile'">
            <component :is="iconOf(t.icon)" :size="32" weight="fill" />
          </div>
          <div class="name">
            {{ t.name }}
            <span v-if="!t.enabled" class="soon-tag">即将上线</span>
          </div>
          <div class="desc">{{ t.desc }}</div>
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.head { margin: 0 0 32px; max-width: 900px; }
.title { font-size: var(--font-size-page-title); font-weight: 700; margin: 14px 0 10px; }
.sub { color: var(--color-text-secondary); font-size: var(--font-size-body); line-height: 1.7; margin: 0; }
.feature { margin-bottom: 36px; display: grid; gap: 16px; grid-template-columns: repeat(auto-fit,minmax(min(100%,340px),1fr)); }
.feat-card { display: flex; align-items: center; gap: 16px; padding: 24px; cursor: pointer; text-align: left; font: inherit; min-width: 0; border: 1px solid #dce8f6; border-radius: var(--radius-lg); background: var(--color-nav-bg); color: var(--color-text-primary); }
.feat-card:hover { border-color: #b8d1f5; }
.feat-ic { flex: none; width: 56px; height: 56px; border-radius: 50%; display: grid; place-items: center; color: #fff; }
.feat-body { flex: 1; min-width: 0; }
.feat-name { font-size: var(--font-size-card-title); font-weight: 600; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.feat-tag { font-size: var(--font-size-meta); font-weight: 400; padding: 2px 8px; border-radius: var(--radius-pill); background: #fff; color: var(--color-text-brand); }
.feat-desc { font-size: var(--font-size-body); color: var(--color-text-secondary); margin-top: 8px; font-weight: 400; }
.feat-go { flex: none; font-size: var(--font-size-label); color: var(--color-text-brand); }
.grp { margin-bottom: 36px; }
.grp-head { display: flex; align-items: baseline; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; }
.grp-name { font-size: var(--font-size-section-title); font-weight: 700; margin: 0; }
.grp-desc { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.grid { display: grid; grid-template-columns: repeat(auto-fill,minmax(min(100%,260px),1fr)); gap: 20px; }
.tool { padding: 24px; text-align: left; font: inherit; cursor: pointer; }
.vtile { margin-bottom: 20px; }
.name { font-size: var(--font-size-card-title); font-weight: 600; color: var(--color-text-primary); display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.desc { color: var(--color-text-secondary); font-size: var(--font-size-body); margin-top: 10px; line-height: 1.7; }
.soon { cursor: default; background: var(--color-fill-primary); }
.soon:hover { border-color: var(--color-border-secondary); box-shadow: none; }
.soon-tile { background: #e4e7ec; color: var(--color-text-tertiary); }
.soon .name, .soon .desc { color: var(--color-text-tertiary); }
.soon-tag { font-size: var(--font-size-meta); font-weight: 400; padding: 2px 8px; border-radius: var(--radius-pill); background: #fff; }
@media(max-width:640px) { .feat-card { flex-wrap: wrap; } .feat-go { width: 100%; text-align: right; } }
</style>
