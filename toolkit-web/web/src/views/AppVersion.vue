<script setup>
import { t, locale } from '../i18n/index.js'

import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Upload } from '../icons/index.js'
import api, { apiErr } from '../api'
import { APP_VERSION_PLATFORMS, DESKTOP_DOWNLOADS } from '../desktopDownloads'

// 安装包上传（存到挂载目录 {WXV_DIR}/xiats/{win|mac}/，另存去版本号固定名副本；返回 download_url/stable_url/大小/sha256）
const uploading = ref(false)
const stableUrl = ref('')
const uploadUrl = '/api/admin/app-versions/upload-local'
const uploadHeaders = computed(() => ({ Authorization: 'Bearer ' + (localStorage.getItem('tk') || '') }))
function beforeUpload(file) {
  uploading.value = true
  return true
}
function onUploadSuccess(resp) {
  uploading.value = false
  if (resp && resp.download_url) {
    form.download_url = resp.download_url
    form.file_name = resp.file_name || form.file_name
    form.file_size = resp.file_size || form.file_size
    form.sha256 = resp.sha256 || form.sha256
    stableUrl.value = resp.stable_url || ''
    ElMessage.success(t("已上传到服务器") + (resp.stable_url ? t("（含固定下载地址）") : ''))
  } else {
    ElMessage.error(t("上传返回异常"))
  }
}
async function copyStable() {
  try {
    await navigator.clipboard.writeText(stableUrl.value)
    ElMessage.success(t("固定下载地址已复制"))
  } catch (_) {
    ElMessage.warning(t("复制失败，请手动选择复制"))
  }
}
function onUploadError(err) {
  uploading.value = false
  let msg = t("上传失败")
  try { msg = JSON.parse(err.message).detail || msg } catch (_) { /* keep default */ }
  ElMessage.error(msg)
}

// value 必须与后端 _platform_dir / _STABLE_BASENAME 里的键一致，也与各端
// 客户端上报给 /api/app/version/check 的 platform 一致（移动端见 core/platform.dart）。
const PLATFORMS = APP_VERSION_PLATFORMS
const platLabel = (v) => t(PLATFORMS.find((p) => p.value === v)?.label || v)

const CHANNELS = [
  { value: 'production', label: '正式版 production' },
  { value: 'beta', label: '测试版 beta' },
]

const rows = ref([])
const loading = ref(false)
const filterPlatform = ref('')

// 展示顺序完全交给服务端（按更新时间倒序）。这里原来还按平台分组、把「当前版本」在组内置顶，
// 结果是同一平台的包散落在好几段里，找刚发的版本得先定位平台段 —— 直接按时间倒排更好找。
// 只看某个平台用上面的平台筛选。

const dialog = ref(false)
const editingId = ref(null)
const saving = ref(false)
const form = reactive({
  platform: 'windows', channel: 'production',
  version: '', version_code: null,
  download_url: '', file_name: '', file_size: 0, sha256: '',
  notes_zh: '', notes_en: '', release_notes: {},
  force_update: false, is_active: true,
})

async function load() {
  loading.value = true
  try {
    const params = filterPlatform.value ? { platform: filterPlatform.value } : {}
    rows.value = (await api.get('/api/admin/app-versions', { params })).data.rows || []
  } catch (e) {
    ElMessage.error(apiErr(e))
  } finally {
    loading.value = false
  }
}

function prettySize(n) {
  if (!n) return '—'
  const mb = n / 1024 / 1024
  return mb >= 1 ? mb.toFixed(1) + ' MB' : (n / 1024).toFixed(0) + ' KB'
}

async function fillNext() {
  try {
    const d = (await api.get('/api/admin/app-versions/next', {
      params: { platform: form.platform, channel: form.channel || 'production' },
    })).data
    form.version_code = d.version_code
    form.version = d.version
  } catch (_) { /* ignore */ }
}

async function openCreate() {
  editingId.value = null
  stableUrl.value = ''
  Object.assign(form, {
    platform: 'windows', channel: 'production', version: '', version_code: null,
    download_url: '', file_name: '', file_size: 0, sha256: '',
    notes_zh: '', notes_en: '', release_notes: {},
    force_update: false, is_active: true,
  })
  dialog.value = true
  await fillNext()
}

function openEdit(row) {
  editingId.value = row.id
  stableUrl.value = ''
  const n = row.release_notes || {}
  Object.assign(form, {
    platform: row.platform, channel: row.channel, version: row.version, version_code: row.version_code,
    download_url: row.download_url, file_name: row.file_name, file_size: row.file_size, sha256: row.sha256,
    notes_zh: n.zh || '', notes_en: n.en || '', release_notes: { ...n },
    force_update: row.force_update, is_active: row.is_active,
  })
  dialog.value = true
}

