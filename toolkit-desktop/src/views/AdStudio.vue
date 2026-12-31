<script setup>
import { t as translate } from '../i18n/index.js'

// 广告成片工坊（桌面端）：选行业样板 → 输入产品（或粘贴 A 文案仿写）→ 生成风格化选题
// → 交给「一键成片」跑完整流水线（脚本/画面/配音/字幕/本地 FFmpeg，按 keyMode 分流）。
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from '../i18n/messages.js'
import OssImage from '../../../shared/media/OssImage.vue'
import {
  Clapperboard, Megaphone, Copy, RefreshCw, Loader, ArrowRight, Palette, FolderOpen,
} from '../icons/index.js'
import { getKeyMode, onKeyModeChanged, MODE_LABEL } from '../keyMode'
import {
  adsIndustries, adsTemplates, adsTemplateDetail, buildStyledBrief, sendToAutoProduce, dnaBriefTags,
  adsProjects, adsProjectDetail, sendProjectToAutoProduce,
} from '../adStudio'

const router = useRouter()
const mode = ref(getKeyMode())
let offMode = null

const industries = ref([])
const templates = ref([])
const activeIndustry = ref(0)
const loading = ref(false)
const loadError = ref('')

const createMode = ref('workshop')      // workshop 产品广告 | imitate A文案仿写
const productDesc = ref('')
const imitateText = ref('')
const durationHint = ref('15-30秒')
const selectedId = ref(null)
const selectedDna = ref(null)

const industryTabs = computed(() => [{ id: 0, name: translate("全部") }, ...industries.value])
const selectedTemplate = computed(() => templates.value.find((t) => t.id === selectedId.value) || null)

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    if (!industries.value.length) industries.value = await adsIndustries()
    templates.value = await adsTemplates(activeIndustry.value)
  } catch (e) {
    loadError.value = e.message || String(e)
  } finally { loading.value = false }
}

async function pick(t) {
  if (selectedId.value === t.id) { selectedId.value = null; selectedDna.value = null; return }
  selectedId.value = t.id
  selectedDna.value = null
  try {
    const d = await adsTemplateDetail(t.id)
    selectedDna.value = d.style_dna || null
  } catch (e) { ElMessage.warning(translate("样板详情加载失败：") + (e.message || e)) }
}

function start() {
  if (createMode.value === 'workshop' && productDesc.value.trim().length < 4) {
    ElMessage.warning(translate("请先描述你的产品 / 店铺")); return
  }
  if (createMode.value === 'imitate' && imitateText.value.trim().length < 20) {
    ElMessage.warning(translate("请先粘贴 A 视频的口播文案（可用「视频转文本」提取）")); return
  }
  const ind = selectedTemplate.value
    ? industries.value.find((i) => i.id === selectedTemplate.value.industry_id)
    : industries.value.find((i) => i.id === activeIndustry.value)
  const brief = buildStyledBrief(productDesc.value, selectedDna.value, {
    industryName: ind ? ind.name : '',
    imitateText: createMode.value === 'imitate' ? imitateText.value : '',
  })
  sendToAutoProduce({ brief, durationHint: durationHint.value })
  router.push('/auto-produce')
}

// ---- 从网页端已定稿的工程直接出片（跳过重复的脚本/分镜生成）----
const projDlg = ref(false)
const projects = ref([])
const projLoading = ref(false)

async function openProjects() {
  projDlg.value = true
  projLoading.value = true
  try { projects.value = await adsProjects() }
  catch (e) { ElMessage.warning(translate("工程列表加载失败：") + (e.message || e)) }
  finally { projLoading.value = false }
}

async function useProject(p) {
  try {
    const full = await adsProjectDetail(p.id)
    if (!Array.isArray(full.storyboard_json) || !full.storyboard_json.length) {
      ElMessage.warning(translate("该工程还没有分镜，请先在网页端生成分镜")); return
    }
    sendProjectToAutoProduce(full)
    router.push('/auto-produce')
  } catch (e) { ElMessage.error(translate("工程加载失败：") + (e.message || e)) }
}

