<script setup>
// 创作台：左 已选素材｜中 体裁六卡 + 模式(single/fusion/imitate) + 附加要求 + 模型｜右 结果预览。
// 生成前经 /api/proxy/quote 报价确认（chat 口径），成功后跳创作详情继续微调/转体裁/复制发布。
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from '../../i18n/messages.js'
import { Sparkles, X, Loader, PenLine, Layers, Copy as CopyIcon, ArrowLeft, Palette } from '../../icons/index.js'
import api, { apiErr } from '../../api'
import { isInsufficient } from '../../proxyClient'
import { confirmProxyCost } from '../../proxyCost'
import RechargeDialog from '../../components/RechargeDialog.vue'

const router = useRouter()

const items = ref([])
const templates = ref([])
const templateKey = ref('')
const mode = ref('single')
const topic = ref('')
const extra = ref('')
const models = ref([])
const model = ref('')
const busy = ref(false)
const rechargeVisible = ref(false)
const result = ref(null)   // 生成成功后的预览（随即可跳详情）
const resultCreationId = ref(0)

// M2 风格库：匿名风格卡选择（与 imitate 互斥）
const styles = ref([])
const styleId = ref(null)
const styleDialog = ref(false)
const selectedStyle = computed(() => styles.value.find(x => x.id === styleId.value) || null)
const styleGroups = computed(() => {
  const g = {}
  for (const st of styles.value) {
    const key = (st.platform === 'douyin' ? '抖音' : '小红书') + ' · ' + (st.category_name || '其它')
    ;(g[key] = g[key] || []).push(st)
  }
  return g
})

const MODES = computed(() => {
  const n = items.value.length
  return [
    { key: 'single', label: '单条改写', hint: '基于 1 条素材重新创作', ok: n === 1, icon: PenLine },
    { key: 'fusion', label: '融合创作', hint: `综合 ${Math.max(n, 2)} 条素材成 1 篇`, ok: n >= 2, icon: Layers },
    { key: 'imitate', label: '一键仿写', hint: '学它的写法，写我的主题', ok: n === 1 || n === 2, icon: CopyIcon },
  ]
})

const canRun = computed(() =>
  !busy.value && items.value.length > 0 && templateKey.value &&
  MODES.value.find(m => m.key === mode.value)?.ok &&
  (mode.value !== 'imitate' || topic.value.trim() || items.value.length === 2) &&
  items.value.every(i => (i.content_text || '').trim()))

onMounted(async () => {
  const ids = JSON.parse(sessionStorage.getItem('wb_selected') || '[]').slice(0, 10)
  if (!ids.length) { ElMessage.warning('请先在内容池选择素材'); router.replace('/console/wb'); return }
  const loaded = []
  for (const id of ids) {
    try { loaded.push((await api.get(`/api/wb/items/${id}`)).data.item) } catch (_) { /* 已删素材跳过 */ }
  }
  items.value = loaded
  if (!loaded.length) { router.replace('/console/wb'); return }
  mode.value = loaded.length === 1 ? 'single' : 'fusion'
  try {
    const [t, c] = await Promise.all([api.get('/api/wb/templates'), api.get('/api/wb/config')])
    templates.value = t.data.templates
    models.value = c.data.models
    model.value = c.data.default_model
    if (templates.value.length) templateKey.value = templates.value[0].key
  } catch (e) { ElMessage.error(apiErr(e, '加载失败')) }
  try { styles.value = (await api.get('/api/wb/styles')).data.styles || [] } catch (_) { /* 风格库为空不阻塞 */ }
})

watch(mode, (v) => { if (v === 'imitate') styleId.value = null })   // 互斥：切仿写即清风格

function pickStyle(st) {
  if (mode.value === 'imitate') { ElMessage.warning('仿写模式以所选素材为风格骨架，不可叠加风格卡'); return }
  styleId.value = st.id
  styleDialog.value = false
}