async function save() {
  if (!form.download_url.trim()) {
    ElMessage.warning(t("请填写下载地址 download_url（上传安装包后自动填入，也可手动填直链）"))
    return
  }
  saving.value = true
  const body = {
    platform: form.platform, channel: form.channel || 'production',
    version: form.version, version_code: form.version_code,
    download_url: form.download_url.trim(), file_name: form.file_name.trim(),
    file_size: Number(form.file_size) || 0, sha256: form.sha256.trim(),
    release_notes: { ...form.release_notes, zh: form.notes_zh, en: form.notes_en },
    force_update: form.force_update, is_active: form.is_active,
  }
  try {
    const resp = editingId.value
      ? await api.put('/api/admin/app-versions/' + editingId.value, body)
      : await api.post('/api/admin/app-versions', body)
    notifyStable(resp, t("已保存"))
    dialog.value = false
    load()
  } catch (e) {
    ElMessage.error(apiErr(e))
  } finally {
    saving.value = false
  }
}

// 上架时服务端会把该版本的包复制成官网的固定名副本（仅 mac）。这一步失败**不会**让接口
// 报错——版本照常上架，只是官网固定下载地址还停在上一版。必须显式提示，否则管理员只看到
// 「已保存」，而官网发的还是旧包，没人会发现。
function notifyStable(resp, okText) {
  const warn = resp && resp.stable_warning
  if (warn) ElMessage({ type: 'warning', message: warn, duration: 8000, showClose: true })
  else ElMessage.success(okText)
}

