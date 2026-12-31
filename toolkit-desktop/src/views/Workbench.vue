<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("爆款工作台") }}</h2>
        <p class="subtitle">{{ $t("导入自己的素材，用 AI 改写 / 仿写成多平台文案。写作模板在平台服务端，本功能统一走平台代理计费（不使用你自己的 Key）。") }}</p>
      </div>
    </header>

    <div class="cols">
      <!-- 左：素材 -->
      <el-card class="col" shadow="never">
        <el-tabs v-model="tab">
          <el-tab-pane name="mine">
            <template #label><span class="tl"><FolderOpen :size="20" />{{ $t("我的素材") }}</span></template>
            <div class="mine-bar">
              <el-input v-model="keyword" size="small" :placeholder="$t(&quot;搜索标题…&quot;)" clearable
                        style="flex:1" @keyup.enter="loadItems(1)" />
              <el-button size="small" @click="loadItems(1)">{{ $t("搜索") }}</el-button>
              <el-button size="small" type="primary" plain @click="importVisible = true">
                <template #icon><Plus :size="13" /></template>{{ $t("导入") }}
              </el-button>
            </div>
            <div v-if="itemsLoading" class="tip"><Loader :size="20" class="spin" /> {{ $t("加载中…") }}</div>
            <div v-else-if="!items.length" class="tip muted">{{ $t("还没有素材。点「导入」粘贴自己的素材链接或文案。") }}</div>
            <div v-for="it in items" :key="it.id" class="mat" :class="{ on: selected.has(it.id) }"
                 @click="toggleSel(it)">
              <div class="mat-h">
                <el-checkbox :model-value="selected.has(it.id)" @click.stop @change="toggleSel(it)" />
                <span class="plat">{{ $t(platName(it.platform)) }}</span>
                <el-tag v-if="it.text_status === 'done'" size="small" type="success" effect="light">{{ $t("有文案") }}</el-tag>
                <el-tag v-else-if="it.text_status === 'extracting'" size="small" type="info" effect="light">{{ $t("提取中") }}</el-tag>
                <el-tag v-else size="small" type="warning" effect="light">{{ $t("无正文") }}</el-tag>
                <el-button class="del" text size="small" @click.stop="removeItem(it)">
                  <Trash2 :size="13" />
                </el-button>
              </div>
              <div class="mat-t">{{ it.title }}</div>
              <div class="mat-x">{{ (it.content_text || '').slice(0, 60) }}</div>
            </div>
            <div v-if="total > pageSize" class="pager">
              <el-pagination small layout="prev, pager, next" :total="total" :page-size="pageSize"
                             :current-page="page" @current-change="loadItems" />
            </div>
          </el-tab-pane>
        </el-tabs>
      </el-card>

      <!-- 右：创作 -->
      <el-card class="col" shadow="never">
        <div class="sec">{{ $t("已选素材（") }}{{ picked.length }}/10）</div>
        <div v-if="!picked.length" class="tip muted">{{ $t("从左侧勾选素材（最多 10 条）。") }}</div>
        <div v-else class="picked">
          <el-tag v-for="(it, i) in picked" :key="it.id" closable size="small" effect="plain"
                  @close="unpick(it)">
            <b v-if="mode === 'imitate'">{{ i === 0 ? $t("骨架·") : $t("信息·") }}</b>{{ (it.title || '').slice(0, 14) }}
          </el-tag>
        </div>

        <div class="sec mt">{{ $t("体裁") }}</div>
        <el-select v-model="templateKey" class="wide" :placeholder="$t(&quot;选择体裁&quot;)">
          <el-option v-for="t in templates" :key="t.key" :label="$t(t.name)" :value="t.key" />
        </el-select>

        <div class="sec mt">{{ $t("创作模式") }}</div>
        <el-radio-group v-model="mode" class="modes">
          <el-radio-button v-for="m in WB_MODES" :key="m.key" :value="m.key"
                           :disabled="!m.need(picked.length)">{{ $t(m.label) }}</el-radio-button>
        </el-radio-group>
        <div class="hint">{{ $t(activeMode.hint) }}</div>

        <template v-if="mode === 'imitate'">
          <div class="sec mt">{{ $t("我的新主题") }}</div>
          <el-input v-model="topic" :placeholder="$t(&quot;例：我的手冲咖啡器具测评&quot;)" maxlength="200" />
          <div class="hint">{{ $t("只选 1 条素材时必填；选 2 条时第 1 条当风格骨架、第 2 条当信息源。") }}</div>
        </template>

        <div class="sec mt">{{ $t("附加要求（可选）") }}</div>
        <el-input v-model="extra" type="textarea" :rows="2" resize="none" maxlength="1000"
                  :placeholder="$t(&quot;例：口语一点，结尾加一句行动号召&quot;)" />

        <div class="sec mt">{{ $t("模型") }}</div>
        <el-select v-model="model" class="wide">
          <el-option v-for="m in models" :key="m.id || m" :label="$t(m.name || m.id || m)" :value="m.id || m" />
        </el-select>

        <el-button type="primary" class="run" size="large" :loading="busy" :disabled="!canRun" @click="run">
          <template #icon><Sparkles :size="20" /></template>
          {{ busy ? $t("生成中…") : $t("生成文案") }}
        </el-button>
        <div v-if="!canRun && picked.length" class="hint warn">{{ $t(blockReason) }}</div>
      </el-card>
    </div>

    <!-- 结果 -->
    <el-card v-if="result" class="res" shadow="never">
      <div class="res-h">
        <span class="sec">{{ $t("生成结果") }}</span>
        <span class="cost">{{ $t("本次 ¥") }}{{ Number(result.cost || 0).toFixed(2) }} · {{ result.model }}</span>
        <el-button size="small" @click="copyAll"><template #icon><Copy :size="13" /></template>{{ $t("复制全文") }}</el-button>
      </div>
      <div v-if="result.content && result.content.title" class="r-title selectable">{{ result.content.title }}</div>
      <div class="r-body selectable">{{ resultBody }}</div>
      <div v-if="resultTags.length" class="r-tags">
        <el-tag v-for="(t, i) in resultTags" :key="i" size="small" effect="plain">#{{ t }}</el-tag>
      </div>

      <div class="refine">
        <el-input v-model="refineText" size="small" :placeholder="$t(&quot;不满意？说一句怎么改，例：开头再抓人一点&quot;)"
                  @keyup.enter="doRefine" />
        <el-button size="small" :loading="refining" :disabled="!refineText.trim()" @click="doRefine">
          <template #icon><PenLine :size="13" /></template>{{ $t("微调") }}
        </el-button>
      </div>
    </el-card>

    <!-- 导入弹窗 -->
    <el-dialog v-model="importVisible" :title="$t(&quot;导入素材&quot;)" width="520px">
      <el-tabs v-model="importTab">
        <el-tab-pane :label="$t(&quot;粘贴链接&quot;)" name="url">
          <el-input v-model="importUrl" type="textarea" :rows="3" resize="none"
                    :placeholder="$t(&quot;粘贴小红书 / 抖音 / B站 / 快手的分享文案或链接&quot;)" />
          <el-checkbox v-model="importExtract" style="margin-top:10px">{{ $t("同时提取文案正文（会按语音识别计费）") }}</el-checkbox>
        </el-tab-pane>
        <el-tab-pane :label="$t(&quot;手动粘贴&quot;)" name="text">
          <el-input v-model="importTitle" :placeholder="$t(&quot;标题&quot;)" style="margin-bottom:8px" />
          <el-input v-model="importBody" type="textarea" :rows="6" resize="none" :placeholder="$t(&quot;文案正文&quot;)" />
          <div class="hint">{{ $t("手动粘贴不调用任何外部接口，不计费。") }}</div>
        </el-tab-pane>
      </el-tabs>
      <template #footer>
        <el-button @click="importVisible = false">{{ $t("取消") }}</el-button>
        <el-button type="primary" :loading="importing" @click="doImport">{{ $t("导入") }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { locale as displayLocale } from '../i18n/index.js'
import { createLocaleRequestGuard } from '../i18n/metadata-request.mjs'
import { watch as watchDisplayLocale, onBeforeUnmount as disposeDisplayMetadata } from 'vue'
const displayMetadata = createLocaleRequestGuard(() => displayLocale.value)
disposeDisplayMetadata(() => displayMetadata.dispose())

import { t as uiText } from '../i18n/index.js'

// 爆款工作台（桌面端）：左素材（我的素材）→ 右创作（体裁 × 模式）→ 结果 + 微调。
// 后端与网页端共用 /api/wb/*；本功能无 CYOK 通道，一律平台代理计费（详见 wbApi.js 顶部说明）。
// 「今日热点」Tab 已移除：其数据源是付费聚合数据商通道，早已停用且后台不再可配，
// 服务端 /api/wb/hot 恒返回 enabled:false，素材由用户自行导入。
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import {
  FolderOpen, Plus, Trash2, Sparkles, Loader, Copy, PenLine,
} from '../icons/index.js'
import {
  wbItems, wbItem, wbDeleteItem, wbImportUrl, wbImportText,
  wbTemplates, wbConfig, wbCreate, wbRefine, confirmWbCost, WB_MODES, PLATFORM_NAME,
} from '../wbApi'

const tab = ref('mine')
const pageSize = 12

// 素材
const items = ref([])
const total = ref(0)
const page = ref(1)
const keyword = ref('')
const itemsLoading = ref(false)
const selected = ref(new Set())
const pickedMap = ref(new Map())      // id -> item（跨分页保住已选）

// 创作
const templates = ref([])
const templateKey = ref('')
const models = ref([])
const model = ref('')
const mode = ref('single')
const topic = ref('')
const extra = ref('')
const busy = ref(false)
const result = ref(null)
const creationId = ref(0)
const refineText = ref('')
const refining = ref(false)

// 导入
const importVisible = ref(false)
const importTab = ref('url')
const importUrl = ref('')
const importExtract = ref(false)
const importTitle = ref('')
const importBody = ref('')
const importing = ref(false)

const platName = (p) => PLATFORM_NAME[p] || p || uiText("其它")
const picked = computed(() => [...pickedMap.value.values()])
const activeMode = computed(() => WB_MODES.find((m) => m.key === mode.value) || WB_MODES[0])

const resultBody = computed(() => {
  const c = (result.value && result.value.content) || {}
  return c.body || c.content || (typeof c === 'string' ? c : JSON.stringify(c, null, 2))
})
const resultTags = computed(() => {
  const t = (result.value && result.value.content && result.value.content.tags) || []
  return Array.isArray(t) ? t : []
})

const blockReason = computed(() => {
  const n = picked.value.length
  if (!templateKey.value) return uiText("请选择体裁")
  if (!activeMode.value.need(n)) return uiText("「{p0}」不适用于当前 {p1} 条素材", { p0: uiText(activeMode.value.label), p1: n })
  if (mode.value === 'imitate' && n === 1 && !topic.value.trim()) return uiText("仿写模式请填写「我的新主题」，或再选 1 条素材作为信息源")
  const bad = picked.value.find((i) => !(i.content_text || '').trim())
  if (bad) return uiText("素材「{p0}」还没有正文，请先提取或改用手动粘贴", { p0: (bad.title || '').slice(0, 14) })
  return ''
})
const canRun = computed(() => !busy.value && picked.value.length > 0 && !blockReason.value)

async function loadItems(p = 1) {
  page.value = p
  itemsLoading.value = true
  try {
    const r = await wbItems({ keyword: keyword.value, page: p, pageSize })
    items.value = r.items || []
    total.value = r.total || 0
  } catch (e) { ElMessage.error(e.message || uiText("加载素材失败")) } finally { itemsLoading.value = false }
}

function toggleSel(it) {
  const s = new Set(selected.value)
  const m = new Map(pickedMap.value)
  if (s.has(it.id)) { s.delete(it.id); m.delete(it.id) } else {
    if (s.size >= 10) { ElMessage.warning(uiText("一次最多选 10 条素材")); return }
    s.add(it.id); m.set(it.id, it)
  }
  selected.value = s
  pickedMap.value = m
  mode.value = m.size >= 2 ? (mode.value === 'single' ? 'fusion' : mode.value) : 'single'
}
function unpick(it) { toggleSel(it) }

async function removeItem(it) {
  try {
    await ElMessageBox.confirm(uiText("删除素材「{p0}」？已生成的创作不受影响。", { p0: (it.title || '').slice(0, 20) }),
      uiText("删除素材"), { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch (_) { return }
  try {
    await wbDeleteItem(it.id)
    if (selected.value.has(it.id)) toggleSel(it)
    ElMessage.success(uiText("已删除"))
    loadItems(page.value)
  } catch (e) { ElMessage.error(e.message || uiText("删除失败")) }
}

async function doImport() {
  importing.value = true
  try {
    let r
    if (importTab.value === 'url') {
      if (!importUrl.value.trim()) { ElMessage.warning(uiText("请粘贴链接")); return }
      r = await wbImportUrl(importUrl.value.trim(), importExtract.value)
      if (r && r.note) ElMessage.info(r.note)
    } else {
      if (!importTitle.value.trim() || !importBody.value.trim()) { ElMessage.warning(uiText("标题与正文都要填")); return }
      r = await wbImportText(importTitle.value.trim(), importBody.value.trim())
    }
    ElMessage.success(uiText("已导入"))
    importVisible.value = false
    importUrl.value = ''; importTitle.value = ''; importBody.value = ''
    tab.value = 'mine'
    await loadItems(1)
    if (r && r.item) toggleSel(r.item)
  } catch (e) { ElMessage.error(e.message || uiText("导入失败")) } finally { importing.value = false }
}

async function run() {
  if (!canRun.value) return
  const c = await confirmWbCost(model.value)
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  busy.value = true
  result.value = null
  try {
    const r = await wbCreate({
      item_ids: picked.value.map((i) => i.id),
      template_key: templateKey.value,
      mode: mode.value,
      topic: topic.value,
      extra_instruction: extra.value,
      model: model.value,
    })
    result.value = r.version
    creationId.value = r.creation.id
    ElMessage.success(uiText("生成完成（¥{p0}）", { p0: Number(r.version.cost || 0).toFixed(2) }))
  } catch (e) {
    ElMessage.error(e.message || uiText("生成失败"))
  } finally { busy.value = false }
}

async function doRefine() {
  const ins = refineText.value.trim()
  if (!ins || !result.value) return
  const c = await confirmWbCost(model.value)
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  refining.value = true
  try {
    const r = await wbRefine(creationId.value, result.value.id, ins, model.value)
    result.value = r.version || r
    refineText.value = ''
    ElMessage.success(uiText("已按要求微调"))
  } catch (e) { ElMessage.error(e.message || uiText("微调失败")) } finally { refining.value = false }
}

async function copyAll() {
  const c = (result.value && result.value.content) || {}
  const text = [c.title, resultBody.value, resultTags.value.map((t) => '#' + t).join(' ')]
    .filter(Boolean).join('\n\n')
  try { await navigator.clipboard.writeText(text); ElMessage.success(uiText("已复制")) } catch (_) {
    ElMessage.error(uiText("复制失败，请手动选中复制"))
  }
}

async function loadDisplayConfiguration() {
  const request = displayMetadata.begin()
  try {
    const [catalog, cfg] = await Promise.all([wbTemplates(), wbConfig()])
    if (!request.isCurrent()) return
    templates.value = catalog.templates || []
    if (!templateKey.value && templates.value.length) templateKey.value = templates.value[0].key
    models.value = cfg.models || []
    if (!model.value) model.value = cfg.default_model || models.value[0]?.id || models.value[0] || 'qwen-plus'
  } catch (e) { if (request.isCurrent()) ElMessage.error(e.message || uiText('加载配置失败')) }
}
watchDisplayLocale(displayLocale, loadDisplayConfiguration)
onMounted(() => { loadItems(1); loadDisplayConfiguration() })

</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 1180px; }
.page-head { margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 720px; line-height: 1.6; }

.cols { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.05fr); gap: var(--space-lg); align-items: start; }
@media (max-width: 1080px) { .cols { grid-template-columns: 1fr; } }
.col :deep(.el-card__body) { padding: var(--space-md) var(--space-lg) var(--space-lg); }
.tl { display: inline-flex; align-items: center; gap: 5px; }

.tip { padding: var(--space-lg) 0; font-size: var(--font-meta); color: var(--color-text-secondary); display: flex; align-items: center; gap: 6px; }
.tip.muted { color: var(--color-text-tertiary); }
.spin { animation: wb-spin .9s linear infinite; }
@keyframes wb-spin { to { transform: rotate(360deg); } }


.mine-bar { display: flex; gap: 8px; margin-bottom: 10px; }
.mat { border: 1px solid var(--color-border-primary); border-radius: var(--radius-m); padding: 10px 12px;
  margin-bottom: 8px; cursor: pointer; transition: border-color .15s, background .15s; }
.mat:hover { border-color: var(--color-text-brand); }
.mat.on { border-color: var(--color-text-brand); background: var(--color-fill-primary); }
.mat-h { display: flex; align-items: center; gap: 7px; }
.plat { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.del { margin-left: auto; color: var(--color-error-normal); }
.mat-t { font-size: var(--font-meta); font-weight: 600; margin-top: 6px; color: var(--color-text-primary); }
.mat-x { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 3px; line-height: 1.6;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.pager { display: flex; justify-content: center; margin-top: 10px; }

.sec { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); margin-bottom: 8px; }
.sec.mt { margin-top: var(--space-lg); }
.wide { width: 100%; }
.modes { flex-wrap: wrap; }
.hint { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 6px; line-height: 1.6; }
.hint.warn { color: var(--color-warning-normal); }
.picked { display: flex; flex-wrap: wrap; gap: 6px; }
.run { width: 100%; margin-top: var(--space-lg); }

.res { margin-top: var(--space-lg); }
.res-h { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
.cost { margin-left: auto; font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.r-title { font-size:var(--font-card-title); font-weight: 700; margin-bottom: 8px; color: var(--color-text-primary); }
.r-body { white-space: pre-wrap; line-height: 1.85; font-size: var(--font-body); color: var(--color-text-secondary);  font-weight: 400;}
.r-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.refine { display: flex; gap: 8px; margin-top: var(--space-lg); padding-top: var(--space-md);
  border-top: 1px solid var(--color-border-primary); }
.selectable { user-select: text; }
</style>
