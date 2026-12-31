<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { RefreshCw, Download, Copy, FileText } from '../icons/index.js'
import api, { apiErr } from '../api'
import { useUser } from '../store'
import { useIsMobile } from '../useMobile'

const store = useUser()
const isMobile = useIsMobile()
const ttlHours = computed(() => (store.config && store.config.result_ttl_hours) || 24)
// 合规：能下载→可「提取视频」；未开通下载→只「提取文本」
const canDownload = computed(() => store.canDownload)

const TOOLS = [
  { id: 'xhs', name: '小红书' },
  { id: 'douyin', name: '抖音' },
  { id: 'bilibili', name: 'B站' },
  { id: 'kuaishou', name: '快手' },
]
// 专属工具仅从个人中心进入，不在通用任务页创建或再次下载。
const createTools = computed(() => TOOLS)
const STATUS = {
  pending: { text: '排队中', type: 'info' },
  running: { text: '处理中', type: 'warning' },
  success: { text: '已完成', type: 'success' },
  failed: { text: '失败', type: 'danger' },
}

const mode = ref('video')                 // 用户所选（仅对可下载用户有效）
const effMode = computed(() => (canDownload.value ? mode.value : 'text'))
const tool = ref('douyin')
const url = ref('')
const creating = ref(false)
const videoRows = ref([])   // 提取视频（采集任务 CollectTask）
const rows = computed(() => videoRows.value.filter((row) => row.tool !== 'video-download'))
const textRows = ref([])    // 提取文本（链接直提 RewriteJob）
let timer = null
watch(tool, (value) => {
  if (!TOOLS.some(item => item.id === value)) { tool.value = 'douyin'; url.value = '' }
})

async function loadVideo() {
  if (!canDownload.value) return
  try { videoRows.value = (await api.get('/api/tasks')).data.rows || [] } catch (e) {}
}
async function loadText() {
  try { textRows.value = ((await api.get('/api/video-rewrite/link-jobs')).data.rows || []).filter(row => row.platform !== 'video-download' && row.tool !== 'video-download') } catch (e) {}
}
function load() { loadVideo(); loadText() }
function hasActive() {
  const act = (arr) => arr.some((r) => r.status === 'pending' || r.status === 'running')
  return act(rows.value) || act(textRows.value)
}

async function submit() {
  if (!TOOLS.some(item => item.id === tool.value)) { ElMessage.warning('该平台暂不可用'); return }
  if (!url.value) { ElMessage.warning('请粘贴分享链接'); return }
  creating.value = true
  try {
    if (effMode.value === 'text') {
      await api.post('/api/video-rewrite/transcribe-link', { url: url.value, platform: tool.value })
      url.value = ''
      ElMessage.success('已提交，正在后台提取文本')
      loadText()
    } else {
      await api.post('/api/tasks', { url: url.value }, { params: { tool: tool.value } })
      url.value = ''
      ElMessage.success('任务已提交，正在后台采集')
      loadVideo()
    }
  } catch (e) {
    const st = e.response && e.response.status
    ElMessage.error(apiErr(e, st === 503 ? '服务器未启用提取文本' : '提交失败'))
  } finally { creating.value = false }
}

function dl(row) {
  // 优先归档后的 OSS 公网直链；未配公网域名时回落到 app 的 token 下载接口
  if (row.archived_url) return row.archived_url
  const t = encodeURIComponent(localStorage.getItem('tk') || '')
  return `/api/tasks/${row.id}/download?token=${t}`
}
function toolName(id) { return (TOOLS.find((t) => t.id === id) || {}).name || id }
function fmt(s) { return (s || '').slice(0, 19).replace('T', ' ') }
async function copyText(row) {
  try { await navigator.clipboard.writeText(row.transcript || ''); ElMessage.success('文案已复制') }
  catch (e) { ElMessage.warning('复制失败，请手动选择') }
}
function viewText(row) {
  ElMessageBox.alert(row.transcript || '（未识别到文本）', '提取的文案',
    { confirmButtonText: '关闭', customClass: 'text-view-box' })
}

onMounted(() => { load(); timer = setInterval(() => { if (hasActive()) load() }, 3000) })
onUnmounted(() => timer && clearInterval(timer))
</script>

