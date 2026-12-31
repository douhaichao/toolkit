<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { open } from '@tauri-apps/plugin-dialog'
import { invoke } from '@tauri-apps/api/core'
import { FolderOpen } from '../../icons/index.js'
import { useAppStore } from '../stores/app.js'
import { useBrowserRuntimeStore } from '../stores/browserRuntime.js'
import { resetLocalApi } from '../api/client.js'

const app = useAppStore()
const browserRuntime = useBrowserRuntimeStore()
const source = ref('')
const sourceClosed = ref(false)
const report = ref(null)
const busy = ref(false)
const error = ref('')
let mounted = true
onBeforeUnmount(() => { mounted = false })
watch(source, () => { report.value = null; error.value = ''; sourceClosed.value = false })

async function selectDirectory() {
  try {
    const selected = await open({ directory: true, multiple: false, title: uiText("选择旧评论工具的数据目录") })
    if (selected) source.value = selected
  } catch (failure) { error.value = failure?.message ?? String(failure) }
}

async function runImport(commit = false) {
  if (busy.value || !sourceClosed.value || !source.value.trim()) return
  if (commit && (!report.value?.fingerprint || report.value.alreadyImported || report.value.imported)) return
  busy.value = true
  error.value = ''
  browserRuntime.stopPolling()
  try {
    await app.ensureSidecar()
    if (!mounted) return
    resetLocalApi()
    const result = await invoke(commit ? 'engagement_import_commit' : 'engagement_import_scan', {
      source: source.value.trim(), sourceClosed: sourceClosed.value,
      ...(commit ? { fingerprint: report.value.fingerprint } : {}),
    })
    if (mounted) report.value = result
  } catch (failure) {
    if (mounted) { error.value = failure?.message ?? String(failure); report.value = null }
  } finally {
    if (mounted) {
      // The import broker stopped the service. Reconnect to the same verified account only.
      try { await app.ensureSidecar(); if (mounted) { browserRuntime.startPolling(); await browserRuntime.load() } }
      catch { error.value ||= '互动服务未恢复连接，请重新进入互动工作台。' }
      busy.value = false
    }
  }
}
</script>

<template>
  <article class="import-card" aria-labelledby="import-title">
    <h2 id="import-title">{{ $t("导入旧评论工具数据") }}</h2>
    <p>{{ $t("将旧工具的账号、历史任务和操作日志迁入当前 Toolkit 账户。仅允许导入空工作区，原数据保留。") }}</p>
    <el-form label-position="top" @submit.prevent="runImport(false)">
      <el-form-item :label="$t(&quot;旧数据目录&quot;)">
        <div class="directory-row">
          <el-input v-model="source" :disabled="busy" :placeholder="$t(&quot;选择包含 toolkit-comment.sqlite3 的文件夹&quot;)" :aria-label="$t(&quot;旧数据目录&quot;)" />
          <el-button :disabled="busy" @click="selectDirectory"><FolderOpen :size="20" />{{ $t("选择目录") }}</el-button>
        </div>
      </el-form-item>
      <p class="directory-hint">{{ $t("Windows 安装版通常位于本地应用数据下的 com.xiats.toolkit.comment；手动启动版本请选择实际使用的 TOOLKIT_COMMENT_DATA_DIR。") }}</p>
      <el-checkbox v-model="sourceClosed" :disabled="busy">{{ $t("我已关闭旧评论工具及其打开的浏览器") }}</el-checkbox>
      <el-alert v-if="error" type="error" :closable="false" show-icon :title="$t(error)" />
      <div v-if="report" class="import-preview" role="status">
        <h3>{{ report.imported || report.alreadyImported ? $t("数据已导入") : $t("导入预览") }}</h3>
        <dl>
          <div><dt>{{ $t("账号") }}</dt><dd>{{ report.counts.accounts }}</dd></div>
          <div><dt>{{ $t("内容目标") }}</dt><dd>{{ report.counts.targets }}</dd></div>
          <div><dt>{{ $t("任务批次") }}</dt><dd>{{ report.counts.task_batches }}</dd></div>
          <div><dt>{{ $t("历史任务") }}</dt><dd>{{ report.counts.tasks }}</dd></div>
          <div><dt>{{ $t("操作日志") }}</dt><dd>{{ report.counts.operation_logs }}</dd></div>
          <div><dt>{{ $t("可重新加密的凭据") }}</dt><dd>{{ report.credentialsReadable }}</dd></div>
          <div><dt>{{ $t("需重新配置的凭据") }}</dt><dd>{{ report.credentialsUnreadable }}</dd></div>
          <div><dt>{{ $t("可复制的浏览器资料") }}</dt><dd>{{ report.profilesAvailable }}</dd></div>
        </dl>
        <p>{{ $t("所有迁入账号均需重新核对登录身份后启用。进行中的任务标记为结果未知，待执行任务取消；不会自动评论、点赞、收藏或关注。") }}</p>
        <p v-if="report.credentialsUnreadable">{{ $t("部分旧凭据无法解密，将保留账号信息并要求重新登录。若使用 CYOK 评论模型，请在设置中重新填写你自己的 DeepSeek Key；平台模式不需要本地 Key。") }}</p>
      </div>
      <div class="import-actions">
        <el-button :type="report && !report.imported && !report.alreadyImported ? 'default' : 'primary'" :loading="busy" :disabled="!sourceClosed || !source.trim()" @click="runImport(false)">{{ $t("扫描并预览") }}</el-button>
        <el-button v-if="report && !report.imported && !report.alreadyImported" type="primary" :loading="busy" :disabled="!sourceClosed" @click="runImport(true)">{{ $t("确认导入以上数据") }}</el-button>
      </div>
    </el-form>
  </article>
</template>

<style scoped>
.import-card { padding: 24px; background: #fff; border: 1px solid var(--color-border-primary); border-radius: 16px; }
h2 { margin: 0 0 8px; font-size: var(--font-card-title); color: var(--color-text-primary); }
p { line-height: 1.6; color: var(--color-text-secondary); margin: 8px 0 16px; }
.directory-row { display: flex; gap: 8px; width: 100%; }
.directory-hint { font-size: var(--font-meta); overflow-wrap: anywhere; }
.import-preview { margin: 16px 0; padding: 16px; background: var(--color-info-bg); border-radius: 12px; }
.import-preview h3 { margin: 0 0 12px; font-size:var(--font-card-title); font-weight:600; }
dl { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 24px; margin: 0; }
dl div { display: flex; justify-content: space-between; gap: 16px; }
dt { color: var(--color-text-secondary); } dd { margin: 0; font-weight: 600; }
.import-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
@media (max-width: 768px) { .directory-row { flex-wrap: wrap; } dl { grid-template-columns: 1fr; } }
</style>
