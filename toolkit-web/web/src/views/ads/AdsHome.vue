<script setup>
// 广告成片工坊 · 主页：两条创作入口 + 行业赛道样板库（点选样板带入生成器）。
// 合规：样板只展示风格参数与预览，不提供原视频；页面标注「仅风格学习」。
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from '../../i18n/messages.js'
import OssImage from '../../shared/media/OssImage.vue'
import {
  Clapperboard, Copy, FolderOpen, Loader, RefreshCw, Sparkles, Music, Palette,
  Captions, Play, Wand2,
} from '../../icons/index.js'
import { apiErr } from '../../api'
import {
  adsIndustries, adsTemplates, adsTemplateDetail, dnaLabel,
} from '../../adsApi'

const router = useRouter()
const industries = ref([])
const activeIndustry = ref(0)          // 0=全部
const templates = ref([])
const loading = ref(false)

async function loadIndustries() {
  try { industries.value = await adsIndustries() } catch (e) { /* 登录守卫兜底 */ }
}
async function loadTemplates() {
  loading.value = true
  try { templates.value = await adsTemplates(activeIndustry.value) }
  catch (e) { ElMessage.error(apiErr(e, '样板库加载失败')) }
  finally { loading.value = false }
}
function onIndustry() { loadTemplates() }

function goCreate(mode, templateId) {
  const query = { mode }
  if (templateId) query.template = String(templateId)
  router.push({ path: '/console/ads/create', query })
}

// 看片：优先播平台示例片；同时拉该样板下已公开的用户作品作为更真实的参考
const demoDlg = ref(false)
const demo = ref(null)
const examples = ref([])
async function playDemo(t) {
  demo.value = t
  examples.value = []
  demoDlg.value = true
  try {
    const d = await adsTemplateDetail(t.id)
    examples.value = d.examples || []
  } catch (e) { /* 拿不到示例不影响看主片 */ }
}
function playExample(ex) {
  demo.value = { ...demo.value, demo_video_url: ex.video_url, style_name: ex.title }
}

const industryTabs = computed(() => [{ id: 0, name: '全部行业' }, ...industries.value])

onMounted(() => { loadIndustries(); loadTemplates() })
</script>