async function activate(row) {
  try {
    const resp = await api.post('/api/admin/app-versions/' + row.id + '/activate')
    notifyStable(resp, t("已设为当前版本"))
    load()
  } catch (e) {
    ElMessage.error(apiErr(e))
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(t("确认删除 {p0} v{p1}（#{p2}）？", { p0: platLabel(row.platform), p1: row.version, p2: row.version_code }), t("删除版本"), {
      type: 'warning', confirmButtonText: t("删除"), cancelButtonText: t("取消"),
    })
  } catch (_) { return }
  try {
    await api.delete('/api/admin/app-versions/' + row.id)
    ElMessage.success(t("已删除"))
    load()
  } catch (e) {
    ElMessage.error(apiErr(e))
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="head">
      <h2> {{ $t('应用管理') }} </h2>
      <div class="sub"> {{ $t('桌面客户端各平台的发布版本与安装包；安装包直传挂载目录，客户端「检查更新」读取当前激活版本') }} </div>
    </div>

    <div class="bar">
      <el-select v-model="filterPlatform" :placeholder="$t('全部平台')" clearable style="width: 180px" @change="load">
        <el-option v-for="p in PLATFORMS" :key="p.value" :label="$t(p.label)" :value="p.value" />
      </el-select>
      <el-button type="primary" @click="openCreate"> {{ $t('新建版本') }} </el-button>
      <el-button @click="load"> {{ $t('刷新') }} </el-button>
    </div>

    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column :label="$t('平台')" width="150">
        <template #default="{ row }">{{ platLabel(row.platform) }}</template>
      </el-table-column>
      <el-table-column prop="version" :label="$t('版本号')" width="110" />
      <el-table-column prop="version_code" label="versionCode" width="120" align="right" />
      <el-table-column prop="channel" :label="$t('通道')" width="110" />
      <el-table-column :label="$t('安装包')" min-width="200" show-overflow-tooltip>
        <template #default="{ row }">
          <a :href="row.download_url" target="_blank" class="dl-link">{{ row.file_name || row.download_url }}</a>
        </template>
      </el-table-column>
      <el-table-column :label="$t('大小')" width="90" align="right">
        <template #default="{ row }">{{ prettySize(row.file_size) }}</template>
      </el-table-column>
      <el-table-column :label="$t('状态')" width="130">
        <template #default="{ row }">
          <el-tag v-if="row.is_active" type="success" effect="light" size="small"> {{ $t('当前版本') }} </el-tag>
          <el-tag v-if="row.force_update" type="danger" effect="light" size="small" style="margin-left:4px"> {{ $t('强更') }} </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t('更新时间')" width="160">
        <template #default="{ row }">{{ (row.gmt_modified || '').slice(0, 19) }}</template>
      </el-table-column>
      <el-table-column :label="$t('操作')" width="190" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="openEdit(row)"> {{ $t('编辑') }} </el-button>
          <el-button v-if="!row.is_active" size="small" type="primary" @click="activate(row)"> {{ $t('激活') }} </el-button>
          <el-button size="small" type="danger" plain @click="remove(row)"> {{ $t('删除') }} </el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-if="!loading && !rows.length" :description="$t('暂无版本')" />

    <el-dialog v-model="dialog" :title="editingId ? $t('编辑版本') : $t('新建版本')" width="640px">
      <el-form label-position="top">
        <div class="grid2">
          <el-form-item :label="$t('平台')">
            <el-select v-model="form.platform" style="width:100%" @change="!editingId && fillNext()">
              <el-option v-for="p in PLATFORMS" :key="p.value" :label="$t(p.label)" :value="p.value" />
            </el-select>
          </el-form-item>
          <el-form-item :label="$t('通道 channel')">
            <el-select v-model="form.channel" style="width:100%" @change="!editingId && fillNext()">
              <el-option v-for="c in CHANNELS" :key="c.value" :label="$t(c.label)" :value="c.value" />
            </el-select>
          </el-form-item>
          <el-form-item :label="$t('版本号 version')">
            <el-input v-model="form.version" :placeholder="$t('如 0.5.2')" />
          </el-form-item>
          <el-form-item :label="$t('versionCode（越大越新）')">
            <el-input v-model.number="form.version_code" type="number" />
          </el-form-item>
        </div>

        <el-form-item :label="$t('安装包（保存到服务器 xiats/{win|mac}/，按上方平台归类，自动回填下载地址）')">
          <el-upload :action="uploadUrl" :headers="uploadHeaders" name="file"
            :data="{ platform: form.platform }"
            :show-file-list="false" :before-upload="beforeUpload"
            :on-success="onUploadSuccess" :on-error="onUploadError">
            <el-button :loading="uploading" type="primary" plain>
              <template #icon><Upload :size="15" /></template> {{ $t('选择安装包上传') }} </el-button>
          </el-upload>
          <span v-if="form.download_url" class="up-ok"> {{ $t('已上传：') }} {{ form.file_name }}（{{ prettySize(form.file_size) }}）</span>
        </el-form-item>
        <el-form-item :label="$t('下载地址 download_url（带版本，上传后自动填入，也可手动改）')">
          <el-input v-model="form.download_url" :placeholder="DESKTOP_DOWNLOADS[0]?.url || ''" />
        </el-form-item>
        <el-form-item v-if="stableUrl" :label="$t('固定下载地址（去版本号，对外推广用；上传时自动生成，不入库）')">
          <el-input v-model="stableUrl" readonly>
            <template #append>
              <el-button @click="copyStable"> {{ $t('复制') }} </el-button>
            </template>
          </el-input>
        </el-form-item>
        <div class="grid3">
          <el-form-item :label="$t('文件名')">
            <el-input v-model="form.file_name" placeholder="setup.exe" />
          </el-form-item>
          <el-form-item :label="$t('文件大小（字节，选填）')">
            <el-input v-model.number="form.file_size" type="number" />
          </el-form-item>
          <el-form-item :label="$t('SHA256（选填）')">
            <el-input v-model="form.sha256" />
          </el-form-item>
        </div>

        <el-form-item :label="$t('中文更新说明')">
          <el-input v-model="form.notes_zh" type="textarea" :rows="3" :placeholder="$t('本次更新内容（展示给用户）')" />
        </el-form-item>
        <el-form-item :label="$t('英文更新说明')">
          <el-input v-model="form.notes_en" type="textarea" :rows="3" :placeholder="$t('本次更新内容（展示给用户）')" />
        </el-form-item>

        <div class="switches">
          <span><el-switch v-model="form.force_update" /> {{ $t('强制更新') }} </span>
          <span><el-switch v-model="form.is_active" /> {{ $t('设为当前版本（激活；同平台+通道只一条）') }} </span>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false"> {{ $t('取消') }} </el-button>
        <el-button type="primary" :loading="saving" @click="save"> {{ $t('保存') }} </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.head { margin-bottom: 16px; }
.head h2 { margin: 0; font-size: var(--font-size-page-title); color: var(--color-text-primary); }
.head .sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin-top: 4px; }
.bar { display: flex; gap: 12px; align-items: center; margin-bottom: 16px; }
.dl-link { color: var(--color-info-normal); }
.up-ok { margin-left: 12px; font-size: var(--font-size-meta); color: var(--color-success-normal); }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0 16px; }
.grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 0 16px; }
.switches { display: flex; flex-direction: column; gap: 10px; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.switches span { display: inline-flex; align-items: center; gap: 8px; }
</style>
