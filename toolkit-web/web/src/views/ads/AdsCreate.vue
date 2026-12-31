<script setup>
// 广告成片工坊 · 生成器（stepper）：输入 → 脚本（可编辑） → 分镜（可编辑） → 保存工程。
// mode=workshop 产品广告成片｜mode=imitate A文案+B风格仿写（query 带入，页内可切）。
// 生成类接口 403 = 会员门禁 → 引导开通（store.openPlan()）。
import { ref, computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from '../../i18n/messages.js'
import {
  Clapperboard, ArrowLeft, ArrowRight, Wand2, Loader, Save, Palette, RotateCcw,
} from '../../icons/index.js'
import { apiErr } from '../../api'
import { useUser } from '../../store'
import RechargeDialog from '../../components/RechargeDialog.vue'
import {
  adsIndustries, adsTemplates, adsTemplateDetail, adsParseStyle, adsAdScript, adsImitate,
  adsStoryboard, adsProjectCreate, dnaLabel, scriptVoiceover,
} from '../../adsApi'

const router = useRouter()
const route = useRoute()
const store = useUser()

const mode = ref(route.query.mode === 'imitate' ? 'imitate' : 'workshop')
const step = ref(0)
const busy = ref(false)
const totalCost = ref(0)
const rechargeVisible = ref(false)

// ---- 第 1 步：输入 ----
const industries = ref([])
const templates = ref([])
const form = ref({
  industry_id: null,
  template_id: route.query.template ? Number(route.query.template) : null,
  duration: 30,
  product_desc: '',      // workshop
  source_text: '',       // imitate：A 视频口播文案
  b_text: '',            // imitate：自选 B 视频文案（现场解析）
})
const parsedDna = ref(null)      // 自选 B 解析出的 DNA
const templateDna = ref(null)    // 样板 DNA（选中样板后拉详情）

const activeDna = computed(() => (form.value.template_id ? templateDna.value : parsedDna.value))

// ---- 第 2 步：脚本 ----
const script = ref(null)         // workshop：{title,hook,selling_points,segments,cta} / imitate：{voiceover,structure,est_seconds}
const voiceoverEdit = ref('')    // 口播全文（用户可改，进入分镜的输入）

// ---- 第 3 步：分镜 ----
const storyboard = ref([])

// 计费类错误统一处理：403=未开会员 → 开通弹窗；402=余额不足 → 充值弹窗。
// 少了 402 这支，余额为 0 的会员点生成只会看到一条普通报错，页面上没有任何充值入口。
function forbidden(e) {
  const st = e?.response?.status
  if (st === 403) {
    ElMessage.warning(apiErr(e, '该功能需开通会员'))
    store.openPlan()
    return true
  }
  if (st === 402) {
    ElMessage.warning(apiErr(e, '余额不足，请先充值'))
    rechargeVisible.value = true
    return true
  }
  return false
}

async function onTemplateChange() {
  templateDna.value = null
  if (!form.value.template_id) return
  try {
    const t = await adsTemplateDetail(form.value.template_id)
    templateDna.value = t.style_dna || null
    if (!form.value.industry_id && t.industry_id) form.value.industry_id = t.industry_id
  } catch (e) { ElMessage.error(apiErr(e, '样板加载失败')) }
}

async function parseB() {
  const text = form.value.b_text.trim()
  if (text.length < 20) { ElMessage.warning('请先粘贴 B 视频的口播文案（可用「文本解析」提取，至少 20 字）'); return }
  busy.value = true
  try {
    const r = await adsParseStyle({ text })
    parsedDna.value = r.style_dna
    totalCost.value += r.cost || 0
    form.value.template_id = null
    ElMessage.success('风格解析完成')
  } catch (e) { if (!forbidden(e)) ElMessage.error(apiErr(e, '风格解析失败')) }
  finally { busy.value = false }
}

async function genScript() {
  busy.value = true
  try {
    if (mode.value === 'workshop') {
      if (form.value.product_desc.trim().length < 4) { ElMessage.warning('请先描述你的产品/店铺'); busy.value = false; return }
      const r = await adsAdScript({
        product_desc: form.value.product_desc.trim(),
        industry_id: form.value.industry_id || undefined,
        template_id: form.value.template_id || undefined,
        duration: form.value.duration,
      })
      script.value = r.script
      totalCost.value += r.cost || 0
    } else {
      if (form.value.source_text.trim().length < 20) { ElMessage.warning('请先粘贴 A 视频的口播文案'); busy.value = false; return }
      if (!form.value.template_id && !parsedDna.value) { ElMessage.warning('请选择样板风格，或先解析自选 B 视频'); busy.value = false; return }
      const r = await adsImitate({
        source_text: form.value.source_text.trim(),
        template_id: form.value.template_id || undefined,
        style_dna: form.value.template_id ? undefined : parsedDna.value,
      })
      script.value = r.result
      totalCost.value += r.cost || 0
    }
    voiceoverEdit.value = scriptVoiceover(script.value)
    step.value = 1
  } catch (e) { if (!forbidden(e)) ElMessage.error(apiErr(e, '生成失败，请重试')) }
  finally { busy.value = false }
}

async function genStoryboard() {
  if (voiceoverEdit.value.trim().length < 10) { ElMessage.warning('口播脚本为空'); return }
  busy.value = true
  try {
    const r = await adsStoryboard({
      voiceover: voiceoverEdit.value.trim(),
      template_id: form.value.template_id || undefined,
      style_dna: form.value.template_id ? undefined : (activeDna.value || undefined),
      // 工坊模式带上用户所选时长（15/30s）；仿写模式用模型估算的口播秒数收口。
      // est_seconds 可能是小数，取整后再传（后端也容错，两边都不依赖对方的宽容）
      target_seconds: mode.value === 'workshop'
        ? form.value.duration
        : (script.value && script.value.est_seconds
          ? Math.round(Number(script.value.est_seconds)) : undefined),
    })
    storyboard.value = r.storyboard
    totalCost.value += r.cost || 0
    step.value = 2
  } catch (e) { if (!forbidden(e)) ElMessage.error(apiErr(e, '分镜生成失败，请重试')) }
  finally { busy.value = false }
}

const totalSeconds = computed(() =>
  Math.round(storyboard.value.reduce((a, s) => a + (Number(s.seconds) || 0), 0) * 10) / 10)

async function saveProject() {
  busy.value = true
  try {
    const p = await adsProjectCreate({
      mode: mode.value === 'imitate' ? 'imitate' : 'ad_workshop',
      industry_id: form.value.industry_id || undefined,
      template_id: form.value.template_id || undefined,
      dna_snapshot: activeDna.value || undefined,
      source_text: mode.value === 'workshop' ? form.value.product_desc : form.value.source_text,
      script_json: { ...(script.value || {}), voiceover_final: voiceoverEdit.value },
      storyboard_json: storyboard.value,
      duration_seconds: Math.round(totalSeconds.value) || undefined,
      cost: totalCost.value,
    })
    ElMessage.success('工程已保存')
    router.push(`/console/ads/projects/${p.id}`)
  } catch (e) { if (!forbidden(e)) ElMessage.error(apiErr(e, '保存失败')) }
  finally { busy.value = false }
}

onMounted(async () => {
  try { industries.value = await adsIndustries() } catch (e) {}
  try { templates.value = await adsTemplates(0) } catch (e) {}
  if (form.value.template_id) onTemplateChange()
})
</script>

<template>
  <div class="ads-create">
    <div class="head">
      <el-button text @click="router.push('/console/ads')"><ArrowLeft :size="16" /></el-button>
      <div class="h-icon"><Clapperboard :size="32" weight="fill" /></div>
      <h2 class="h-title">{{ $t(mode === 'workshop' ? '产品广告成片' : '爆款风格仿写') }}</h2>
      <span class="sp" />
      <el-tag v-if="totalCost > 0" type="info" effect="plain">{{ $t("本次已消耗 ¥") }}{{ $t(totalCost.toFixed(2)) }}</el-tag>
    </div>

    <el-steps :active="step" align-center class="steps">
      <el-step :title="$t(&quot;输入素材&quot;)" />
      <el-step :title="$t(&quot;确认脚本&quot;)" />
      <el-step :title="$t(&quot;分镜与保存&quot;)" />
    </el-steps>

    <!-- 第 1 步 -->
    <div v-show="step === 0" class="panel">
      <el-radio-group v-model="mode" class="mode-switch">
        <el-radio-button value="workshop">{{ $t("产品广告成片") }}</el-radio-button>
        <el-radio-button value="imitate">{{ $t("A 文案 + B 风格仿写") }}</el-radio-button>
      </el-radio-group>

      <el-form label-position="top" class="form">
        <template v-if="mode === 'workshop'">
          <el-form-item :label="$t(&quot;产品 / 店铺描述&quot;)" required>
            <el-input v-model="form.product_desc" type="textarea" :rows="4" maxlength="2000" show-word-limit
              :placeholder="$t(&quot;例：手工加厚棉被，新疆长绒棉，主打冬季保暖，工厂直发，89 元起…（写得越具体，脚本越准）&quot;)" />
          </el-form-item>
          <div class="row">
            <el-form-item :label="$t(&quot;行业&quot;)">
              <el-select v-model="form.industry_id" clearable :placeholder="$t(&quot;选择行业&quot;)" style="width:180px">
                <el-option v-for="i in industries" :key="i.id" :label="i.name" :value="i.id" />
              </el-select>
            </el-form-item>
            <el-form-item :label="$t(&quot;广告时长&quot;)">
              <el-radio-group v-model="form.duration">
                <el-radio-button :value="15">{{ $t("15 秒") }}</el-radio-button>
                <el-radio-button :value="30">{{ $t("30 秒") }}</el-radio-button>
              </el-radio-group>
            </el-form-item>
          </div>
        </template>

        <template v-else>
          <el-form-item :label="$t(&quot;A 视频口播文案（想借鉴内容的那条）&quot;)" required>
            <el-input v-model="form.source_text" type="textarea" :rows="5" maxlength="8000" show-word-limit
              :placeholder="$t(&quot;把 A 视频的口播文案粘贴到这里。还没有文案？先去「文本解析」用链接提取。&quot;)" />
          </el-form-item>
        </template>

        <el-form-item :label="$t(mode === 'workshop' ? '风格样板（可选，让脚本贴合行业爆款节奏）' : 'B 风格（二选一：选样板 或 解析自选视频）')">
          <el-select v-model="form.template_id" clearable :placeholder="$t(&quot;从行业样板库选择&quot;)" style="width:280px"
            @change="onTemplateChange">
            <el-option v-for="t in templates" :key="t.id"
              :label="$t(`${t.style_name || '未命名'}（${t.industry_name || '通用'}）`)" :value="t.id" />
          </el-select>
        </el-form-item>

        <el-form-item v-if="mode === 'imitate' && !form.template_id" :label="$t(&quot;或：粘贴自选 B 视频的口播文案，现场解析风格&quot;)">
          <el-input v-model="form.b_text" type="textarea" :rows="3" maxlength="8000"
            :placeholder="$t(&quot;B 视频（想模仿风格的那条）的口播文案&quot;)" />
          <el-button style="margin-top:8px" :loading="busy" @click="parseB">
            <Palette :size="14" style="margin-right:5px" />{{ $t("解析 B 风格 ") }}</el-button>
        </el-form-item>

        <div v-if="activeDna" class="dna">
          <span class="dna-t"><Palette :size="13" />{{ $t(" 当前风格：") }}</span>
          <el-tag size="small" effect="light">{{ $t(dnaLabel('narrative_model', activeDna.narrative_model)) }}</el-tag>
          <el-tag size="small" effect="plain">{{ $t(dnaLabel('rhythm', activeDna.rhythm)) }}</el-tag>
          <el-tag size="small" effect="plain">{{ $t(dnaLabel('bgm_emotion', activeDna.bgm_emotion)) }}</el-tag>
          <el-tag v-if="activeDna.tone" size="small" effect="plain">{{ activeDna.tone }}</el-tag>
        </div>
      </el-form>

      <div class="acts">
        <el-button type="primary" :loading="busy" @click="genScript">
          <Wand2 :size="15" style="margin-right:5px" />{{ $t(mode === 'workshop' ? '生成广告脚本' : '开始仿写') }}
        </el-button>
      </div>
    </div>

    <!-- 第 2 步 -->
    <div v-show="step === 1" class="panel">
      <template v-if="script && mode === 'workshop'">
        <h3 class="p-title">{{ script.title || $t("广告脚本") }}</h3>
        <div class="script-meta">
          <el-tag type="warning" effect="light">{{ $t("钩子") }}</el-tag><span>{{ script.hook }}</span>
        </div>
        <div class="script-meta" v-if="script.selling_points && script.selling_points.length">
          <el-tag effect="light">{{ $t("卖点") }}</el-tag><span>{{ script.selling_points.join('｜') }}</span>
        </div>
      </template>
      <template v-if="script && mode === 'imitate' && script.structure">
        <div class="script-meta">
          <el-tag effect="light">{{ $t("结构") }}</el-tag><span>{{ (script.structure || []).join(' → ') }}</span>
        </div>
      </template>

      <el-form label-position="top">
        <el-form-item :label="$t(&quot;口播全文（可直接修改，下一步按它出分镜）&quot;)">
          <el-input v-model="voiceoverEdit" type="textarea" :rows="10" maxlength="8000" show-word-limit />
        </el-form-item>
      </el-form>

      <div class="acts">
        <el-button plain @click="step = 0"><ArrowLeft :size="14" style="margin-right:4px" />{{ $t("上一步") }}</el-button>
        <el-button plain :loading="busy" @click="genScript"><RotateCcw :size="14" style="margin-right:4px" />{{ $t("重新生成") }}</el-button>
        <el-button type="primary" :loading="busy" @click="genStoryboard">{{ $t(" 生成分镜") }}<ArrowRight :size="14" style="margin-left:4px" />
        </el-button>
      </div>
    </div>

    <!-- 第 3 步 -->
    <div v-show="step === 2" class="panel">
      <div class="sb-head">
        <span>{{ $t("共 ") }}{{ $t(storyboard.length) }}{{ $t(" 镜 · 约 ") }}{{ $t(totalSeconds) }}{{ $t(" 秒（画面描述可直接用于文生视频）") }}</span>
      </div>
      <el-table :data="storyboard" size="default" style="width:100%">
        <el-table-column label="#" width="48">
          <template #default="{ $index }">{{ $t($index + 1) }}</template>
        </el-table-column>
        <el-table-column :label="$t(&quot;秒&quot;)" width="90" align="right">
          <template #default="{ row }"><el-input-number v-model="row.seconds" :min="1" :max="15" :step="0.5" size="small" controls-position="right" style="width:76px" /></template>
        </el-table-column>
        <el-table-column :label="$t(&quot;画面描述（t2v 提示词）&quot;)" min-width="260">
          <template #default="{ row }"><el-input v-model="row.visual" type="textarea" autosize size="small" /></template>
        </el-table-column>
        <el-table-column :label="$t(&quot;字幕&quot;)" min-width="180">
          <template #default="{ row }"><el-input v-model="row.subtitle" type="textarea" autosize size="small" /></template>
        </el-table-column>
        <el-table-column :label="$t(&quot;景别&quot;)" width="100">
          <template #default="{ row }"><el-input v-model="row.shot_type" size="small" /></template>
        </el-table-column>
      </el-table>

      <div class="acts">
        <el-button plain @click="step = 1"><ArrowLeft :size="14" style="margin-right:4px" />{{ $t("上一步") }}</el-button>
        <el-button plain :loading="busy" @click="genStoryboard"><RotateCcw :size="14" style="margin-right:4px" />{{ $t("重出分镜") }}</el-button>
        <el-button type="primary" :loading="busy" @click="saveProject">
          <Save :size="15" style="margin-right:5px" />{{ $t("保存为工程 ") }}</el-button>
      </div>
      <p class="hint">{{ $t("保存后可在「我的工程」继续：配音、字幕与成片（桌面端可本地合成；网页端合成能力上线中）。") }}</p>
    </div>

    <div v-if="busy" class="busy"><Loader :size="15" class="spin" />{{ $t(" AI 处理中，请稍候…") }}</div>

    <RechargeDialog v-model="rechargeVisible" />
  </div>
</template>

<style scoped>
.ads-create { max-width: 960px; margin: 0 auto; }
.head { display: flex; align-items: center; gap: 10px; margin-bottom: 18px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  background: var(--color-category-video); color: #fff;  }
.h-title { margin: 0; font-size: var(--font-size-page-title); font-weight: 600; }
.sp { flex: 1; }
.steps { margin-bottom: 24px; }
.panel { background: var(--el-bg-color); border: 1px solid var(--el-border-color-lighter); border-radius: 14px; padding: 24px; }
.mode-switch { margin-bottom: 18px; }
.row { display: flex; gap: 24px; flex-wrap: wrap; }
.dna { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; padding: 10px 12px;
  background: var(--el-fill-color-light); border-radius: 8px; font-size: var(--font-size-meta); }
.dna-t { display: inline-flex; align-items: center; gap: 4px; color: var(--el-text-color-secondary); }
.acts { display: flex; gap: 10px; margin-top: 18px; }
.p-title { margin: 0 0 10px; font-size: var(--font-size-body); font-weight: 600; }
.script-meta { display: flex; align-items: baseline; gap: 8px; margin-bottom: 8px; font-size: var(--font-size-meta); }
.sb-head { margin-bottom: 10px; font-size: var(--font-size-meta); color: var(--el-text-color-secondary); }
.hint { margin: 12px 0 0; font-size: var(--font-size-meta); color: var(--el-text-color-placeholder); }
.busy { margin-top: 12px; font-size: var(--font-size-meta); color: var(--el-text-color-secondary); }
.spin { animation: spin 1s linear infinite; vertical-align: -3px; }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
