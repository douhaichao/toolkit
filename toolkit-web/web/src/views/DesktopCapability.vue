<script setup>
import ContactSupport from '../components/ContactSupport.vue'
import { computed } from 'vue'
import { Monitor, Download, ArrowRight } from '../icons/index.js'
import { DESKTOP_DL_WORKBENCH_DOWNLOADS as downloads } from '../desktopDownloads'
import { useUser } from '../store'
const props = defineProps({kind:{type:String,required:true}})
const store = useUser()
const isEngagement = computed(() => props.kind === 'engagement')
const title = computed(() => isEngagement.value ? '多平台账号互动' : '多平台内容发布')
const steps = computed(() => isEngagement.value ? [
 '在客户端侧栏打开「多平台账号互动」，检查本地服务状态与当前开放的平台动作。',
 '添加互动账号，选择内容链接与账号，填写评论或逐账号生成 AI 候选。',
 '填写或编辑各账号评论，点击一次「立即执行」即可提交，在任务中心和操作日志查看结果。',
] : [
 '在客户端侧栏打开「多平台内容发布」，选择抖音或小红书。',
 '连接发布账号，选择本机视频并填写作品信息。',
 '检查平台、账号与作品内容后确认发布，在客户端查看执行结果。',
])
</script>
<template>
 <article class="guide">
  <header class="vivid-card vc-indigo">
   <span class="vivid-badge"><Monitor :size="14" /> {{ $t(isEngagement ? 'Windows 桌面客户端' : '桌面客户端功能') }}</span>
   <h2>{{ $t(title) }}</h2>
   <p>{{ $t(isEngagement ? '集中管理平台账号，为每个账号准备评论，一键提交并追踪执行结果。点赞、收藏、关注按平台能力提供，具体支持情况以客户端为准。' : '使用本机视频与平台登录环境，在客户端完成作品发布。') }}</p>
   <p>{{ $t("此网页提供操作说明。账号、浏览器会话与任务在桌面端运行，当前不能从网页远程执行或查看本地任务。") }}</p>
   <p v-if="isEngagement">{{ $t("今日头条、小红书、抖音、快手、哔哩哔哩均开放评论。需要有效 VIP 及包含「多平台账号互动」的 Windows 客户端。") }}</p>
   <p v-if="isEngagement">{{ $t("每个平台默认 1 个账号；每次支付 10 元，可为每个平台各增加 1 个永久账号名额，支持叠加。大量账号可添加客服微信  咨询。") }}</p>
   <p v-if="isEngagement">{{ $t("任务中心每页 10 条、最多 3 页，按新到旧展示最近 30 条，超出部分仅不显示，历史数据保留。") }}</p>
  </header>
  <section>
   <h3>{{ $t("开始使用") }}</h3>
   <ol><li>{{ $t(isEngagement ? '安装包含多平台账号互动的 Windows 客户端，并使用同一个 Toolkit 账户登录。' : '安装适合你电脑的最新版客户端，并使用同一个 Toolkit 账户登录。') }}</li><li v-for="step in steps" :key="step">{{ $t(step) }}</li></ol>
   <div v-if="!isEngagement" class="downloads"><a v-for="d in downloads" :key="d.key" :href="d.url" download><Download :size="16" /> {{ $t(d.label || d.name || d.key) }}</a></div>
   <el-button type="primary" @click="store.openDesktopLogin()">{{ $t("登录桌面客户端 ") }}<ArrowRight :size="16" /></el-button>
  </section>
  <el-alert :closable="false" type="info" show-icon :title="$t(isEngagement ? '以客户端能力矩阵为准：支持登录不代表支持全部互动动作。请在每次执行前核对账号与内容。' : '可用平台与发布方式以客户端页面为准。安装后手动打开「多平台内容发布」，网页不会自动提交作品。')" />
  <ContactSupport v-if="isEngagement" />
 </article>
</template>
<style scoped>
.guide { max-width: 1000px; margin: 0 auto; } header, section { padding: 24px; border-radius: 16px; margin-bottom: 24px; } section { background: var(--color-fill-white); border: 1px solid var(--color-border-secondary); } h2 { margin: 16px 0; } p, li { line-height: 1.8; color: var(--color-text-secondary); } li { margin: 12px 0; } .downloads { display: flex; flex-wrap: wrap; gap: 12px; margin: 24px 0; } .downloads a { display: inline-flex; align-items: center; gap: 8px; padding: 12px 16px; border: 1px solid var(--color-border-secondary); border-radius: 8px; text-decoration:none; color: var(--brand-blue,#2563eb); } .vivid-badge { gap: 8px; } ol { padding-left: 24px; }
</style>
