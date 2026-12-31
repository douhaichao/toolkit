<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Crown, ArrowRight, Download, FileText, MessageCircle, Copy, Image as ImageIcon } from '../icons/index.js'
import ToolkitIcon from '../components/ToolkitIcon.vue'
import api from '../api'
import { useUser } from '../store'
import RecentProjects from '../creation/RecentProjects.vue'
import { creationClient } from '../creationClient'
import { creationEnabled } from '../creation/features.mjs'
import { navigation, workspaceIntro } from '../shared/navigation.mjs'
import { platformLogoFor } from '../platformLogos'
import { visiblePlatformTools } from '../visiblePlatformTools'

const router = useRouter()
const store = useUser()
const tools = ref([])
const displayedTools = computed(() => visiblePlatformTools(tools.value, store.userLevel))
const loadFailed = ref(false)
const loading = ref(true)
const icons = { projects: 'Folders', materials: 'download', insights: 'video-insights', human: 'digital-human', ai: 'image', publish: 'publish', engagement: 'engagement' }
const colors = { projects: 'purple', materials: 'green', insights: 'blue', human: 'purple', ai: 'rose', publish: 'amber', engagement: 'indigo' }
const workflow = navigation('web').filter(item => item.id !== 'home').map(item => ({ ...item, icon: icons[item.id], color: colors[item.id] }))
const canDownload = computed(() => store.canDownload)
const platName = t => (t.name || '').replace(/(一键下载|下载|导出)$/, '').trim() || t.name
const dlHint = t => t.price_label || (t.billing_mode === 'subscription' ? 'SVIP' : `¥${t.price}/次`)
function goDownload(t) { router.push({ path: '/console/download', query: { p: t.id } }) }
function goTranscribe(t) { router.push({ path: '/console/transcribe', query: { p: t.id } }) }
const WECHAT_ID = ''

async function copyWechat() {
  try { await navigator.clipboard.writeText(WECHAT_ID); ElMessage.success('已复制微信号 ' + WECHAT_ID) }
  catch { ElMessage.warning('复制失败，请手动添加微信号 ' + WECHAT_ID) }
}
onMounted(async () => {
   try { tools.value = ((await api.get('/api/tools')).data.tools || []).filter(item => item.id !== 'video-download') }
  catch { loadFailed.value = true }
  finally { loading.value = false }
})
</script>

