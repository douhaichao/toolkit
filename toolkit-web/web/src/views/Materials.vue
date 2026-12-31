<script setup>
// 「视频下载与转文本」入口页：链接下载、文本解析、桌面端批量采集三个入口。
// 链接解析表单在 /console/download 与 /console/transcribe 两个工作台页里，这里只做导航汇总。
import { DownloadCloud, ArrowRight, ListChecks, ScanText, Link2 } from '../icons/index.js'
</script>
<template>
 <div class="materials">
  <header><span class="vivid-badge">{{ $t("素材") }}</span><h1>{{ $t("视频下载与转文本") }}</h1><p>{{ $t("从分享链接开始，保存视频素材或提取口播文案。") }}</p></header>
  <div class="choices">
   <router-link to="/console/download" class="vivid-card vc-green entry">
    <span class="vtile vt-green"><DownloadCloud :size="32" weight="fill" /></span>
    <div class="entry-body">
      <h3>{{ $t("链接下载") }}</h3>
      <p>{{ $t("粘贴分享链接，自动识别平台，可混合多平台批量下载 mp4。") }}</p>
      <span class="entry-go">{{ $t("打开 ") }}<ArrowRight :size="16" /></span>
    </div>
   </router-link>
   <router-link to="/console/transcribe" class="vivid-card vc-indigo entry">
    <span class="vtile vt-blue"><ScanText :size="32" weight="fill" /></span>
    <div class="entry-body">
      <h3>{{ $t("文本解析") }}</h3>
      <p>{{ $t("上传自己的视频或粘贴链接，由大模型提取口播文案，可复制使用。") }}</p>
      <span class="entry-go">{{ $t("打开 ") }}<ArrowRight :size="16" /></span>
    </div>
   </router-link>
   <router-link to="/console/dl" class="vivid-card vc-blue entry">
    <span class="vtile vt-indigo"><Link2 :size="32" weight="fill" /></span>
    <div class="entry-body">
      <h3>{{ $t("按平台批量采集 ") }}<em class="entry-badge">{{ $t("桌面端") }}</em></h3>
      <p>{{ $t("查看各平台能力与安装说明，使用客户端保存素材到本机。") }}</p>
      <span class="entry-go">{{ $t("查看平台与安装说明 ") }}<ArrowRight :size="16" /></span>
    </div>
   </router-link>
   <router-link to="/console/tasks" class="vivid-card vc-purple entry">
    <span class="vtile vt-purple"><ListChecks :size="32" weight="fill" /></span>
    <div class="entry-body">
      <h3>{{ $t("文案与采集任务") }}</h3>
      <p>{{ $t("查看采集结果和历史任务进度。") }}</p>
      <span class="entry-go">{{ $t("查看任务 ") }}<ArrowRight :size="16" /></span>
    </div>
   </router-link>
  </div>
 </div>
</template>
<style scoped>
.materials { max-width: 1280px; margin: 0 auto; }
h1 { margin: 12px 0 8px; font-size: 32px; font-weight: 700; color: var(--color-text-primary); }
p { color: var(--color-text-secondary); line-height: 1.7; }
.choices { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); gap: 16px; margin: 24px 0; }
.entry { display: flex; gap: 14px; padding: 22px; text-decoration: none; color: inherit; }
.entry:hover { border-color: var(--color-card-hover-border, #c5b4ec); }
.entry-body { min-width: 0; }
.entry-body h3 { margin: 2px 0 6px; font-size: var(--font-size-card-title); font-weight: 600; color: var(--color-text-primary); display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.entry-body p { margin: 0 0 10px; font-size: var(--font-size-meta); }
.entry-badge { font-style: normal; font-size: var(--font-size-meta); font-weight: 600; line-height: 1; padding: 3px 8px;
  border-radius: var(--radius-pill); background: rgba(199, 210, 254, .12); color: var(--color-text-brand); border: 1px solid rgba(199, 210, 254, .3); }
.entry-go { display: inline-flex; align-items: center; gap: 6px; min-height: 44px; color: var(--color-text-brand); font-weight: 600; font-size: var(--font-size-body); }
@media (max-width: 540px) { h1 { font-size: 28px; } }
</style>