function removeItem(i) {
  items.value.splice(i, 1)
  sessionStorage.setItem('wb_selected', JSON.stringify(items.value.map(x => x.id)))
  if (!items.value.length) router.replace('/console/wb')
}

async function run() {
  if (!canRun.value) return
  try {
    await confirmProxyCost({ kind: 'chat', model: model.value },
      { onRecharge: () => { rechargeVisible.value = true } })
  } catch (e) {
    if (e === 'cancel' || e === 'recharge') return
    ElMessage.error((e && e.message) || 'AI 能力暂不可用')
    return
  }
  busy.value = true
  result.value = null
  try {
    const r = (await api.post('/api/wb/creations', {
      item_ids: items.value.map(i => i.id), template_key: templateKey.value,
      mode: mode.value, topic: topic.value, extra_instruction: extra.value, model: model.value,
      style_id: mode.value === 'imitate' ? null : styleId.value,
    }, { timeout: 120000 })).data
    result.value = r.version
    resultCreationId.value = r.creation.id
    sessionStorage.setItem('wb_selected', '[]')
    ElMessage.success(`生成完成（¥${Number(r.version.cost || 0).toFixed(2)}）`)
  } catch (e) {
    if (isInsufficient(e)) { rechargeVisible.value = true; return }
    ElMessage.error(apiErr(e, '生成失败'))
  } finally { busy.value = false }
}
</script>

