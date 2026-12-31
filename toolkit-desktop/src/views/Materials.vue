<script setup>
import { computed } from 'vue'
import { DownloadCloud, ArrowRight, ScanText } from '../icons/index.js'
import Download from './Download.vue'
import { useUser } from '../store'
import { DL_WORKBENCH_ENABLED } from '../config'
import { materialAccess } from '../../../shared/navigation.mjs'
const user = useUser()
const access = computed(() => materialAccess('desktop', {canDownload:user.canDownload,batchEnabled:DL_WORKBENCH_ENABLED}))
</script>
<template>
  <div class="materials">
    <header><span class="vivid-badge">{{ $t("素材") }}</span><h2>{{ $t("视频下载与转文本") }}</h2><p>{{ $t("选择要做的事，或在下方粘贴链接直接下载。") }}</p></header>
    <nav class="quick-actions" :aria-label="$t(&quot;视频处理快捷入口&quot;)">
      <router-link v-if="access.batch" class="quick-action batch-action" to="/dl">
        <span class="quick-icon"><DownloadCloud :size="24" weight="fill" /></span>
        <span class="quick-copy"><strong>{{ $t("按平台批量采集与转文本") }}</strong><small>{{ $t("进入平台工作台，批量下载后在本机提取口播文案") }}</small></span>
        <ArrowRight :size="20" class="quick-arrow" aria-hidden="true" />
      </router-link>
      <div v-else class="quick-action batch-action unavailable">
        <span class="quick-icon"><DownloadCloud :size="24" weight="fill" /></span>
        <span class="quick-copy"><strong>{{ $t("按平台批量采集与转文本") }}</strong><small>{{ DL_WORKBENCH_ENABLED ? $t("开通 VIP 后可使用平台批量采集") : $t("此版本不提供本地批量采集服务") }}</small></span>
        <el-button v-if="DL_WORKBENCH_ENABLED" @click="user.openSubscribe('plans')">{{ $t("查看下载权益") }}</el-button>
      </div>
      <router-link class="quick-action insights-action" to="/video-insights">
        <span class="quick-icon"><ScanText :size="24" weight="fill" /></span>
        <span class="quick-copy"><strong>{{ $t("视频理解与提示词") }}</strong><small>{{ $t("分析内容结构、提取对白或反推提示词") }}</small></span>
        <ArrowRight :size="20" class="quick-arrow" aria-hidden="true" />
      </router-link>
    </nav>
    <section class="link-area" :aria-label="$t(&quot;粘贴链接直接下载&quot;)"><Download embedded /></section>
  </div>
</template>
<style scoped>
.materials { padding: 24px; }
h2 { margin: 12px 0 8px; font-size: var(--font-page-title); line-height: var(--line-page-title); font-weight: 700; }
header p { margin: 0 0 20px; color: var(--color-text-secondary); line-height: 1.6; }
.quick-actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-bottom: 20px; }
.quick-action { display: flex; align-items: center; gap: 14px; min-height: 92px; padding: 16px 18px; border: 1px solid var(--color-border-primary); border-radius: 16px; background: var(--color-fill-white); color: var(--color-text-primary); text-decoration: none; transition: border-color .16s, box-shadow .16s, transform .16s; }
a.quick-action:hover { border-color: var(--brand-blue); box-shadow: 0 8px 24px rgba(37, 99, 235, .1); transform: translateY(-2px); }
a.quick-action:focus-visible { outline: 3px solid var(--brand-blue); outline-offset: 3px; }
.quick-icon { display: inline-flex; align-items: center; justify-content: center; width: 48px; height: 48px; flex: none; border-radius: 14px; }
.batch-action .quick-icon { color: #008f99; background: #e4f8f7; }
.insights-action .quick-icon { color: var(--brand-blue); background: #edf2ff; }
.quick-copy { display: grid; gap: 4px; min-width: 0; }
.quick-copy strong { font-size: var(--font-card-title); line-height: 1.3; }
.quick-copy small { color: var(--color-text-secondary); font-size: var(--font-meta); line-height: 1.45; }
.quick-arrow { flex: none; margin-left: auto; color: var(--brand-blue); }
.unavailable { background: var(--color-fill-primary); }
.unavailable .quick-copy { flex: 1; }
.link-area { padding: 24px; border: 1px solid var(--color-border-secondary); border-radius: 16px; background: var(--color-fill-white); }
@media (max-width: 900px) { .quick-actions { grid-template-columns: 1fr; } }
@media (max-width: 560px) { .materials { padding: 16px; } .quick-action { padding: 12px; } .link-area { padding: 16px; } }
</style>
