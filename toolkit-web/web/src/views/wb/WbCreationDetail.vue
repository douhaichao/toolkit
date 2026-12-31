<script setup>
// 创作详情：版本链时间线 + 对话式微调 + 一键转体裁 + 分栏复制发布（AI 标识提醒常驻）。
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from '../../i18n/messages.js'
import { ArrowLeft, Copy, Sparkles, Repeat, Loader, Send } from '../../icons/index.js'
import api, { apiErr } from '../../api'
import { isInsufficient } from '../../proxyClient'
import { confirmProxyCost } from '../../proxyCost'
import RechargeDialog from '../../components/RechargeDialog.vue'
import PublishDialog from '../../components/PublishDialog.vue'

const route = useRoute()
const router = useRouter()
const cid = route.params.id

const creation = ref(null)
const versions = ref([])
const currentId = ref(0)
const templates = ref([])
const models = ref([])
const model = ref('')
const instruction = ref('')
const convertKey = ref('')
const busy = ref(false)
const rechargeVisible = ref(false)
const publishVisible = ref(false)

const current = computed(() => versions.value.find(v => v.id === currentId.value) || null)
const tplByKey = computed(() => Object.fromEntries(templates.value.map(t => [t.key, t])))
const currentTpl = computed(() => current.value ? tplByKey.value[current.value.template_key] : null)

// output_rules 超限提醒（Warning，不拦截复制）
const warnings = computed(() => {
  const v = current.value, t = currentTpl.value
  if (!v || !t || !t.output_rules) return []
  const r = t.output_rules, c = v.content, out = []
  if (r.title_max && (c.title || '').length > r.title_max) out.push(`标题 ${c.title.length} 字，建议 ≤${r.title_max}`)
  if (r.body_max && (c.body || '').length > r.body_max) out.push(`正文 ${c.body.length} 字，建议 ≤${r.body_max}`)
  const tn = (c.tags || []).length
  if (r.tags_min && tn && tn < r.tags_min) out.push(`标签 ${tn} 个，建议 ≥${r.tags_min}`)
  if (r.tags_max && tn > r.tags_max) out.push(`标签 ${tn} 个，建议 ≤${r.tags_max}`)
  return out
})

async function load() {
  try {
    const r = (await api.get(`/api/wb/creations/${cid}`)).data
    creation.value = r.creation
    versions.value = r.creation.versions || []
    if (versions.value.length) currentId.value = versions.value[versions.value.length - 1].id
  } catch (e) {
    ElMessage.error(apiErr(e, '加载失败'))
    router.replace('/console/wb/creations')
  }
}

onMounted(async () => {
  load()
  try {
    const [t, c] = await Promise.all([api.get('/api/wb/templates'), api.get('/api/wb/config')])
    templates.value = t.data.templates
    models.value = c.data.models
    model.value = c.data.default_model
  } catch (_) { /* ignore */ }
})

async function copyText(text, label = '') {
  try { await navigator.clipboard.writeText(text); ElMessage.success(`已复制${label}`) }
  catch (_) { ElMessage.warning('复制失败，请手动选择文本') }
}

function copyAll() {
  const c = current.value.content
  const parts = []
  if (c.title) parts.push(c.title)
  parts.push(c.body || '')
  if ((c.tags || []).length) parts.push(c.tags.map(t => '#' + t).join(' '))
  copyText(parts.filter(Boolean).join('\n\n'), '全部')
}

async function withCost(fn) {
  try {
    await confirmProxyCost({ kind: 'chat', model: model.value },
      { onRecharge: () => { rechargeVisible.value = true } })
  } catch (e) {
    if (e === 'cancel' || e === 'recharge') return
    ElMessage.error((e && e.message) || 'AI 能力暂不可用')
    return
  }
  busy.value = true
  try { await fn() } catch (e) {
    if (isInsufficient(e)) { rechargeVisible.value = true; return }
    ElMessage.error(apiErr(e, '生成失败'))
  } finally { busy.value = false }
}

function refine() {
  const ins = instruction.value.trim()
  if (!ins) { ElMessage.warning('请填写修改要求，例：再口语化一点'); return }
  withCost(async () => {
    const r = (await api.post(`/api/wb/creations/${cid}/refine`,
      { parent_version_id: currentId.value, instruction: ins, model: model.value },
      { timeout: 120000 })).data
    instruction.value = ''
    await load()
    currentId.value = r.version.id
    ElMessage.success(`微调完成（¥${Number(r.version.cost || 0).toFixed(2)}）`)
  })
}