<template>
  <div>
    <h2 class="page-title">{{ $t(canDownload ? '采集任务' : '提取文本任务') }}</h2>
    <p v-if="canDownload" class="sub">{{ $t(" 提交分享链接后在后台处理：") }}<b>{{ $t("提取视频") }}</b>{{ $t("导出可下载 mp4，") }}<b>{{ $t("提取文本") }}</b>{{ $t("把口播转成可复制的文案；支持批量排队与历史查询。 ") }}</p>
    <p v-else class="sub">{{ $t(" 提交分享链接后在后台把视频口播转成可复制的文案；支持批量排队与历史查询。 ") }}</p>

    <el-card class="panel">
      <div class="form">
        <!-- 模式切换：仅可下载用户可选「提取视频」；未开通下载固定「提取文本」 -->
        <el-radio-group v-if="canDownload" v-model="mode">
          <el-radio-button value="video">{{ $t("提取视频") }}</el-radio-button>
          <el-radio-button value="text">{{ $t("提取文本") }}</el-radio-button>
        </el-radio-group>
        <el-select v-model="tool" style="width:120px">
          <el-option v-for="t in createTools" :key="t.id" :label="t.name" :value="t.id" />
        </el-select>
        <el-input v-model="url" :placeholder="$t(&quot;粘贴分享链接（含短链的整段文案亦可）&quot;)" clearable @keyup.enter="submit" />
        <el-button type="primary" :loading="creating" @click="submit">
          {{ $t(effMode === 'text' ? '提取文本' : '提交采集') }}
        </el-button>
      </div>
      <p v-if="effMode === 'text'" class="form-tip">
        <FileText :size="13" />{{ $t(" 提取文本只输出文案、不下载视频；识别在服务器完成，时长较长的视频需多等一会。 ") }}</p>
    </el-card>

    <el-alert v-if="effMode === 'video'" type="warning" :closable="false" show-icon class="ttl-alert">{{ $t(" 采集完成的视频有效期 ") }}{{ $t(ttlHours) }}{{ $t(" 小时，过期后将自动删除，请及时下载保存。 ") }}</el-alert>

    <!-- ============ 提取视频：采集任务记录 ============ -->
    <el-card v-if="effMode === 'video'" class="panel" style="margin-top:16px">
      <template #header><b>{{ $t("提取视频记录") }}</b>
        <el-button size="small" style="float:right" @click="loadVideo"><RefreshCw :size="14" />{{ $t(" 刷新") }}</el-button>
      </template>
      <el-table v-if="!isMobile" :data="rows" stripe>
        <el-table-column :label="$t(&quot;平台&quot;)" width="90"><template #default="{ row }">{{ $t(toolName(row.tool)) }}</template></el-table-column>
        <el-table-column :label="$t(&quot;内容&quot;)" min-width="200">
          <template #default="{ row }">
            <span v-if="row.title">{{ row.title }}</span>
            <span v-else class="muted">{{ $t(row.url.slice(0, 40)) }}…</span>
            <div v-if="row.nickname" class="muted sm">{{ row.nickname }}</div>
            <div v-if="row.status === 'failed'" class="err sm">{{ $t(row.error) }}</div>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;状态&quot;)" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="(STATUS[row.status] || {}).type">{{ (STATUS[row.status] || {}).text || row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;提交时间&quot;)" width="170">
          <template #default="{ row }">{{ $t(fmt(row.created_at)) }}</template>
        </el-table-column>
        <el-table-column :label="$t(&quot;操作&quot;)" width="120">
          <template #default="{ row }">
            <el-button v-if="row.status === 'success'" size="small" type="success" tag="a"
              :href="dl(row)" :download="row.filename || true"><Download :size="14" />{{ $t(" 下载") }}</el-button>
          </template>
        </el-table-column>
        <template #empty><div class="empty">{{ $t("还没有提取视频任务") }}</div></template>
      </el-table>

      <div v-else class="cards">
        <div v-if="!rows.length" class="empty">{{ $t("还没有提取视频任务") }}</div>
        <div v-for="row in rows" :key="row.id" class="tcard">
          <div class="tc-top">
            <span class="tc-tool">{{ $t(toolName(row.tool)) }}</span>
            <el-tag size="small" :type="(STATUS[row.status] || {}).type">{{ (STATUS[row.status] || {}).text || row.status }}</el-tag>
          </div>
          <div class="tc-title">
            <span v-if="row.title">{{ row.title }}</span>
            <span v-else class="muted">{{ $t(row.url.slice(0, 40)) }}…</span>
          </div>
          <div v-if="row.status === 'failed'" class="err sm">{{ $t(row.error) }}</div>
          <div class="tc-foot">
            <span class="muted sm">{{ $t(fmt(row.created_at)) }}</span>
            <el-button v-if="row.status === 'success'" size="small" type="success" tag="a"
              :href="dl(row)" :download="row.filename || true"><Download :size="14" />{{ $t(" 下载") }}</el-button>
          </div>
        </div>
      </div>
    </el-card>

    <!-- ============ 提取文本：链接直提记录 ============ -->
    <el-card v-else class="panel" style="margin-top:16px">
      <template #header><b>{{ $t("提取文本记录") }}</b>
        <el-button size="small" style="float:right" @click="loadText"><RefreshCw :size="14" />{{ $t(" 刷新") }}</el-button>
      </template>
      <el-table v-if="!isMobile" :data="textRows" stripe>
        <el-table-column :label="$t(&quot;来源链接&quot;)" min-width="220">
          <template #default="{ row }">
            <span class="muted mono">{{ $t((row.source_url || '').slice(0, 48)) }}<span v-if="(row.source_url||'').length>48">…</span></span>
            <div v-if="row.status === 'success' && row.transcript" class="excerpt">{{ row.transcript.slice(0, 60) }}…</div>
            <div v-if="row.status === 'failed'" class="err sm">{{ $t(row.error) }}</div>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;状态&quot;)" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="(STATUS[row.status] || {}).type">{{ (STATUS[row.status] || {}).text || row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;提交时间&quot;)" width="170">
          <template #default="{ row }">{{ $t(fmt(row.created_at)) }}</template>
        </el-table-column>
        <el-table-column :label="$t(&quot;操作&quot;)" width="170">
          <template #default="{ row }">
            <template v-if="row.status === 'success' && row.transcript">
              <el-button size="small" @click="viewText(row)">{{ $t("查看") }}</el-button>
              <el-button size="small" type="primary" plain @click="copyText(row)"><Copy :size="13" />{{ $t(" 复制") }}</el-button>
            </template>
          </template>
        </el-table-column>
        <template #empty><div class="empty">{{ $t("还没有提取文本任务") }}</div></template>
      </el-table>

      <div v-else class="cards">
        <div v-if="!textRows.length" class="empty">{{ $t("还没有提取文本任务") }}</div>
        <div v-for="row in textRows" :key="row.id" class="tcard">
          <div class="tc-top">
            <span class="tc-tool mono">{{ $t((row.source_url || '').slice(0, 28)) }}…</span>
            <el-tag size="small" :type="(STATUS[row.status] || {}).type">{{ (STATUS[row.status] || {}).text || row.status }}</el-tag>
          </div>
          <div v-if="row.status === 'success' && row.transcript" class="tc-title">{{ row.transcript.slice(0, 80) }}…</div>
          <div v-if="row.status === 'failed'" class="err sm">{{ $t(row.error) }}</div>
          <div class="tc-foot">
            <span class="muted sm">{{ $t(fmt(row.created_at)) }}</span>
            <el-button v-if="row.status === 'success' && row.transcript" size="small" type="primary" plain
              @click="copyText(row)"><Copy :size="13" />{{ $t(" 复制文案") }}</el-button>
          </div>
        </div>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.page-title { margin: 0 0 4px; }
