<script setup>
import { ref, computed } from 'vue'
import { t, locale } from '../i18n/index.js'
import LanguageSwitcher from './LanguageSwitcher.vue'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { SlidersHorizontal, Info, FolderOpen, KeyRound, RefreshCw,
  Globe, ExternalLink, Mail, Copy } from '../icons/index.js'
import { open } from '@tauri-apps/plugin-dialog'
import { enable as autostartEnable, disable as autostartDisable, isEnabled as autostartIsEnabled } from '@tauri-apps/plugin-autostart'
import { getVersion } from '@tauri-apps/api/app'
import { getDownloadDir, setDownloadDir, APP_VERSION_CODE } from '../config'
import { api, resolveDownloadDir, downloadAbsoluteToFile, openExternal } from '../api'

import ModelKeysPanel from './ModelKeysPanel.vue'
import ContactCard from './ContactCard.vue'

// section：打开时定位到的分区（general | model | about），由外部（各功能页/托盘）传入。
const props = defineProps({ modelValue: Boolean, section: { type: String, default: 'general' } })
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const SITE_URL = 'https://site.example.invalid/'
// 邮箱与微信号的唯一出处是 src/contact.js（三端同一份口径），这里只引用不再各写一遍

const section = ref('general')   // general | model | about

// —— 打开时刷新各项状态 ——
function onOpen() {
  section.value = props.section || 'general'
  refreshAutoStart()
  refreshDir()
  refreshVersion()
}

// —— 开机自动启动 ——
const autoStart = ref(false)
const autoStartAvail = ref(true)
const autoStartBusy = ref(false)
async function refreshAutoStart() {
  try { autoStart.value = await autostartIsEnabled() } catch (_) { autoStartAvail.value = false }
}
async function toggleAutoStart(val) {
  autoStartBusy.value = true
  try {
    if (val) await autostartEnable(); else await autostartDisable()
    ElMessage.success(val ? '已开启开机自动启动' : '已关闭开机自动启动')
  } catch (e) {
    autoStart.value = !val
    ElMessage.error('设置失败：' + (e.message || e))
  } finally {
    autoStartBusy.value = false
  }
}

// —— 下载目录 ——
const downloadDir = ref('')
const isCustomDir = computed(() => !!getDownloadDir())
async function refreshDir() { downloadDir.value = await resolveDownloadDir() }
async function changeDir() {
  try {
    const picked = await open({ directory: true, multiple: false,
      defaultPath: downloadDir.value || undefined, title: t('选择下载目录') })
    if (picked && typeof picked === 'string') {
      setDownloadDir(picked); downloadDir.value = picked
      ElMessage.success('已更新下载目录')
    }
  } catch (e) { ElMessage.error('选择失败：' + (e.message || e)) }
}
function resetDir() {
  setDownloadDir('')
  ElMessage.success('已恢复为系统下载文件夹')
  refreshDir()
}

// —— 修改密码 ——
const pwDialog = ref(false)
const pwForm = ref({ old: '', new1: '', new2: '' })
const pwSaving = ref(false)
function openPwDialog() { pwForm.value = { old: '', new1: '', new2: '' }; pwDialog.value = true }
async function submitPassword() {
  const { old, new1, new2 } = pwForm.value
  if (!old) return ElMessage.warning('请输入原密码')
  if (new1.length < 6) return ElMessage.warning('新密码至少 6 位')
  if (new1 !== new2) return ElMessage.warning('两次输入的新密码不一致')
  pwSaving.value = true
  try {
    await api.post('/api/me/password', { old_password: old, new_password: new1 })
    ElMessage.success('密码已修改，下次登录请使用新密码')
    pwDialog.value = false
  } catch (e) {
    ElMessage.error(e.message || '修改失败')
  } finally {
    pwSaving.value = false
  }
}

