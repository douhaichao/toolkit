<script setup>
// 广告成片工坊 · 工程详情：查看/编辑脚本与分镜，分栏复制导出（文本免费）。
// 配音与成片：桌面端可本地合成（一键成片流水线）；网页端服务端合成为阶段二能力。
import { ref, computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from '../../i18n/messages.js'
import {
  Clapperboard, ArrowLeft, Save, Copy, Loader, MonitorSmartphone, Pencil, Mic, Download, Share2,
} from '../../icons/index.js'
import api, { apiErr } from '../../api'
import { useUser } from '../../store'
import RechargeDialog from '../../components/RechargeDialog.vue'
import { adsProjectDetail, adsProjectUpdate, editorFromAdProject } from '../../adsApi'

const router = useRouter()
const route = useRoute()
const id = Number(route.params.id)

const p = ref(null)
const loading = ref(true)
const saving = ref(false)
const renaming = ref(false)
const nameEdit = ref('')

const voiceover = computed(() => {
  const s = p.value?.script_json || {}
  if (s.voiceover_final) return s.voiceover_final
  if (Array.isArray(s.segments)) return s.segments.map(x => x.voiceover || '').join('\n')
  return s.voiceover || ''
})
const storyboardText = computed(() =>
  (p.value?.storyboard_json || [])
    .map(s => `#${s.seq} [${s.seconds}s][${s.shot_type}] ${s.visual}${s.subtitle ? '\n字幕：' + s.subtitle : ''}`)
    .join('\n\n'))
const subtitleText = computed(() =>
  (p.value?.storyboard_json || []).map(s => s.subtitle).filter(Boolean).join('\n'))

async function load() {
  loading.value = true
  try {
    p.value = await adsProjectDetail(id)
    nameEdit.value = p.value.project_name
  } catch (e) { ElMessage.error(apiErr(e, '加载失败')) }
  finally { loading.value = false }
}

async function rename() {
  if (!nameEdit.value.trim() || nameEdit.value.trim() === p.value.project_name) { renaming.value = false; return }
  try {
    p.value = await adsProjectUpdate(id, { project_name: nameEdit.value.trim() })
    ElMessage.success('已重命名')
  } catch (e) { ElMessage.error(apiErr(e, '重命名失败')) }
  finally { renaming.value = false }
}

async function saveStoryboard() {
  saving.value = true
  try {
    p.value = await adsProjectUpdate(id, { storyboard_json: p.value.storyboard_json })
    ElMessage.success('分镜已保存')
  } catch (e) { ElMessage.error(apiErr(e, '保存失败')) }
  finally { saving.value = false }
}

async function copyText(text, label) {
  if (!text) { ElMessage.warning('暂无内容'); return }
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success(label + '已复制')
  } catch { ElMessage.error('复制失败，请手动选择复制') }
}

// ---- 配音（复用 /api/proxy/tts 计费闭环）+ SRT 导出（前端按分镜时间轴生成） ----
const store = useUser()
const ttsDlg = ref(false)
const ttsBusy = ref(false)
const rechargeVisible = ref(false)
const voices = ref([])
const voiceId = ref('')

async function openTts() {
  ttsDlg.value = true
  if (!voices.value.length) {
    try {
      const r = await api.get('/api/voice-library', { params: { limit: 100 } })
      voices.value = (r.data.rows || []).filter(v => v.voice_id)
      if (voices.value.length && !voiceId.value) voiceId.value = voices.value[0].voice_id
    } catch (e) { ElMessage.error(apiErr(e, '音色列表加载失败')) }
  }
}

async function genTts() {
  if (!voiceId.value) { ElMessage.warning('请先选择音色（可在 AI 创作 · 音色库 复刻）'); return }
  if (!voiceover.value.trim()) { ElMessage.warning('口播脚本为空'); return }
  ttsBusy.value = true
  try {
    const r = await api.post('/api/proxy/tts', { text: voiceover.value.trim(), voice: voiceId.value })
    p.value = await adsProjectUpdate(id, { audio_url: r.data.audio_url, add_cost: r.data.cost || 0 })
    ttsDlg.value = false
    ElMessage.success('配音完成（音频直链 24 小时内有效，请及时下载）')
  } catch (e) {
    const st = e?.response?.status
    if (st === 403) { ElMessage.warning(apiErr(e, '需开通会员')); store.openPlan() }
    else if (st === 402) { ElMessage.warning(apiErr(e, '余额不足，请先充值')); rechargeVisible.value = true }
    else ElMessage.error(apiErr(e, '配音失败'))
  } finally { ttsBusy.value = false }
}