onMounted(() => {
  offMode = onKeyModeChanged(() => { mode.value = getKeyMode() })
  load()
})
onBeforeUnmount(() => { offMode && offMode() })
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div class="head-left">
        <div class="head-ic"><Clapperboard :size="22" /></div>
        <div>
          <h1 class="title">{{ $t("广告成片工坊") }}</h1>
          <p class="subtitle">{{ $t("选一个行业爆款样板，输入你的产品，交给「一键成片」出片；仅借鉴风格参数，不搬运他人内容。") }}</p>
        </div>
      </div>
      <div class="head-right">
        <el-button plain @click="openProjects">
          <template #icon><FolderOpen :size="20" /></template>{{ $t("网页端工程") }}
        </el-button>
        <span class="mode-tag" :class="mode">{{ $t(MODE_LABEL[mode]) }}</span>
      </div>
    </div>

    <!-- 输入 -->
    <div class="card">
      <div class="card-title"><span class="idx">1</span> {{ $t("你要做什么广告") }}</div>
      <el-radio-group v-model="createMode" style="margin-bottom:12px">
        <el-radio-button value="workshop"><Megaphone :size="13" style="margin-right:4px" />{{ $t("产品广告") }}</el-radio-button>
        <el-radio-button value="imitate"><Copy :size="13" style="margin-right:4px" />{{ $t("A 文案仿写") }}</el-radio-button>
      </el-radio-group>
      <el-input v-if="createMode === 'workshop'" v-model="productDesc" type="textarea" :rows="3"
        :maxlength="600" show-word-limit
        :placeholder="$t(&quot;例：手工加厚棉被，新疆长绒棉，主打冬季保暖，工厂直发 89 元起，面向北方家庭。&quot;)" />
      <el-input v-else v-model="imitateText" type="textarea" :rows="5" :maxlength="4000" show-word-limit
        :placeholder="$t(&quot;粘贴 A 视频（想借鉴内容的那条）的口播文案；还没有文案可先用「视频转文本」提取。&quot;)" />
      <div class="row" style="margin-top:12px">
        <span class="lbl">{{ $t("目标时长") }}</span>
        <el-select v-model="durationHint" style="width:140px">
          <el-option v-for="d in ['15-30秒', '30-60秒', '60-90秒']" :key="d" :label="$t(d)" :value="d" />
        </el-select>
      </div>
    </div>

    <!-- 样板库 -->
    <div class="card">
      <div class="card-title"><span class="idx">2</span> {{ $t("选行业风格样板（可选）") }}
        <el-button text size="small" style="margin-left:auto" @click="load"><RefreshCw :size="13" /></el-button>
      </div>
      <el-alert v-if="loadError" type="warning" :closable="false" show-icon :title="$t(loadError)"
        style="margin-bottom:10px" />
      <el-tabs v-model="activeIndustry" @tab-change="load">
        <el-tab-pane v-for="i in industryTabs" :key="i.id" :label="i.name" :name="i.id" />
      </el-tabs>
      <div v-if="loading && !templates.length" class="empty"><Loader :size="20" class="spin" /> {{ $t("加载中…") }}</div>
      <div v-else-if="!templates.length" class="empty">{{ $t("该行业暂无上架样板，可不选样板直接生成（按行业通用节奏）。") }}</div>
      <div v-else class="tpl-grid">
        <div v-for="t in templates" :key="t.id" class="tpl" :class="{ sel: selectedId === t.id }" @click="pick(t)">
          <div class="tpl-cover">
            <OssImage v-if="t.preview_cover" :src="t.preview_cover" class="tpl-cover-image" alt="" loading="lazy" />
            <Palette v-if="!t.preview_cover" :size="20" />
          </div>
          <div class="tpl-name">{{ t.style_name || $t("未命名样板") }}</div>
          <div class="tpl-tags">
            <el-tag size="small" effect="plain">{{ t.industry_name || $t("通用") }}</el-tag>
            <el-tag v-for="tag in dnaBriefTags(t.dna_brief)" :key="tag" size="small" effect="light">{{ tag }}</el-tag>
          </div>
        </div>
      </div>
    </div>

    <div class="acts">
      <el-button type="primary" size="large" @click="start">
        {{ $t("生成广告成片") }}<ArrowRight :size="20" style="margin-left:5px" />
      </el-button>
      <span class="acts-hint">{{ $t("将带着风格化选题进入「一键成片」：AI 脚本 → 逐镜画面 → 配音字幕 → 本地合成") }}</span>
    </div>

    <!-- 网页端已定稿的工程：直接拿分镜出片，不重复生成脚本 -->
    <el-dialog v-model="projDlg" :title="$t(&quot;从网页端工程出片&quot;)" width="620px">
      <p class="dlg-tip">{{ $t("在网页端「广告成片工坊」里做好脚本与分镜的工程，可以直接拿到这里出片\r\n        —— 跳过 AI 写脚本那一步，不重复花钱。") }}</p>
      <div v-if="projLoading" class="empty"><Loader :size="20" class="spin" /> {{ $t("加载中…") }}</div>
      <div v-else-if="!projects.length" class="empty">
        {{ $t("还没有工程 —— 先去网页端「广告成片工坊」生成脚本与分镜并保存。") }}
      </div>
      <el-table v-else :data="projects" size="default" max-height="360">
        <el-table-column prop="project_name" :label="$t(&quot;工程名&quot;)" min-width="190" show-overflow-tooltip />
        <el-table-column :label="$t(&quot;时长&quot;)" width="76" align="right">
          <template #default="{ row }">{{ row.duration_seconds ? row.duration_seconds + 's' : '—' }}</template>
        </el-table-column>
        <el-table-column prop="updated_at" :label="$t(&quot;更新时间&quot;)" width="160" />
        <el-table-column label="" width="90" align="center">
          <template #default="{ row }">
            <el-button size="small" type="primary" text @click="useProject(row)">{{ $t("用它出片") }}</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>
  </div>