// —— 关于：版本 / 检查更新 ——
const version = ref('1.0.5')
const checking = ref(false)
const updateMsg = ref('')
async function refreshVersion() {
  try { version.value = await getVersion() } catch (_) { /* 浏览器预览无 Tauri */ }
}
function detectPlatform() {
  const ua = navigator.userAgent || ''
  if (/Mac/i.test(ua)) return 'mac-M'
  return 'windows'
}
async function checkUpdate() {
  checking.value = true
  updateMsg.value = ''
  try {
    const data = await api.get('/api/app/version/check', {
      platform: detectPlatform(), version_code: APP_VERSION_CODE, channel: 'production',
    })
    if (!data || !data.has_update || !data.latest) {
      updateMsg.value = '已是最新版本'
      ElMessage.success('已是最新版本')
      return
    }
    const latest = data.latest
    const notes = latest.release_notes?.[locale.value === 'en' ? 'en' : 'zh'] || t('有新版本可用')
    if (!latest.download_url) { ElMessage.warning('发现新版本，但下载地址暂未配置'); return }
    try {
      await ElMessageBox.confirm(notes, `发现新版本 v${latest.version}`, {
        confirmButtonText: '下载更新', cancelButtonText: data.force_update ? '退出' : '稍后', type: 'info',
      })
    } catch (_) { return }
    const fn = latest.file_name || `ToolKit-${latest.version}-setup`
    const dest = await downloadAbsoluteToFile(latest.download_url, fn)
    if (dest) ElMessage.success('安装包已下载到：' + dest + '，请手动运行安装')
  } catch (e) {
    ElMessage.error('检查更新失败：' + (e.message || e))
  } finally {
    checking.value = false
  }
}

// —— 关于：官网 / 联系我们 ——
async function openSite() {
  try { await openExternal(SITE_URL) } catch (_) { window.open(SITE_URL, '_blank') }
}








</script>

<template>
  <el-dialog :model-value="visible" :title="$t(&quot;设置&quot;)" width="720px" class="settings-dialog"
    :close-on-click-modal="false" @update:model-value="visible = $event" @open="onOpen">
    <div class="sd-body">
      <!-- 左侧分区导航 -->
      <nav class="sd-nav">
        <button class="sd-nav-item" :class="{ active: section === 'general' }" @click="section = 'general'">
          <SlidersHorizontal :size="20" :weight="section === 'general' ? 'fill' : 'regular'" />{{ $t(" 通用 ") }}</button>
        <button class="sd-nav-item" :class="{ active: section === 'model' }" @click="section = 'model'">
          <KeyRound :size="20" :weight="section === 'model' ? 'fill' : 'regular'" />{{ $t(" 模型设置 ") }}</button>
        <button class="sd-nav-item" :class="{ active: section === 'about' }" @click="section = 'about'">
          <Info :size="20" :weight="section === 'about' ? 'fill' : 'regular'" />{{ $t(" 关于我们 ") }}</button>
      </nav>

      <!-- 右侧内容 -->
      <section class="sd-content">
        <!-- 通用 -->
        <template v-if="section === 'general'">
          <div class="sd-row">
            <div class="sd-info"><div class="sd-label">{{ $t('语言') }}</div><div class="sd-hint">{{ $t('首次使用按系统语言选择，之后沿用你的选择。') }}</div></div>
            <LanguageSwitcher />
          </div>
          <div class="sd-divider"></div>
          <div class="sd-row">
            <div class="sd-info">
              <div class="sd-label">{{ $t("开机自动启动") }}</div>
              <div class="sd-hint">{{ $t("登录系统后自动启动本客户端") }}</div>
            </div>
            <el-switch v-model="autoStart" :loading="autoStartBusy" :disabled="!autoStartAvail"
              @change="toggleAutoStart" />
          </div>
          <div v-if="!autoStartAvail" class="sd-warn">{{ $t("当前环境不支持（仅在打包后的桌面客户端可用）。") }}</div>

          <div class="sd-divider"></div>

          <div class="sd-row">
            <div class="sd-info">
              <div class="sd-label">{{ $t("下载目录") }}</div>
              <div class="sd-hint selectable">{{ downloadDir || $t('（系统下载文件夹）') }}</div>
            </div>
            <div class="sd-actions">
              <el-button size="small" @click="changeDir">
                <template #icon><FolderOpen :size="20" /></template>{{ $t("更改 ") }}</el-button>
              <el-button v-if="isCustomDir" size="small" text @click="resetDir">{{ $t("恢复默认") }}</el-button>
            </div>
          </div>

          <div class="sd-divider"></div>

          <div class="sd-row">
            <div class="sd-info">
              <div class="sd-label">{{ $t("修改密码") }}</div>
              <div class="sd-hint">{{ $t("修改当前账号的登录密码") }}</div>
            </div>
            <el-button size="small" @click="openPwDialog">
              <template #icon><KeyRound :size="20" /></template>{{ $t("修改 ") }}</el-button>
          </div>
        </template>

        <!-- 模型设置：各功能页统一在此配置自带 Key（本地加密） -->
        <template v-else-if="section === 'model'">
          <ModelKeysPanel />
        </template>

        <!-- 关于我们 -->
        <template v-else>
          <div class="sd-row">
            <div class="sd-info">
              <div class="sd-label">{{ $t("当前版本") }}</div>
              <div class="sd-hint">{{ $t("Toolkit工具平台 v") }}{{ version }}<span v-if="updateMsg"> · {{ $t(updateMsg) }}</span></div>
            </div>
            <el-button size="small" type="primary" :loading="checking" @click="checkUpdate">
              <template #icon><RefreshCw :size="20" /></template>{{ $t("检查更新 ") }}</el-button>
          </div>

          <div class="sd-divider"></div>

          <div class="sd-row">
            <div class="sd-info">
              <div class="sd-label"><Globe :size="20" class="il" />{{ $t(" 官网") }}</div>
              <div class="sd-hint selectable">{{ SITE_URL }}</div>
            </div>
            <el-button size="small" @click="openSite">
              <template #icon><ExternalLink :size="20" /></template>{{ $t("访问 ") }}</el-button>
          </div>












          <div class="sd-divider"></div>

          <!-- 客服微信：首页底部那张卡的紧凑版，设置里也能随时扫码找到人 -->
          <ContactCard compact />
        </template>
      </section>
    </div>

    <!-- 修改密码子弹窗 -->
    <el-dialog v-model="pwDialog" :title="$t(&quot;修改密码&quot;)" width="400px" append-to-body :close-on-click-modal="false">
      <div class="pw-form">
        <div class="pw-field">
          <label>{{ $t("原密码") }}</label>
          <el-input v-model="pwForm.old" type="password" show-password autocomplete="current-password" :placeholder="$t(&quot;请输入原密码&quot;)" />
        </div>
        <div class="pw-field">
          <label>{{ $t("新密码") }}</label>
          <el-input v-model="pwForm.new1" type="password" show-password autocomplete="new-password" :placeholder="$t(&quot;至少 6 位&quot;)" />
        </div>
        <div class="pw-field">
          <label>{{ $t("确认新密码") }}</label>
          <el-input v-model="pwForm.new2" type="password" show-password autocomplete="new-password"
            :placeholder="$t(&quot;再次输入新密码&quot;)" @keyup.enter="submitPassword" />
        </div>
      </div>
      <template #footer>
        <el-button @click="pwDialog = false">{{ $t("取消") }}</el-button>
        <el-button type="primary" :loading="pwSaving" @click="submitPassword">{{ $t("确认修改") }}</el-button>
      </template>
    </el-dialog>
  </el-dialog>