.sub { margin: 0 0 16px; color: var(--color-text-tertiary); font-size: var(--font-size-body); line-height: 1.6; }
.sub b { color: var(--color-text-secondary); font-weight: 600; }
.panel { max-width: 900px; }
.ttl-alert { max-width: 900px; margin-top: 16px; }
.form { display: flex; gap: 12px; flex-wrap: wrap; }
.form-tip { display: flex; align-items: center; gap: 6px; margin: 10px 0 0; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
@media (max-width: 768px) {
  .form { flex-direction: column; align-items: stretch; }
  .form :deep(.el-select) { width: 100% !important; }
  .form :deep(.el-radio-group) { display: flex; }
  .form :deep(.el-radio-button) { flex: 1; }
  .form :deep(.el-radio-button__inner) { width: 100%; }
}
.muted { color: var(--color-text-tertiary); }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: var(--font-size-meta); }
.excerpt { color: var(--color-text-secondary); font-size: var(--font-size-meta); line-height: 1.6; margin-top: 4px; }
.sm { font-size: var(--font-size-meta); }
.err { color: var(--color-error-normal, #B53333); }
.empty { text-align: center; color: var(--color-text-tertiary); padding: 20px 0; }
.cards { display: flex; flex-direction: column; }
.tcard { padding: 14px 0; border-bottom: 1px solid var(--color-border-primary); }
.tcard:last-child { border-bottom: none; }
.tc-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; }
.tc-tool { font-weight: 600; color: var(--color-text-primary); font-size: var(--font-size-body); word-break: break-all; }
.tc-title { color: var(--color-text-secondary); font-size: var(--font-size-body); line-height: 1.5; word-break: break-word; }
.tc-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 10px; }
</style>