</template>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 1000px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: var(--space-lg); }
.head-left { display: flex; gap: var(--space-md); align-items: center; }
.head-ic { width: 44px; height: 44px; border-radius: var(--radius-m); flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #f59e0b, #d97706); color: #fff; box-shadow: var(--grad-shadow); }
.title { font-size:var(--font-page-title); font-weight:700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: 4px 0 0; font-size: var(--font-body);  font-weight: 400;}
.head-right { display: flex; align-items: center; gap: var(--space-sm, 10px); flex-shrink: 0; }
.dlg-tip { margin: 0 0 12px; font-size: var(--font-meta); color: var(--color-text-tertiary); line-height: 1.7; }
.mode-tag { flex-shrink: 0; padding: 3px 10px; border-radius: var(--radius-pill); font-size: var(--font-meta); font-weight: 600; }
.mode-tag.cyok { background: #ecfdf5; color: #047857; }
.mode-tag.official { background: #eff6ff; color: #1d4ed8; }

.card { background: var(--color-bg-container, #fff); border: 1px solid var(--color-border-secondary, #e5e7eb);
  border-radius: var(--radius-l, 14px); padding: var(--space-lg, 18px); margin-bottom: var(--space-lg, 18px); }
.card-title { display: flex; align-items: center; gap: 8px; font-weight: 600; margin-bottom: 12px; font-size:var(--font-card-title); line-height:var(--line-card-title); }
.idx { width: 20px; height: 20px; border-radius: 50%; background: var(--grad-primary); color: #fff;
  font-size: var(--font-meta); display: inline-flex; align-items: center; justify-content: center; }
.row { display: flex; align-items: center; gap: 10px; }
.lbl { font-size: var(--font-meta); color: var(--color-text-tertiary); }

.tpl-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 12px; }
.tpl { border: 1.5px solid var(--color-border-secondary, #e5e7eb); border-radius: 12px; padding: 10px;
  cursor: pointer; transition: border-color .15s, box-shadow .15s; }
.tpl:hover { border-color: #a5b4fc; }
.tpl.sel { border-color: #6366f1; box-shadow: 0 0 0 2px #6366f133; }
.tpl-cover { position: relative; overflow: hidden; height: 88px; border-radius: 8px; background: var(--color-bg-layout, #f3f4f6);
  display: flex; align-items: center; justify-content: center; color: #9ca3af; margin-bottom: 8px; }
.tpl-cover-image { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; pointer-events: none; }
.tpl-name { font-size: var(--font-meta); font-weight: 600; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; margin-bottom: 6px; }
.tpl-tags { display: flex; flex-wrap: wrap; gap: 4px; }

.acts { display: flex; align-items: center; gap: 12px; }
.acts-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.empty { padding: 24px 0; text-align: center; color: var(--color-text-tertiary); font-size: var(--font-meta); }
.spin { animation: spin 1s linear infinite; vertical-align: -2px; }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