</template>

<style scoped>
.sd-body { display: flex; gap: 0; min-height: 340px; margin: calc(-1 * var(--space-md)) 0; }
.sd-nav { width: 160px; flex-shrink: 0; display: flex; flex-direction: column; gap: 2px;
  padding-right: var(--space-md); border-right: 1px solid var(--color-border-primary); }
.sd-nav-item { display: flex; align-items: center; gap: 8px; width: 100%; text-align: left;
  padding: 10px 12px; border: none; background: transparent; cursor: pointer; border-radius: var(--radius-m);
  font-size: var(--font-menu); color: var(--color-text-secondary);  font-weight: 500;}
.sd-nav-item svg { color:var(--color-nav-icon); flex:none; }
.sd-nav-item.active svg { color:var(--color-selected-text); }
.sd-nav-item:hover { background: var(--color-list-hover); }
.sd-nav-item.active { background: var(--color-selected-bg); color: var(--color-selected-text); font-weight: 600; }

.sd-content { flex: 1; min-width: 0; padding-left: var(--space-xl); }
.sd-row { display: flex; align-items: center; justify-content: space-between; gap: var(--space-lg); padding: var(--space-sm) 0; }
.sd-info { min-width: 0; }
.sd-label { font-size: var(--font-label); font-weight: 600; color: var(--color-text-primary); display: flex; align-items: center; gap: 6px; }
.sd-label .il { color: var(--color-text-brand); }
.sd-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 4px; word-break: break-all; }
.sd-hint b { color: var(--color-text-secondary); }
.sd-actions { display: flex; align-items: center; gap: var(--space-xs); flex-shrink: 0; }
.sd-warn { font-size: var(--font-meta); color: var(--color-warning-normal, #af7b0b); margin-top: 4px; }
.sd-divider { height: 1px; background: var(--color-border-primary); margin: var(--space-xs) 0; }

.pw-form { display: flex; flex-direction: column; gap: var(--space-md); }
.pw-field label { display: block; font-size: var(--font-label); font-weight:600; color: var(--color-text-primary); margin-bottom: 6px; }
</style>