<template>
  <div class="home-page">
    <header class="workspace-heading"><h1>{{ $t("工作台") }}</h1><span>{{ $t("从素材开始，完成你的下一份作品") }}</span></header>
    <section class="creative-hero" aria-labelledby="creative-title">
      <span class="vivid-badge">{{ $t(workspaceIntro.title) }}</span>
      <h2 id="creative-title">{{ $t("今天想创作什么？") }}</h2>
      <p>{{ $t(workspaceIntro.description) }}</p>
      <div class="hero-note">{{ $t("网页完成理解与创作，桌面客户端执行批量采集、发布与互动。") }}</div>
      <nav class="quick-start" :aria-label="$t(&quot;创作工具快捷入口&quot;)">
        <router-link v-for="item in workflow" :key="item.id" :to="item.path" class="quick-item">
          <span class="vtile" :class="'vt-' + item.color"><ToolkitIcon :name="item.icon" :size="32" weight="fill" /></span>
          <span>{{ $t(item.label) }}</span>
          <small>{{ $t(item.environment === 'desktop' ? '桌面执行' : '网页可用') }}</small>
        </router-link>
      </nav>
    </section>

    <RecentProjects :enabled="creationEnabled" :client="creationClient" :owner-id="store.me?.id" :scope-key="creationClient.outputs.scopeKey" @open="id => router.push(id ? `/console/projects/${id}` : '/console/projects')" />

    <section class="workflow-section">
      <div class="section-heading"><h2>{{ $t("选择你的工作流程") }}</h2><span>{{ $t("按当前素材与目标进入") }}</span></div>
      <div class="workflow">
        <router-link v-for="item in workflow" :key="item.path" :to="item.path" class="workflow-card vivid-card">
          <div class="workflow-card-head"><span class="module-group">{{ $t(item.group) }}</span><span v-if="item.environment === 'desktop'" class="environment">{{ $t("桌面客户端") }}</span></div>
          <h3>{{ $t(item.label) }} <ArrowRight :size="20" /></h3>
          <p>{{ $t(item.description) }}</p>
          <small>{{ $t(item.scope) }}</small>
        </router-link>
      </div>
    </section>

    <section class="tools-section">
      <div class="section-heading"><h2>{{ $t("常用素材与创作工具") }}</h2><router-link to="/console/materials">{{ $t("查看素材入口 ") }}<ArrowRight :size="16" /></router-link></div>
      <el-alert v-if="loadFailed" type="warning" :title="$t(&quot;平台工具暂时未能加载，请刷新页面重试。上方工作流程仍可使用。&quot;)" :closable="false" show-icon />
      <el-skeleton v-else-if="loading" :rows="3" animated />
      <div v-else class="tool-grid">
        <article v-for="t in displayedTools" :key="t.id" class="tool vivid-card">
          <div class="tool-heading"><span v-if="platformLogoFor(t.id)" class="tool-symbol platform-symbol"><img :src="platformLogoFor(t.id)" alt="" /></span><h3>{{ $t(platName(t)) }}</h3></div>
          <p>{{ $t(canDownload ? '下载无水印视频，或直接提取口播文案' : '粘贴分享链接，直接提取口播文案') }}</p>
          <div class="entries">
            <button v-if="canDownload" type="button" class="entry" @click="goDownload(t)"><Download :size="20" /><span>{{ $t("下载") }}<small>{{ $t(dlHint(t)) }}</small></span></button>
            <button type="button" class="entry" @click="goTranscribe(t)"><FileText :size="20" /><span>{{ $t("文本解析") }}<small>{{ $t("免费") }}</small></span></button>
          </div>
        </article>
        <article class="tool vivid-card">
          <div class="tool-heading"><span class="tool-symbol image-symbol"><ImageIcon :size="24" /></span><h3>{{ $t("AI 图像与视频") }}</h3></div>
          <p>{{ $t("图生图、图生视频与视频画质增强") }}</p>
          <router-link to="/console/ai" class="entry ai-entry"><ImageIcon :size="20" /><span>{{ $t("进入 AI 创作") }}<small>{{ $t("代理计费") }}</small></span><ArrowRight :size="18" /></router-link>
        </article>
      </div>
    </section>

    <section class="platform-overview" :aria-label="$t(&quot;面向的内容平台&quot;)"><h3>{{ $t("面向这些内容平台") }}</h3><div class="platform-chips"><span v-for="name in workspaceIntro.platforms" :key="name"><img v-if="platformLogoFor(name)" :src="platformLogoFor(name)" alt="" />{{ $t(name) }}</span></div><p>{{ $t(workspaceIntro.platformNote) }}</p><small>{{ $t("快手标志图片来源：快手网站（kuaishou.com）") }}</small></section>

    <section v-if="canDownload" class="membership-note">
      <Crown :size="24" /><div><strong>{{ $t("全平台 VIP") }}</strong><p>{{ $t("支持已开放平台的视频下载与桌面客户端工作流程，具体权益以当前版本为准。") }}</p></div>
      <button type="button" @click="store.openPlan()">{{ $t("查看会员权益 ") }}<ArrowRight :size="18" /></button>
    </section>

  </div>
</template>