function srtTime(sec) {
  const ms = Math.max(0, Math.round(sec * 1000))
  const pad = (n, w = 2) => String(n).padStart(w, '0')
  return `${pad(Math.floor(ms / 3600000))}:${pad(Math.floor(ms / 60000) % 60)}:${pad(Math.floor(ms / 1000) % 60)},${pad(ms % 1000, 3)}`
}

// 发布到广场：必须用户主动勾选授权，且随时可撤回
const pubDlg = ref(false)
const pubBusy = ref(false)
const pubForm = ref({ render_job_id: null, title: '', description: '', author_alias: '', consent: false })
const myRenders = ref([])

async function openPublish() {
  pubDlg.value = true
  pubForm.value = {
    render_job_id: null, title: p.value?.project_name || '',
    description: '', author_alias: '', consent: false,
  }
  try {
    const r = await api.get('/api/v1/editor/renders', { params: { limit: 50 } })
    // 只有已完成、且属于本工程的成片才能投稿
    myRenders.value = (r.data.data.renders || []).filter(
      j => j.status === 'DONE' && j.has_output)
  } catch (e) { ElMessage.warning(apiErr(e, '成片列表加载失败')) }
}

async function doPublish() {
  if (!pubForm.value.render_job_id) { ElMessage.warning('请选择要公开的成片'); return }
  if (!pubForm.value.consent) { ElMessage.warning('请先勾选同意公开展示'); return }
  pubBusy.value = true
  try {
    const { scPublish } = await import('../../showcaseApi')
    await scPublish({
      ...pubForm.value,
      template_id: p.value?.template_id || undefined,
    })
    ElMessage.success('已提交，运营审核通过后会出现在广场')
    pubDlg.value = false
  } catch (e) { ElMessage.error(apiErr(e, '发布失败')) }
  finally { pubBusy.value = false }
}

// 送进剪辑器：按分镜生成时间轴骨架，用户只需往槽位里填素材再导出
const toEditor = ref(false)
async function sendToEditor() {
  if (!(p.value?.storyboard_json || []).length) {
    ElMessage.warning('该工程还没有分镜，先回生成器补上'); return
  }
  toEditor.value = true
  try {
    const proj = await editorFromAdProject(id)
    ElMessage.success(`已生成时间轴骨架（${proj.duration}s），填入素材即可导出成片`)
  } catch (e) {
    ElMessage.error(apiErr(e, '生成时间轴失败'))
  } finally { toEditor.value = false }
}

