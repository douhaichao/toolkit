<script setup>
import { t as uiText } from '../../i18n/index.js'

import { computed, onBeforeUnmount, onMounted } from 'vue'
import {
  BadgeCheck,
  CircleAlert,
  Download,
  MonitorCog,
  ShieldAlert,
  Wrench,
  X,
} from '../../icons/index.js'

import { RUNTIME_STATE_LABELS, useBrowserRuntimeStore } from '../stores/browserRuntime.js'
import DeepSeekSettings from '../components/DeepSeekSettings.vue'
import ImportCommentData from '../components/ImportCommentData.vue'

const runtime = useBrowserRuntimeStore()

const STATE_META = {
  ready: { type: 'success', icon: BadgeCheck },
  downloading: { type: 'info', icon: Download },
  not_installed: { type: 'info', icon: MonitorCog },
  verification_failed: { type: 'danger', icon: CircleAlert },
  platform_mismatch: { type: 'warning', icon: ShieldAlert },
}

const meta = computed(() => STATE_META[runtime.state] ?? STATE_META.not_installed)

const explanation = computed(() => {
  switch (runtime.state) {
    case 'ready':
      return uiText("浏览器运行时已就绪，平台操作可以正常执行。")
    case 'downloading':
      return uiText("正在下载浏览器运行时。下载期间请保持应用打开。")
    case 'not_installed':
      return uiText("首次使用需要下载浏览器运行时（约 430 MB）。下载完成前无法执行平台操作。")
    case 'verification_failed':
      return uiText("浏览器运行时与版本清单不一致，可能已被改动。修复前不会执行任何真实平台操作。")
    case 'platform_mismatch':
      return uiText("版本清单记录的系统与当前系统不一致，需要为当前系统重新下载。")
    default:
      return ''
  }
})

onMounted(() => { runtime.startPolling(); runtime.load() })
onBeforeUnmount(() => runtime.stopPolling())
</script>

<template>
  <section class="settings-view">
    <header class="settings-view__header">
      <h1>{{ $t("互动设置") }}</h1>
      <p>{{ $t("配置本地浏览器环境与评论模型调用方式；平台模式由服务端处理，CYOK Key 只保存在本机。") }}</p>
    </header>

    <article class="settings-view__card">
      <div class="settings-view__card-head">
        <div>
          <h2>{{ $t("浏览器运行时") }}</h2>
          <p>{{ $t("平台登录与互动都通过这个浏览器执行，采用首次启动下载。") }}</p>
        </div>
        <el-tag :type="meta.type" size="small">
          <component :is="meta.icon" :size="20" :stroke-width="1.33" aria-hidden="true" />
          {{ $t(RUNTIME_STATE_LABELS[runtime.state] ?? runtime.state) }}
        </el-tag>
      </div>

      <p class="settings-view__explain">{{ $t(explanation) }}</p>

      <div v-if="runtime.progress.running" class="settings-view__progress">
        <el-progress :percentage="runtime.progress.percent" :stroke-width="8" />
        <p class="settings-view__progress-text">{{ $t(runtime.progress.message) }}</p>
      </div>

      <p
        v-else-if="runtime.progress.cancelled"
        class="settings-view__note is-warning"
        role="status"
      >
        {{ $t("已取消下载。浏览器运行时仍未安装，平台操作不可用。") }}
      </p>

      <p
        v-else-if="runtime.progress.failed"
        class="settings-view__note is-error"
        role="alert"
      >
        {{ $t(runtime.progress.message) }}
      </p>

      <ul v-if="runtime.issues.length" class="settings-view__issues" :aria-label="$t(&quot;运行时问题&quot;)">
        <li v-for="issue in runtime.issues" :key="issue">
          <CircleAlert :size="20" :stroke-width="1.33" aria-hidden="true" />
          {{ $t(issue) }}
        </li>
      </ul>

      <dl v-if="runtime.manifest.pinned" class="settings-view__facts">
        <div>
          <dt>{{ $t("浏览器版本") }}</dt>
          <dd>{{ runtime.manifest.browserRevision || '—' }}</dd>
        </div>
        <div>
          <dt>{{ $t("系统") }}</dt>
          <dd>{{ runtime.manifest.platformKey || runtime.platformKey }}</dd>
        </div>
        <div>
          <dt>{{ $t("校验记录时间") }}</dt>
          <dd>{{ runtime.manifest.pinnedAt || '—' }}</dd>
        </div>
      </dl>

      <p v-if="runtime.error" class="settings-view__note is-error" role="alert">
        {{ $t(runtime.error) }}
      </p>

      <div class="settings-view__actions">
        <el-button
          v-if="runtime.canDownload"
          type="primary"
          :loading="runtime.loading"
          @click="runtime.download()"
        >
          <Download :size="20" :stroke-width="1.33" aria-hidden="true" />
          <span>{{ $t("下载浏览器运行时") }}</span>
        </el-button>

        <el-button v-if="runtime.progress.running" @click="runtime.cancel()">
          <X :size="20" :stroke-width="1.33" aria-hidden="true" />
          <span>{{ $t("取消下载") }}</span>
        </el-button>

        <el-button v-if="runtime.canRepair" type="primary" @click="runtime.repair()">
          <Wrench :size="20" :stroke-width="1.33" aria-hidden="true" />
          <span>{{ $t("修复运行时") }}</span>
        </el-button>

        <el-button v-if="!runtime.progress.running" text @click="runtime.load()">
          {{ $t("重新校验") }}
        </el-button>
      </div>
    </article>

    <DeepSeekSettings />
    <ImportCommentData />
  </section>
</template>

<style scoped>
.settings-view { display: grid; gap: var(--space-lg); max-width: 880px; }
.settings-view__header h1 { margin: 0 0 var(--space-xs); color: var(--color-text-primary); font-size: var(--font-page-title); font-weight: 700; }
.settings-view__header p { margin: 0; color: var(--color-text-tertiary); }
.settings-view__card { padding: var(--space-xl); border-radius: var(--radius-lg); background: var(--color-fill-white); box-shadow: var(--shadow-bottom); display: grid; gap: var(--space-md); }
.settings-view__card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-lg); }
.settings-view__card-head h2 { margin: 0 0 var(--space-xs); color: var(--color-text-primary); font-size:var(--font-card-title); font-weight: 600; }
.settings-view__card-head p { margin: 0; color: var(--color-text-tertiary); font-size: var(--font-meta); }
.settings-view__explain { margin: 0; color: var(--color-text-secondary); }
.settings-view__progress { display: grid; gap: var(--space-xs); }
.settings-view__progress-text { margin: 0; color: var(--color-text-tertiary); font-size: var(--font-meta); }
.settings-view__issues { display: grid; gap: var(--space-xs); margin: 0; padding: var(--space-md); list-style: none; border-radius: var(--radius-m); background: var(--color-error-bg); color: var(--color-error-normal); }
.settings-view__issues li { display: flex; align-items: center; gap: var(--space-sm); }
.settings-view__facts { display: flex; flex-wrap: wrap; gap: var(--space-xl); margin: 0; }
.settings-view__facts dt { color: var(--color-text-tertiary); font-size: var(--font-meta); }
.settings-view__facts dd { margin: 2px 0 0; color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.settings-view__note { margin: 0; padding: var(--space-sm) var(--space-md); border-radius: var(--radius-m); }
.settings-view__note.is-error { background: var(--color-error-bg); color: var(--color-error-normal); }
.settings-view__note.is-warning { background: var(--color-warning-bg); color: var(--color-warning-normal); }
.settings-view__actions { display: flex; flex-wrap: wrap; gap: var(--space-sm); }
</style>