<template>
  <div class="ads">
    <div class="head">
      <div class="h-icon"><Clapperboard :size="32" weight="fill" /></div>
      <div class="h-txt">
        <h2 class="h-title">{{ $t("广告成片工坊") }}</h2>
        <p class="h-sub">{{ $t("选一个行业爆款样板，AI 生成广告脚本与分镜，做出自己店铺/产品的宣传短视频。") }}</p>
      </div>
      <div class="head-acts">
        <el-button plain @click="router.push('/console/ads/square')">
          <Play :size="14" style="margin-right:5px" />{{ $t("作品广场 ") }}</el-button>
        <el-button plain @click="router.push('/console/ads/projects')">
          <FolderOpen :size="14" style="margin-right:5px" />{{ $t("我的工程 ") }}</el-button>
      </div>
    </div>

    <!-- 两条创作入口 -->
    <div class="entries">
      <!-- 一键成片：原来的「产品广告成片」和「爆款风格仿写」并进这里 ——
           它们在代码里本来就是同一个页面的 mode 分支，摆成两张卡只是让用户以为是两个功能。 -->
      <div class="vivid-card entry vc-blue" @click="router.push('/console/one-tap')">
        <span class="vtile vt-blue"><Wand2 :size="20" /></span>
        <div>
          <h3>{{ $t("一键成片") }}</h3>
          <p>{{ $t("说清楚要讲什么，AI 写脚本 → 拆分镜 → 生成画面 → 云端合成，直接出片") }}</p>
        </div>
      </div>
      <div class="vivid-card entry vc-purple" @click="goCreate('workshop')">
        <span class="vtile vt-purple"><Copy :size="32" weight="fill" /></span>
        <div>
          <h3>{{ $t("只要脚本与分镜") }}</h3>
          <p>{{ $t("不生成画面，只出口播脚本和逐镜头分镜，自己拿去剪") }}</p>
        </div>
      </div>
    </div>

    <!-- 行业样板库 -->
    <div class="lib-head" style="margin-top:28px">
      <h3><Sparkles :size="16" />{{ $t(" 行业赛道样板库") }}</h3>
      <el-button text @click="loadTemplates"><RefreshCw :size="14" /></el-button>
    </div>
    <el-tabs v-model="activeIndustry" @tab-change="onIndustry">
      <el-tab-pane v-for="ind in industryTabs" :key="ind.id" :label="ind.name" :name="ind.id" />
    </el-tabs>

    <div v-if="loading && !templates.length" class="empty"><Loader :size="16" class="spin" />{{ $t(" 加载中…") }}</div>
    <div v-else-if="!templates.length" class="empty">{{ $t(" 该行业暂无上架样板 —— 运营正在补充中，也可以直接用「产品广告成片」按行业通用节奏生成。 ") }}</div>
    <div v-else class="cards">
      <div v-for="t in templates" :key="t.id" class="vivid-card card vc-amber">
        <!-- 有示例片就让用户直接看：光给「风格名 + 标签」没法判断要不要模仿 -->
        <div class="cover" :class="{ playable: t.demo_video_url }"
          @click="t.demo_video_url ? playDemo(t) : null">
          <OssImage v-if="t.preview_cover" :src="t.preview_cover" class="cover-image" alt="" loading="lazy" />
          <video v-if="t.demo_video_url && !t.preview_cover" class="cover-v"
            :src="t.demo_video_url" muted preload="metadata" />
          <span v-else-if="!t.preview_cover" class="vtile vt-amber"><Palette :size="20" /></span>
          <span v-if="t.demo_video_url" class="play-badge"><Play :size="18" /></span>
          <span v-else-if="t.demo_status === 'generating'" class="gen-badge">{{ $t("示例片生成中…") }}</span>
        </div>
        <h4 class="c-title" :title="$t(t.style_name)">{{ $t(t.style_name || '未命名样板') }}</h4>
        <div class="c-tags">
          <el-tag size="small" effect="light">{{ $t(t.industry_name || '通用') }}</el-tag>
          <el-tag size="small" effect="plain"><Music :size="11" /> {{ $t(dnaLabel('bgm_emotion', t.dna_brief.bgm_emotion)) }}</el-tag>
          <el-tag size="small" effect="plain">{{ $t(dnaLabel('rhythm', t.dna_brief.rhythm)) }}</el-tag>
          <el-tag size="small" effect="plain"><Captions :size="11" /> {{ $t(dnaLabel('narrative_model', t.dna_brief.narrative_model)) }}</el-tag>
        </div>
        <div class="c-acts">
          <el-button size="small" type="primary" @click="goCreate('workshop', t.id)">{{ $t("用它做广告") }}</el-button>
          <el-button size="small" plain @click="goCreate('imitate', t.id)">{{ $t("仿写这个风格") }}</el-button>
        </div>
      </div>
    </div>

    <!-- 示例片播放 -->
    <el-dialog v-model="demoDlg" width="420px" align-center @closed="demo = null">
      <template #header><span class="dlg-t">{{ $t(demo?.style_name || '示例片') }}</span></template>
      <video v-if="demo?.demo_video_url" :src="demo.demo_video_url" controls autoplay
        playsinline class="demo-player" />
      <p class="demo-tip">{{ $t("这条是") }}<strong>{{ $t("平台用该样板风格生成的演示片") }}</strong>{{ $t("，不是原视频；用它感受节奏与叙事，再套自己的产品。") }}</p>
      <template v-if="examples.length">
        <el-divider>{{ $t("用这个样板做的真实作品") }}</el-divider>
        <div class="ex-row">
          <div v-for="ex in examples" :key="ex.id" class="ex" @click="playExample(ex)">
            <div class="ex-cover">
              <OssImage v-if="ex.cover_url" :src="ex.cover_url" class="cover-image" alt="" loading="lazy" />
              <Play :size="14" class="ex-play" />
            </div>
            <div class="ex-t">{{ ex.title }}</div>
          </div>
        </div>
      </template>
      <template #footer>
        <el-button @click="demoDlg = false">{{ $t("关闭") }}</el-button>
        <el-button type="primary" @click="demoDlg = false; goCreate('workshop', demo?.id)">
          <Wand2 :size="14" style="margin-right:4px" />{{ $t("用这个样板做广告 ") }}</el-button>
      </template>
    </el-dialog>

    <p class="legal">{{ $t("样板库仅提供风格参数学习与借鉴，不提供原视频内容；示例片为平台原创演示。请勿搬运、抄袭他人作品，生成内容请遵守广告法与平台规范。") }}</p>
  </div>