<style scoped>
.home-page { max-width: 1440px; margin: 0 auto; }
.workspace-heading { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 24px; }
.workspace-heading h1 { margin: 0; font-size: var(--font-size-section-title); font-weight: 700; }
.workspace-heading > span { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.creative-hero { padding: 40px 24px 28px; border-radius: var(--radius-hero); background: var(--grad-page); text-align: center; }
.creative-hero h2 { margin: 16px 0 10px; font-size: var(--font-size-display); font-weight: 700; letter-spacing: 0; }
.creative-hero > p { margin: 0; font-size: var(--font-size-body); }
.hero-note { margin-top: 8px; color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.quick-start { display: grid; grid-template-columns: repeat(auto-fit, minmax(100px, 1fr)); gap: 12px; max-width: 1000px; margin: 32px auto 0; }
.quick-item { display: flex; flex-direction: column; align-items: center; gap: 10px; padding: 8px 4px; border-radius: 14px; color: var(--color-text-primary); font-size: var(--font-size-label); font-weight: 600; text-decoration: none; }
.quick-item:hover { background: rgba(255,255,255,.65); }
.quick-item .vtile { transition: transform .16s; }
.quick-item:hover .vtile { transform: translateY(-2px); }
.quick-item small { font-size: var(--font-size-meta); font-weight: 400; color: var(--color-text-tertiary); }
.workflow-section, .tools-section { margin-top: 36px; }
.section-heading { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; margin-bottom: 20px; }
.section-heading h2 { margin: 0; font-size: var(--font-size-section-title); font-weight: 700; }
.section-heading > span, .section-heading > a { display: inline-flex; align-items: center; gap: 6px; font-size: var(--font-size-meta); text-decoration: none; color: var(--color-text-tertiary); }
.section-heading > a:hover { color: var(--color-text-brand); }
.workflow { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 16px; }
.workflow-card { padding: 24px; text-decoration: none; color: var(--color-text-primary); }
.workflow-card-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.environment { border-radius: 6px; padding: 2px 7px; color: var(--color-selected-text); background: var(--color-selected-bg); }
.workflow-card h3 { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin: 14px 0 10px; font-size: var(--font-size-card-title); font-weight: 600; }
.workflow-card h3 svg { flex: none; color: var(--color-text-tertiary); }
.workflow-card p { margin: 0 0 18px; font-size: var(--font-size-body); color: var(--color-text-secondary); line-height: 1.7; }
.workflow-card > small { display: block; border-top: 1px solid var(--color-border-secondary); padding-top: 14px; color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.tool-grid { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,240px),1fr)); gap: 16px; }
.tool { padding: 24px; display: flex; flex-direction: column; }
.tool-heading { display: flex; align-items: center; gap: 12px; }
.tool-heading h3 { margin: 0; font-size: var(--font-size-card-title); }
.tool-symbol { width: 56px; height: 56px; display: grid; place-items: center; flex: none; border-radius: 50%; color: #00858c; background: #e7f8f8; }
.tool-symbol.platform-symbol { background: transparent; }
.tool-symbol img { width: 56px; height: 56px; object-fit: contain; }
.image-symbol { color: #ba257c; background: #fff0f8; }
.tool > p { font-size: var(--font-size-body); color: var(--color-text-secondary); margin: 14px 0 20px; }
.entries { margin-top: auto; display: flex; gap: 8px; }
.entry { display: flex; align-items: center; justify-content: center; gap: 8px; flex: 1; min-height: 54px; padding: 8px 10px; border: 1px solid var(--color-border-secondary); border-radius: var(--radius-m); color: var(--color-text-primary); background: #fff; font-size: var(--font-size-label); cursor: pointer; text-decoration: none; }
.entry:hover { background: var(--color-nav-bg); border-color: #b8d1f5; }
.entry > span { display: flex; flex-direction: column; align-items: flex-start; font-weight: 600; }
.entry small { color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-weight: 400; }
.ai-entry { margin-top: auto; flex: none; }
.ai-entry > svg:last-child { margin-left: auto; }
.platform-overview { margin-top: 32px; padding: 24px 0; border-bottom: 1px solid var(--color-border-secondary); }
.platform-overview h3 { margin: 0 0 14px; font-size: var(--font-size-card-title); }
.platform-chips { display: flex; flex-wrap: wrap; gap: 8px; }
.platform-chips span { display: inline-flex; align-items: center; gap: 7px; padding: 5px 12px; border-radius: 8px; background: var(--color-fill-primary); font-size: var(--font-size-label); }
.platform-chips img { width: 20px; height: 20px; object-fit: contain; }
.platform-overview p { margin: 12px 0 0; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.platform-overview small { display: block; margin-top: 6px; font-size: 12px; color: var(--color-text-tertiary); }
.membership-note { display: flex; align-items: center; gap: 16px; padding: 20px 24px; margin-top: 24px; background: var(--color-nav-bg); border-radius: var(--radius-lg); }
.membership-note > svg { flex: none; color: var(--color-text-brand); }
.membership-note > div { flex: 1; }
.membership-note strong { font-weight: 600; color: var(--color-text-primary); }
.membership-note p { margin: 4px 0 0; font-size: var(--font-size-meta); }
.membership-note button, .contact button { display: inline-flex; align-items: center; gap: 6px; min-height: 40px; border: 1px solid var(--color-border-secondary); background: white; border-radius: var(--radius-m); padding: 8px 12px; color: var(--color-text-brand); font-size: var(--font-size-label); cursor: pointer; }
.contact { display: flex; gap: 20px; align-items: center; margin-top: 24px; padding: 24px 0; }
.qr { width: 88px; height: 88px; flex: none; border: 1px solid var(--color-border-secondary); border-radius: 12px; }
.contact h3 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: var(--font-size-card-title); }
.contact p { margin: 6px 0; font-size: var(--font-size-meta); }
.contact-actions { display: flex; gap: 12px; align-items: center; font-size: var(--font-size-label); }
.contact-actions b { margin-left: 8px; font-weight: 600; }
@media(max-width:1100px) { .quick-start { grid-template-columns: repeat(3,minmax(0,1fr)); } .workflow { grid-template-columns: repeat(2,minmax(0,1fr)); } }
@media(max-width:640px) { .workspace-heading > span { display: none; } .creative-hero { padding: 28px 16px 20px; } .quick-start { gap: 16px 8px; } .quick-item { font-size: var(--font-size-label); } .workflow { grid-template-columns: 1fr; } .membership-note { flex-wrap: wrap; } .contact { align-items: flex-start; } }
@media(max-width:480px) { .quick-start { grid-template-columns: repeat(2,minmax(0,1fr)); } }
</style>