function convert() {
  if (!convertKey.value) { ElMessage.warning('请选择目标体裁'); return }
  withCost(async () => {
    const r = (await api.post(`/api/wb/creations/${cid}/convert`,
      { template_key: convertKey.value, parent_version_id: currentId.value, model: model.value },
      { timeout: 120000 })).data
    convertKey.value = ''
    await load()
    currentId.value = r.version.id
    ElMessage.success(`转体裁完成（¥${Number(r.version.cost || 0).toFixed(2)}）`)
  })
}

const tplName = (key) => (tplByKey.value[key] || {}).name || key
</script>

<template>
  <div class="wd" v-if="creation">
    <div class="head">
      <el-button text @click="router.push('/console/wb/creations')"><ArrowLeft :size="16" /></el-button>
      <h2 class="h-title">{{ $t("创作详情") }}</h2>
      <span class="h-sub">{{ (creation.items_snapshot[0] || {}).title || '' }}</span>
    </div>

    <div class="cols">
      <!-- 左：版本链 -->
      <div class="col-left">
        <div class="sec-t">{{ $t("版本链（") }}{{ $t(versions.length) }}）</div>
        <div v-for="(v, i) in versions" :key="v.id" class="ver" :class="{ on: v.id === currentId }" @click="currentId = v.id">
          <div class="ver-head">
            <span class="ver-no">V{{ $t(i + 1) }}</span>
            <span class="ver-tpl">{{ $t(tplName(v.template_key)) }}</span>
            <span class="ver-cost">¥{{ $t(Number(v.cost || 0).toFixed(2)) }}</span>
          </div>
          <div v-if="v.style_name" class="ver-style">{{ $t("风格：") }}{{ $t(v.style_name) }}</div>
          <div v-if="v.instruction" class="ver-ins">{{ v.instruction }}</div>
          <div class="ver-time">{{ $t((v.created_at || '').slice(5, 16).replace('T', ' ')) }}</div>
        </div>
      </div>

      <!-- 右：当前版本 + 操作 -->
      <div class="col-main" v-if="current">
        <el-alert type="info" :closable="false" show-icon class="ai-note"
          :title="$t(&quot;本内容由 AI 生成，发布时请按平台要求添加「AI 生成」标识，并自行核实内容准确性。&quot;)" />

        <el-alert v-if="warnings.length" type="warning" :closable="false" show-icon class="ai-note"
          :title="$t(warnings.join('；'))" />

        <div class="panel">
          <div class="fld" v-if="current.content.title">
            <div class="fld-head"><span>{{ $t("标题") }}</span>
              <el-button size="small" text @click="copyText(current.content.title, '标题')"><Copy :size="13" />{{ $t(" 复制") }}</el-button>
            </div>
            <div class="fld-body title">{{ current.content.title }}</div>
          </div>
          <div class="fld">
            <div class="fld-head"><span>{{ $t("正文") }}</span>
              <el-button size="small" text @click="copyText(current.content.body, '正文')"><Copy :size="13" />{{ $t(" 复制") }}</el-button>
            </div>
            <div class="fld-body">{{ current.content.body }}</div>
          </div>
          <div class="fld" v-if="(current.content.tags || []).length">
            <div class="fld-head"><span>{{ $t("话题标签") }}</span>
              <el-button size="small" text @click="copyText(current.content.tags.map(t => '#' + t).join(' '), '标签')"><Copy :size="13" />{{ $t(" 复制") }}</el-button>
            </div>
            <div class="fld-body tags">
              <span v-for="t in current.content.tags" :key="t" class="tag">#{{ t }}</span>
            </div>
          </div>
          <div class="pub-row">
            <el-button style="flex:1" @click="copyAll">
              <Copy :size="15" style="margin-right:6px" />{{ $t("全部复制 ") }}</el-button>
            <el-button type="primary" style="flex:1" @click="publishVisible = true">
              <Send :size="15" style="margin-right:6px" />{{ $t("一键发布 ") }}</el-button>
          </div>
        </div>

        <div class="panel">
          <div class="sec-t" style="margin-top:0">{{ $t("继续创作（基于当前版本）") }}</div>
          <div class="op-row">
            <el-input v-model="instruction" :placeholder="$t(&quot;微调要求，例：再口语化一点 / 开头换个钩子&quot;)" maxlength="500"
              :disabled="busy" @keyup.enter="refine" />
            <el-button :loading="busy" @click="refine"><Sparkles :size="14" style="margin-right:4px" />{{ $t("微调") }}</el-button>
          </div>
          <div class="op-row">
            <el-select v-model="convertKey" :placeholder="$t(&quot;转成其它体裁…&quot;)" style="flex:1" :disabled="busy">
              <el-option v-for="t in templates.filter(t => t.key !== current.template_key)"
                :key="t.key" :label="t.name" :value="t.key" />
            </el-select>
            <el-button :loading="busy" @click="convert"><Repeat :size="14" style="margin-right:4px" />{{ $t("转体裁") }}</el-button>
            <el-select v-model="model" style="width:150px" :disabled="busy">
              <el-option v-for="m in models" :key="m" :label="$t(m)" :value="m" />
            </el-select>
          </div>
          <div v-if="busy" class="doing"><Loader :size="15" class="spin" />{{ $t(" AI 生成中…") }}</div>
        </div>
      </div>
    </div>

    <RechargeDialog v-model="rechargeVisible" />
    <PublishDialog v-if="current" v-model="publishVisible"
      :title="current.content.title" :body="current.content.body" :tags="current.content.tags || []"
      @recharge="rechargeVisible = true" />
  </div>