<template>
  <div class="wc">
    <div class="head">
      <el-button text :aria-label="$t(&quot;返回爆款工作台&quot;)" @click="router.push('/console/wb')"><ArrowLeft :size="16" /></el-button>
      <h2 class="h-title">{{ $t("创作台") }}</h2>
      <span class="h-sub">{{ $t("体裁 × 模式 × 素材，生成后可继续微调与转体裁") }}</span>
    </div>

    <div class="cols">
      <!-- 左：素材 -->
      <div class="col-left">
        <div class="sec-t">{{ $t("已选素材（") }}{{ $t(items.length) }}）</div>
        <div v-for="(it, i) in items" :key="it.id" class="mat">
          <div class="mat-head">
            <span v-if="mode === 'imitate'" class="role">{{ $t(i === 0 ? '风格骨架' : '信息源') }}</span>
            <span class="mat-title">{{ it.title }}</span>
            <el-button text size="small" @click="removeItem(i)"><X :size="14" /></el-button>
          </div>
          <div v-if="(it.content_text || '').trim()" class="mat-text">{{ it.content_text.slice(0, 100) }}</div>
          <el-alert v-else type="warning" :closable="false" :title="$t(&quot;该素材还没有文案正文&quot;)"
            :description="$t(&quot;回内容池「提取文案」或删除后手动粘贴文本导入&quot;)" />
        </div>
      </div>

      <!-- 中：体裁 / 模式 / 要求 -->
      <div class="col-mid">
        <div class="sec-t">{{ $t("选择体裁") }}</div>
        <div class="tpl-grid">
          <div v-for="t in templates" :key="t.key" class="tpl" :class="{ on: templateKey === t.key }"
            @click="templateKey = t.key">
            <span class="tpl-name">{{ t.name }}</span>
          </div>
        </div>

        <div class="sec-t">{{ $t("创作模式") }}</div>
        <div class="mode-list">
          <div v-for="m in MODES" :key="m.key" class="mode" :class="{ on: mode === m.key, dis: !m.ok }"
            @click="m.ok && (mode = m.key)">
            <component :is="m.icon" :size="15" />
            <div><div class="mode-name">{{ $t(m.label) }}</div><div class="mode-hint">{{ $t(m.hint) }}</div></div>
          </div>
        </div>

        <template v-if="mode === 'imitate'">
          <div class="sec-t">{{ $t("我的新主题 ") }}{{ $t(items.length === 2 ? '（可空，用第 2 条素材作信息源）' : '') }}</div>
          <el-input v-model="topic" :placeholder="$t(&quot;例：三伏天宝宝辅食怎么安排&quot;)" maxlength="200" show-word-limit />
        </template>

        <template v-if="styles.length && mode !== 'imitate'">
          <div class="sec-t">{{ $t("选风格（可选）") }}</div>
          <div class="style-row">
            <template v-if="selectedStyle">
              <span class="style-chip"><Palette :size="13" /> {{ selectedStyle.name }}
                <X :size="13" class="chip-x" @click="styleId = null" /></span>
              <el-button size="small" text @click="styleDialog = true">{{ $t("更换") }}</el-button>
            </template>
            <el-button v-else plain @click="styleDialog = true">
              <Palette :size="14" style="margin-right:5px" />{{ $t("从风格库选择 ") }}</el-button>
          </div>
        </template>

        <div class="sec-t">{{ $t("附加要求（可选）") }}</div>
        <el-input v-model="extra" type="textarea" :rows="2" resize="none" maxlength="500"
          :placeholder="$t(&quot;例：面向新手妈妈人群，结尾引导关注&quot;)" />

        <div class="sec-t">{{ $t("文案模型") }}</div>
        <el-select v-model="model" style="width: 100%">
          <el-option v-for="m in models" :key="m" :label="$t(m)" :value="m" />
        </el-select>

        <el-button type="primary" class="run" size="large" :loading="busy" :disabled="!canRun" @click="run">
          <Sparkles :size="16" style="margin-right:6px" />{{ $t(busy ? 'AI 生成中…' : '开始生成') }}
        </el-button>
      </div>

      <!-- 右：结果预览 -->
      <div class="col-right">
        <div class="sec-t">{{ $t("生成结果") }}</div>
        <div v-if="busy" class="res-box doing">
          <Loader :size="18" class="spin" /><span>{{ $t("AI 创作中，通常 10~30 秒…") }}</span>
        </div>
        <div v-else-if="result" class="res-box">
          <div v-if="result.content.title" class="res-title">{{ result.content.title }}</div>
          <div class="res-body">{{ result.content.body }}</div>
          <div v-if="result.content.tags && result.content.tags.length" class="res-tags">
            <span v-for="t in result.content.tags" :key="t" class="tag">#{{ t }}</span>
          </div>
          <el-button type="primary" plain style="margin-top:14px; width:100%"
            @click="router.push(`/console/wb/creations/${resultCreationId}`)">{{ $t(" 去微调 / 转体裁 / 复制发布 → ") }}</el-button>
        </div>
        <div v-else class="res-box placeholder">{{ $t("选好体裁与模式，点「开始生成」") }}</div>
      </div>
    </div>

    <!-- 风格库选择弹层（匿名风格卡，按平台+分类分组） -->
    <el-dialog v-model="styleDialog" :title="$t(&quot;选择风格&quot;)" width="640px">
      <div v-for="(group, gname) in styleGroups" :key="gname" class="style-group">
        <div class="style-g-name">{{ $t(gname) }}</div>
        <div class="style-grid">
          <div v-for="st in group" :key="st.id" class="style-card" :class="{ on: styleId === st.id }"
            @click="pickStyle(st)">
            <Palette :size="14" /><span>{{ st.name }}</span>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button text @click="styleId = null; styleDialog = false">{{ $t("不指定风格") }}</el-button>
      </template>
    </el-dialog>

    <RechargeDialog v-model="rechargeVisible" />
  </div>
</template>

<style scoped>
.wc { padding: var(--space-xl, 24px) var(--space-2xl, 32px); max-width: 1240px; }
.head { display: flex; align-items: center; gap: 8px; margin-bottom: 16px; }
.h-title { font-size: var(--font-size-page-title); font-weight: 700; margin: 0; }
.h-sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); }
.cols { display: grid; grid-template-columns: 300px 1fr 380px; gap: 16px; align-items: start; }
@media (max-width: 1000px) { .cols { grid-template-columns: 1fr; } }
.sec-t { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-secondary); margin: 14px 0 8px; }
.sec-t:first-child { margin-top: 0; }