function downloadSrt() {
  const shots = (p.value?.storyboard_json || []).filter(s => s.subtitle)
  if (!shots.length) { ElMessage.warning('分镜里没有字幕内容'); return }
  let t = 0
  const lines = []
  shots.forEach((s, i) => {
    const dur = Number(s.seconds) || 2
    lines.push(String(i + 1), `${srtTime(t)} --> ${srtTime(t + dur)}`, s.subtitle, '')
    t += dur
  })
  const blob = new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${p.value.project_name || 'ad'}.srt`
  a.click()
  URL.revokeObjectURL(a.href)
}

onMounted(load)
</script>

<template>
  <div class="ads-detail">
    <div v-if="loading" class="empty"><Loader :size="16" class="spin" />{{ $t(" 加载中…") }}</div>
    <template v-else-if="p">
      <div class="head">
        <el-button text @click="router.push('/console/ads/projects')"><ArrowLeft :size="16" /></el-button>
        <div class="h-icon"><Clapperboard :size="32" weight="fill" /></div>
        <template v-if="renaming">
          <el-input v-model="nameEdit" size="default" style="width:280px" @keyup.enter="rename" @blur="rename" />
        </template>
        <template v-else>
          <h2 class="h-title">{{ p.project_name }}</h2>
          <el-button text size="small" @click="renaming = true"><Pencil :size="14" /></el-button>
        </template>
        <span class="sp" />
        <el-button plain size="small" @click="openPublish">
          <Share2 :size="13" style="margin-right:4px" />{{ $t("发布到广场 ") }}</el-button>
        <el-tag effect="plain" type="info">{{ $t("AI 花费 ¥") }}{{ $t((p.cost || 0).toFixed(2)) }}</el-tag>
      </div>

      <!-- 口播脚本 -->
      <div class="panel">
        <div class="p-head">
          <h3>{{ $t("口播脚本") }}</h3>
          <div>
            <el-button size="small" plain @click="copyText(voiceover, '口播脚本')">
              <Copy :size="13" style="margin-right:4px" />{{ $t("复制 ") }}</el-button>
            <el-button size="small" type="primary" plain @click="openTts">
              <Mic :size="13" style="margin-right:4px" />{{ $t(p.audio_url ? '重新配音' : '生成配音') }}
            </el-button>
          </div>
        </div>
        <pre class="pre">{{ $t(voiceover || '（暂无）') }}</pre>
        <audio v-if="p.audio_url" :src="p.audio_url" controls style="width:100%;margin-top:10px" />
        <div v-if="p.script_json && p.script_json.selling_points" class="meta">{{ $t(" 卖点：") }}{{ (p.script_json.selling_points || []).join('｜') }}
        </div>
      </div>

      <!-- 分镜表 -->
      <div class="panel">
        <div class="p-head">
          <h3>{{ $t("分镜表（") }}{{ $t((p.storyboard_json || []).length) }}{{ $t(" 镜）") }}</h3>
          <div>
            <el-button size="small" plain @click="copyText(storyboardText, '分镜表')">
              <Copy :size="13" style="margin-right:4px" />{{ $t("复制分镜 ") }}</el-button>
            <el-button size="small" plain @click="copyText(subtitleText, '字幕文案')">
              <Copy :size="13" style="margin-right:4px" />{{ $t("复制字幕 ") }}</el-button>
            <el-button size="small" plain @click="downloadSrt">
              <Download :size="13" style="margin-right:4px" />{{ $t("下载 SRT ") }}</el-button>
            <el-button size="small" type="primary" plain :loading="toEditor" @click="sendToEditor">
              <Clapperboard :size="13" style="margin-right:4px" />{{ $t("送进剪辑器 ") }}</el-button>
            <el-button size="small" type="primary" :loading="saving" @click="saveStoryboard">
              <Save :size="13" style="margin-right:4px" />{{ $t("保存修改 ") }}</el-button>
          </div>
        </div>
        <el-table v-if="(p.storyboard_json || []).length" :data="p.storyboard_json" size="default" style="width:100%">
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
        <div v-else class="empty small">{{ $t("暂无分镜 —— 可回生成器补充") }}</div>
      </div>

      <!-- 配音音色选择 -->
      <el-dialog v-model="ttsDlg" :title="$t(&quot;生成配音&quot;)" width="440px">
        <p class="muted-p">{{ $t("按口播脚本全文合成配音，费用按字符数从钱包实时扣取。") }}</p>
        <el-select v-model="voiceId" :placeholder="$t(&quot;选择音色&quot;)" style="width:100%">
          <el-option v-for="v in voices" :key="v.voice_id" :label="v.name || v.voice_id" :value="v.voice_id" />
        </el-select>
        <p v-if="!voices.length" class="muted-p">{{ $t("还没有可用音色 —— 先到「AI 创作 · 音色库」上传样本复刻一个。") }}</p>
        <template #footer>
          <el-button @click="ttsDlg = false">{{ $t("取消") }}</el-button>
          <el-button type="primary" :loading="ttsBusy" @click="genTts">{{ $t("开始配音") }}</el-button>
        </template>
      </el-dialog>

      <!-- 成片指引 -->
      <el-alert type="info" :closable="false" show-icon class="compose-tip">
        <template #title>{{ $t("如何出成片") }}</template>
        <p style="margin:4px 0 0">
          <MonitorSmartphone :size="13" style="vertical-align:-2px" />{{ $t(" 桌面客户端「一键成片」可用本工程的分镜逐镜生成画面、配音并本地合成视频（支持自己的 Key 或代理模式）； 网页端在线合成能力上线中。现在也可以复制分镜与字幕，用任意剪辑工具完成成片。 ") }}</p>
      </el-alert>

      <!-- 发布到广场：授权必须由用户主动勾选 -->
      <el-dialog v-model="pubDlg" :title="$t(&quot;发布到作品广场&quot;)" width="480px">
        <el-form label-position="top">
          <el-form-item :label="$t(&quot;选择要公开的成片&quot;)" required>
            <el-select v-model="pubForm.render_job_id" :placeholder="$t(&quot;选择已完成的成片&quot;)" style="width:100%">
              <el-option v-for="j in myRenders" :key="j.id"
                :label="$t(`#${j.id} · ${Math.round(j.duration)}s · ${j.finished_at.slice(0, 16)}`)"
                :value="j.id" />
            </el-select>
            <p v-if="!myRenders.length" class="muted-p">{{ $t(" 还没有已完成的成片 —— 先在剪辑器里导出一条再来发布。 ") }}</p>
          </el-form-item>
          <el-form-item :label="$t(&quot;作品标题&quot;)">
            <el-input v-model="pubForm.title" maxlength="60" show-word-limit />
          </el-form-item>
          <el-form-item :label="$t(&quot;简介（可写你的店铺/产品，别人看片时能看到）&quot;)">
            <el-input v-model="pubForm.description" type="textarea" :rows="3" maxlength="300" show-word-limit />
          </el-form-item>
          <el-form-item :label="$t(&quot;署名（留空显示「匿名创作者」）&quot;)">
            <el-input v-model="pubForm.author_alias" maxlength="20" :placeholder="$t(&quot;如：城南手工棉被&quot;)" />
          </el-form-item>
          <el-checkbox v-model="pubForm.consent">{{ $t(" 我同意将这条作品公开展示在作品广场 ") }}</el-checkbox>
          <p class="muted-p">{{ $t(" 公开后所有人可观看，你的署名与简介会一并展示（等于给自己的店铺免费曝光）。 版权仍归你所有，随时可以在这里撤回下架。提交后需运营审核通过才会出现在广场。 ") }}</p>
        </el-form>
        <template #footer>
          <el-button @click="pubDlg = false">{{ $t("取消") }}</el-button>
          <el-button type="primary" :loading="pubBusy" :disabled="!pubForm.consent" @click="doPublish">{{ $t(" 提交发布 ") }}</el-button>
        </template>
      </el-dialog>

      <RechargeDialog v-model="rechargeVisible" />
    </template>
  </div>
</template>

<style scoped>
.ads-detail { max-width: 1040px; margin: 0 auto; }
.head { display: flex; align-items: center; gap: 10px; margin-bottom: 18px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  background: var(--color-category-video); color: #fff;  }
.h-title { margin: 0; font-size: var(--font-size-page-title); font-weight: 600; }
.sp { flex: 1; }
.panel { background: var(--el-bg-color); border: 1px solid var(--el-border-color-lighter);
  border-radius: 14px; padding: 20px; margin-bottom: 16px; }
.p-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.p-head h3 { margin: 0; font-size: var(--font-size-card-title); font-weight: 600; }
.pre { margin: 0; white-space: pre-wrap; font-family: inherit; font-size: var(--font-size-body); line-height: 1.8;
  background: var(--el-fill-color-light); border-radius: 8px; padding: 14px; }
.meta { margin-top: 10px; font-size: var(--font-size-meta); color: var(--el-text-color-secondary); }
.muted-p { font-size: var(--font-size-meta); color: var(--el-text-color-secondary); margin: 6px 0 10px; }
.empty { padding: 48px 0; text-align: center; color: var(--el-text-color-secondary); font-size: var(--font-size-meta); }
.empty.small { padding: 20px 0; }
.compose-tip { border-radius: 12px; }
.spin { animation: spin 1s linear infinite; vertical-align: -3px; }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