</template>

<style scoped>
.wd { padding: var(--space-xl, 24px) var(--space-2xl, 32px); max-width: 1100px; }
.head { display: flex; align-items: center; gap: 8px; margin-bottom: 16px; }
.h-title { font-size: var(--font-size-page-title); font-weight: 700; margin: 0; }
.h-sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 420px; }
.cols { display: grid; grid-template-columns: 260px 1fr; gap: 16px; align-items: start; }
@media (max-width: 900px) { .cols { grid-template-columns: 1fr; } }
.sec-t { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-secondary); margin-bottom: 8px; }

.ver { border: 1px solid var(--color-border, #E5E7EB); border-radius: 10px; padding: 10px 12px; background: var(--color-fill-white);
  margin-bottom: 8px; cursor: pointer; }
.ver.on { border-color: var(--color-primary, #2563EB); box-shadow: 0 0 0 1px var(--color-primary, #2563EB) inset; }
.ver-head { display: flex; align-items: center; gap: 8px; font-size: var(--font-size-meta); }
.ver-no { font-weight: 600; color: var(--color-primary, #2563EB); }
.ver-tpl { flex: 1; font-weight: 600; }
.ver-cost { font-size: var(--font-size-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.ver-ins { font-size: var(--font-size-meta); color: var(--color-text-brand); background: var(--color-selected-bg); border-radius: 6px; padding: 2px 8px; margin-top: 4px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ver-style { font-size: var(--font-size-meta); color: var(--color-info-normal); margin-top: 4px; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap; }
.ver-time { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-top: 4px; font-variant-numeric: tabular-nums; }

.ai-note { margin-bottom: 10px; }
.panel { border: 1px solid var(--color-border, #E5E7EB); border-radius: 12px; background: var(--color-fill-white); padding: 16px; margin-bottom: 12px; }
.fld { margin-bottom: 14px; }
.fld-head { display: flex; align-items: center; justify-content: space-between; font-size: var(--font-size-meta); font-weight: 600;
  color: var(--color-text-secondary); margin-bottom: 6px; }
.fld-body { font-size: var(--font-size-meta); line-height: 1.8; white-space: pre-wrap; background: var(--color-bg-soft, #fafafa);
  border: 1px solid var(--color-border, #E5E7EB); border-radius: 8px; padding: 10px 12px; max-height: 380px; overflow: auto; }
.fld-body.title { font-weight: 600; font-size: var(--font-size-body); }
.fld-body.tags { display: flex; flex-wrap: wrap; gap: 6px; }
.tag { font-size: var(--font-size-meta); color: var(--color-info-normal); background: var(--color-info-bg); border-radius: 999px; padding: 1px 8px; }
.pub-row { display: flex; gap: 8px; }
.op-row { display: flex; gap: 8px; margin-bottom: 8px; }
.doing { display: flex; align-items: center; gap: 6px; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.spin { animation: wd-spin .9s linear infinite; }
@keyframes wd-spin { to { transform: rotate(360deg); } }
</style>