</template>

<style scoped>
.ads { max-width: 1120px; margin: 0 auto; }
.head { display: flex; align-items: center; gap: 14px; margin-bottom: 20px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  background: var(--color-category-video); color: #fff;  flex: none; }
.h-txt { flex: 1; min-width: 0; }
.h-title { margin: 0; font-size: var(--font-size-page-title); font-weight: 600; }
.h-sub { margin: 2px 0 0; color: var(--el-text-color-secondary); font-size: var(--font-size-body); }
.head-acts { display: flex; gap: 8px; }

.entries { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 28px; }
.entry { display: flex; gap: 14px; align-items: center; padding: 20px; cursor: pointer; }
.entry h3 { margin: 0 0 4px; font-size: var(--font-size-card-title); font-weight: 600; }
.entry p { margin: 0; font-size: var(--font-size-meta); color: var(--el-text-color-secondary); }

.lib-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px; }
.lib-head h3 { display: flex; align-items: center; gap: 6px; margin: 0; font-size: var(--font-size-card-title); font-weight: 600; }

.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 16px; }
.card { padding: 14px; }
.cover { position: relative; height: 120px; border-radius: 10px; overflow: hidden;
  background: var(--el-fill-color-light);
  display: flex; align-items: center; justify-content: center; margin-bottom: 10px; }
.cover-image { position: absolute; inset: 0; z-index: 0; width: 100%; height: 100%;
  object-fit: cover; pointer-events: none; }
.cover.playable { cursor: pointer; }
.cover-v { width: 100%; height: 100%; object-fit: cover; }
.play-badge { position: absolute; z-index: 1; width: 38px; height: 38px; border-radius: 50%; color: #fff;
  background: rgba(0,0,0,.5); display: flex; align-items: center; justify-content: center; }
.gen-badge { position: absolute; z-index: 1; bottom: 6px; left: 6px; font-size: var(--font-size-meta); color: #fff;
  background: rgba(0,0,0,.55); padding: 2px 7px; border-radius: 8px; }

.dlg-t { font-size: var(--font-size-body); font-weight: 600; }
.demo-player { width: 100%; max-height: 58vh; border-radius: 10px; background: #000; display: block; }
.demo-tip { margin: 10px 0 0; font-size: var(--font-size-meta); color: var(--el-text-color-secondary); line-height: 1.7; }
.ex-row { display: flex; gap: 10px; }
.ex { width: 72px; cursor: pointer; }
.ex-cover { position: relative; overflow: hidden; height: 96px; border-radius: 8px; background: #111; color: #fff;
  display: flex; align-items: center; justify-content: center; }
.ex-play { position: relative; z-index: 1; }
.ex-t { margin-top: 4px; font-size: var(--font-size-meta); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.c-title { margin: 0 0 8px; font-size: var(--font-size-body); font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.c-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
.c-tags .el-tag { display: inline-flex; align-items: center; gap: 3px; }
.c-acts { display: flex; gap: 8px; }

.empty { padding: 48px 0; text-align: center; color: var(--el-text-color-secondary); font-size: var(--font-size-meta); }
.spin { animation: spin 1s linear infinite; vertical-align: -3px; }
@keyframes spin { to { transform: rotate(360deg); } }
.legal { margin-top: 28px; font-size: var(--font-size-meta); color: var(--el-text-color-placeholder); }

@media (max-width: 768px) {
  .head { flex-wrap: wrap; }
  .h-txt { flex-basis: calc(100% - 70px); }
  .head-acts { width: 100%; flex-wrap: wrap; }
  .lib-head { flex-wrap: wrap; gap: 8px; }
  .entries { grid-template-columns: 1fr; }
  .cards { grid-template-columns: 1fr; }
}
</style>