.mat { border: 1px solid var(--color-border, #E5E7EB); border-radius: 10px; padding: 10px 12px; background: var(--color-fill-white); margin-bottom: 8px; }
.mat-head { display: flex; align-items: center; gap: 6px; }
.role { font-size: var(--font-size-meta); color: var(--color-text-brand); background: var(--color-selected-bg); border-radius: 999px; padding: 1px 8px; flex: none; }
.mat-title { flex: 1; font-size: var(--font-size-meta); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mat-text { font-size: var(--font-size-meta); color: var(--color-text-secondary); margin-top: 4px; overflow: hidden;
  text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }

.tpl-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.tpl { border: 1px solid var(--color-border, #E5E7EB); border-radius: 10px; padding: 12px 8px; text-align: center;
  cursor: pointer; font-size: var(--font-size-meta); font-weight: 600; background: var(--color-fill-white); transition: all .15s; }
.tpl.on { border-color: var(--color-primary, #2563EB); box-shadow: 0 0 0 1px var(--color-primary, #2563EB) inset; }

.mode-list { display: flex; flex-direction: column; gap: 8px; }
.mode { display: flex; align-items: center; gap: 10px; border: 1px solid var(--color-border, #E5E7EB);
  border-radius: 10px; padding: 10px 12px; cursor: pointer; background: var(--color-fill-white); }
.mode.on { border-color: var(--color-primary, #2563EB); box-shadow: 0 0 0 1px var(--color-primary, #2563EB) inset; }
.mode.dis { opacity: .45; cursor: not-allowed; }
.mode-name { font-size: var(--font-size-meta); font-weight: 600; }
.mode-hint { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.run { width: 100%; margin-top: 18px; }

.style-row { display: flex; align-items: center; gap: 8px; }
.style-chip { display: inline-flex; align-items: center; gap: 5px; font-size: var(--font-size-meta); font-weight: 600;
  color: var(--color-text-brand); background: var(--color-selected-bg); border-radius: 999px; padding: 4px 12px; }
.chip-x { cursor: pointer; opacity: .7; }
.chip-x:hover { opacity: 1; }
.style-group { margin-bottom: 14px; }
.style-g-name { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-secondary); margin-bottom: 8px; }
.style-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.style-card { display: flex; align-items: center; gap: 6px; border: 1px solid var(--color-border, #E5E7EB);
  border-radius: 10px; padding: 10px 12px; cursor: pointer; font-size: var(--font-size-meta); font-weight: 600; background: var(--color-fill-white); }
.style-card.on { border-color: var(--color-primary, #2563EB); box-shadow: 0 0 0 1px var(--color-primary, #2563EB) inset; }

.res-box { border: 1px solid var(--color-border, #E5E7EB); border-radius: 12px; background: var(--color-fill-white); padding: 16px; min-height: 200px; }
.res-box.placeholder, .res-box.doing { display: flex; align-items: center; justify-content: center;
  color: var(--color-text-tertiary); font-size: var(--font-size-meta); gap: 8px; }
.res-title { font-size: var(--font-size-body); font-weight: 600; margin-bottom: 8px; }
.res-body { font-size: var(--font-size-meta); line-height: 1.8; white-space: pre-wrap; color: var(--color-text-primary); max-height: 420px; overflow: auto; }
.res-tags { margin-top: 10px; display: flex; flex-wrap: wrap; gap: 6px; }
.tag { font-size: var(--font-size-meta); color: var(--color-info-normal); background: var(--color-info-bg); border-radius: 999px; padding: 1px 8px; }
.spin { animation: wc-spin .9s linear infinite; }
@keyframes wc-spin { to { transform: rotate(360deg); } }
@media (max-width: 768px) {
  .wc { padding: 0; }
  .head { flex-wrap: wrap; }
  .h-title { flex: none; }
  .h-sub { flex-basis: 100%; }
  .tpl-grid, .style-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
