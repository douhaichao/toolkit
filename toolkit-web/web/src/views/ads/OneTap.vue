<script setup>
// 一键成片 —— 三端共用的主创作流程。
//
// 产品口径：**唯一必填的是「说什么」**。风格、时长、音色、自有素材全是可选增强，
// 不选就走默认。原来的「产品广告成片」和「爆款风格仿写」不是两个功能，
// 是第 1 步的两个入口（代码里本来就是同一个页面的 mode 分支），这里正式合并。
//
// 计费红线：提交前**必须**走 quote 弹确认框。单镜 2.5 元、15 秒 6 镜 = 15 元，
// 是全站最贵的链路，不能扣完才告诉用户。
import { ref, computed, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from '../../i18n/messages.js'
import { Wand2, Sparkles, ArrowRight } from '../../icons/index.js'
import { useUser } from '../../store'
import { apiErr } from '../../api'
import { oneTapQuote, oneTapSubmit, renderJob, MODES, DURATIONS } from '../../oneTapApi'

const router = useRouter()
const store = useUser()

const mode = ref('workshop')
const brief = ref('')
const sourceText = ref('')
const script = ref('')
const duration = ref(15)
const busy = ref(false)

// 进行中的编排任务：提交后就地显示进度，不把用户甩去别的页面
const job = ref(null)
let timer = null
onUnmounted(() => clearInterval(timer))

const modeHint = computed(() => MODES.find(m => m.value === mode.value)?.hint || '')

/** 当前这一步的正文。三种模式共用一个提交体，后端按 mode 取对应字段。 */
const payload = computed(() => ({
  mode: mode.value,
  brief: brief.value.trim(),
  sourceText: sourceText.value.trim(),
  script: script.value.trim(),
  duration: duration.value,
}))

const canSubmit = computed(() => {
  if (mode.value === 'workshop') return brief.value.trim().length >= 4
  if (mode.value === 'imitate') return sourceText.value.trim().length >= 20
  return script.value.trim().length >= 10
})

async function go() {
  if (!canSubmit.value || busy.value) return
  busy.value = true
  try {
    const q = await oneTapQuote(payload.value)

    // 免费用户在这里就引导开通，而不是让他填完表单再被拒
    if (q.needMember) {
      busy.value = false
      await ElMessageBox.confirm(
        '一键成片需开通会员后使用。开通后可用全部 AI 创作能力。',
        '需开通会员', { confirmButtonText: '去开通', cancelButtonText: '再看看', type: 'warning' })
        .then(() => store.openPlan()).catch(() => {})
      return
    }
    if (!q.enough) {
      busy.value = false
      ElMessage.warning(`余额不足：本次预计 ¥${q.total.toFixed(2)}，当前 ¥${q.balance.toFixed(2)}`)
      return
    }

    const b = q.breakdown || {}
    await ElMessageBox.confirm(
      `<div style="line-height:1.9">
         <div>本次预计扣费 <b style="font-size:18px">¥${q.total.toFixed(2)}</b></div>
         <div style="color:#686b70;font-size:var(--font-size-meta);margin-top:8px">
           画面 ${q.aiShots} 镜 × ¥${q.shotUnitPrice} = ¥${(b.shots || 0).toFixed(2)}<br>
           脚本与分镜 ¥${(b.script || 0).toFixed(2)}　配音 ¥${(b.voice || 0).toFixed(2)}　合成 ¥${(b.render || 0).toFixed(2)}
         </div>
         <div style="color:#af7b0b;font-size:var(--font-size-meta);margin-top:10px">${q.note || ''}</div>
         <div style="color:#686b70;font-size:var(--font-size-meta);margin-top:6px">当前余额 ¥${q.balance.toFixed(2)}</div>
       </div>`,
      '扣费确认',
      { dangerouslyUseHTMLString: true, confirmButtonText: '确认并开始', cancelButtonText: '再改改' })

    job.value = await oneTapSubmit(payload.value)
    poll()
    ElMessage.success('已开始生成，可以留在这页看进度')
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') ElMessage.error(apiErr(e, '提交失败'))
  } finally {
    busy.value = false
  }
}

/** 轮询编排进度。编排完成会交棒给渲染任务，那条另算，这里只跟到「已提交合成」。 */
function poll() {
  clearInterval(timer)
  timer = setInterval(async () => {
    if (!job.value?.id) return clearInterval(timer)
    try {
      job.value = await renderJob(job.value.id)
      if (['DONE', 'FAILED'].includes(job.value.status)) clearInterval(timer)
    } catch (_) { /* 网络抖动继续轮询，别把进度条打断 */ }
  }, 4000)
}

function reset() {
  clearInterval(timer)
  job.value = null
}
</script>

<template>
  <div class="wrap">
    <div class="head">
      <h2><Wand2 :size="20" />{{ $t(" 一键成片") }}</h2>
      <p>{{ $t("说清楚要讲什么，剩下的交给 AI：写脚本 → 拆分镜 → 逐镜生成画面 → 配字幕 → 云端合成。") }}</p>
    </div>

    <!-- 进行中：就地显示进度，不跳走 -->
    <el-card v-if="job" shadow="never" class="job">
      <div class="job-stage">{{ $t(job.stage || '排队中') }}</div>
      <el-progress :percentage="Math.round((job.progress || 0) * 100)"
                   :status="job.status === 'FAILED' ? 'exception' : undefined" />
      <div v-if="job.status === 'FAILED'" class="job-err">{{ $t(job.error) }}</div>
      <div v-else-if="job.status === 'DONE'" class="job-ok">{{ $t(" 画面与配音都好了，正在云端合成成片 —— 完成后可在「我的作品」里看。 ") }}</div>
      <div v-else class="job-tip">{{ $t(" 逐镜生成比较慢（每镜 30~90 秒），可以先去干别的，任务在后台跑，不会因为关页面中断。 ") }}</div>
      <div class="job-actions">
        <el-button v-if="['DONE', 'FAILED'].includes(job.status)" @click="reset">{{ $t("再做一条") }}</el-button>
        <el-button v-if="job.status === 'DONE'" type="primary"
                   @click="router.push('/console/ads/projects')">{{ $t("去看作品 ") }}<ArrowRight :size="14" /></el-button>
      </div>
    </el-card>

    <template v-else>
      <!-- 第 1 步：说什么（唯一必填） -->
      <el-card shadow="never" class="step">
        <div class="step-head"><span class="no">1</span>{{ $t(" 说什么") }}<em>{{ $t("必填") }}</em></div>
        <el-radio-group v-model="mode" size="large" class="modes">
          <el-radio-button v-for="m in MODES" :key="m.value" :value="m.value">{{ $t(m.label) }}</el-radio-button>
        </el-radio-group>
        <p class="hint">{{ $t(modeHint) }}</p>

        <el-input v-if="mode === 'workshop'" v-model="brief" type="textarea" :rows="4"
                  maxlength="500" show-word-limit
                  :placeholder="$t(&quot;例：手工现烤的低糖全麦贝果，主打健身人群的早餐，当天现做当天发&quot;)" />
        <el-input v-else-if="mode === 'imitate'" v-model="sourceText" type="textarea" :rows="6"
                  maxlength="3000" show-word-limit
                  :placeholder="$t(&quot;粘贴那条爆款视频的口播原文（至少 20 字）。可以先用「视频转文本」提取。&quot;)" />
        <el-input v-else v-model="script" type="textarea" :rows="8"
                  maxlength="3000" show-word-limit :placeholder="$t(&quot;把你写好的口播稿粘进来&quot;)" />
      </el-card>

      <!-- 第 2 步：怎么说（可跳过） -->
      <el-card shadow="never" class="step">
        <div class="step-head"><span class="no">2</span>{{ $t(" 怎么说") }}<em class="opt">{{ $t("可跳过") }}</em></div>
        <div class="field">
          <label>{{ $t("成片时长") }}</label>
          <el-radio-group v-model="duration">
            <el-radio-button v-for="d in DURATIONS" :key="d.value" :value="d.value">{{ $t(d.label) }}</el-radio-button>
          </el-radio-group>
          <span class="unit">{{ $t(DURATIONS.find(d => d.value === duration)?.hint) }}</span>
        </div>
        <p class="hint">{{ $t(" 时长直接决定镜头数，也就决定了花多少钱 —— 每个镜头一次文生视频。 默认 15 秒是性价比最高的一档。 ") }}</p>
      </el-card>

      <div class="submit">
        <el-button type="primary" size="large" :loading="busy" :disabled="!canSubmit" @click="go">
          <Sparkles :size="16" style="margin-right:6px" />{{ $t(" 生成成片 ") }}</el-button>
        <span class="submit-hint">{{ $t("点了会先告诉你要花多少钱，确认后才开始") }}</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.wrap { max-width: 860px; }
.head h2 { display: flex; align-items: center; gap: 8px; font-size: var(--font-size-page-title); margin: 0 0 6px; }
.head p { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin: 0 0 20px; }
.step { margin-bottom: 16px; }
.step-head { display: flex; align-items: center; gap: 8px; font-size: var(--font-size-body); font-weight: 600; margin-bottom: 14px; }
.step-head .no { display: inline-flex; align-items: center; justify-content: center;
  width: 22px; height: 22px; border-radius: 50%; background: var(--grad-primary); color: #fff; font-size: var(--font-size-meta); }
.step-head em { font-style: normal; font-size: var(--font-size-meta); font-weight: 400; color: var(--color-error-normal); }
.step-head em.opt { color: var(--color-text-tertiary); }
.modes { margin-bottom: 8px; }
.hint { font-size: var(--font-size-meta); color: var(--color-text-tertiary); line-height: 1.7; margin: 8px 0 12px; }
.field { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.field label { font-size: var(--font-size-label); color: var(--color-text-secondary); }
.unit { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.submit { display: flex; align-items: center; gap: 14px; margin-top: 4px; }
.submit-hint { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.job { text-align: center; padding: 12px 0; }
.job-stage { font-size: var(--font-size-body); font-weight: 600; margin-bottom: 14px; }
.job-tip, .job-ok, .job-err { font-size: var(--font-size-meta); line-height: 1.8; margin-top: 14px; }
.job-tip { color: var(--color-text-tertiary); }
.job-ok { color: var(--color-success-normal); }
.job-err { color: var(--color-error-normal); }
.job-actions { margin-top: 18px; display: flex; gap: 10px; justify-content: center; }
</style>
