<script setup>
import { locale as displayLocale } from '../../i18n/index.js'
import { createLocaleRequestGuard } from '../../i18n/metadata-request.mjs'
import { watch as watchDisplayLocale, onBeforeUnmount as disposeDisplayMetadata } from 'vue'
const displayMetadata = createLocaleRequestGuard(() => displayLocale.value)
disposeDisplayMetadata(() => displayMetadata.dispose())

import { t as uiText } from '../../i18n/index.js'

import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { Users, MessageSquareText, ListChecks, Settings } from '../../icons/index.js'
import { api } from '../api/client.js'
import { useAppStore } from '../stores/app.js'
import { PLATFORM_LABELS } from '../stores/accounts.js'

const app = useAppStore()
const loading = ref(false)
const error = ref('')
const platforms = ref([])
const actions = [{ value: 'comment', label: '评论' }, { value: 'like', label: '点赞' }, { value: 'favorite', label: '收藏' }, { value: 'follow', label: '关注' }]
const shortcuts = [
  { path: 'accounts', label: '管理账号', description: '本人扫码登录，检查账号与凭据状态。', icon: Users },
  { path: 'interaction', label: '执行互动', description: '解析目标，选择动作与账号，一键提交执行。', icon: MessageSquareText },
  { path: 'tasks', label: '查看任务', description: '查看执行进度，处理需要人工核对的结果。', icon: ListChecks },
  { path: 'settings', label: '配置互动环境', description: '下载浏览器运行时，选择平台或 CYOK 评论模型。', icon: Settings },
]
async function load() {
  const request = displayMetadata.begin()
  loading.value = true
  error.value = ''
  try {
    const payload = await api.get('/api/platforms')
    if (!request.isCurrent()) return
    if (!Array.isArray(payload?.platforms)) throw new Error(uiText("平台能力响应不完整，请重试"))
    platforms.value = payload.platforms
  } catch (cause) {
    if (!request.isCurrent()) return
    platforms.value = []
    error.value = cause?.message || uiText("无法读取平台能力")
  } finally { if (request.isCurrent()) loading.value = false }
}
function enabled(platform, action) { return platform.actions?.some(item => item.value === action && item.enabled === true) === true }
function reason(platform, action) { return platform.actions?.find(item => item.value === action)?.reason || platform.reason || uiText("当前平台暂不支持此动作") }
watchDisplayLocale(displayLocale, load)
onMounted(load)
</script>

<template>
  <section class="engagement-overview" :aria-label="$t(&quot;互动总览&quot;)">
    <div class="overview-shortcuts">
      <RouterLink v-for="item in shortcuts" :key="item.path" :to="`/engagement/${item.path}`" class="overview-shortcut">
        <span class="vtile vt-indigo"><component :is="item.icon" :size="32" weight="fill" aria-hidden="true" /></span>
        <h2>{{ $t(item.label) }}</h2><p>{{ $t(item.description) }}</p>
      </RouterLink>
    </div>
    <article class="overview-card">
      <h2>{{ $t("当前工作区") }}</h2>
      <p>{{ $t("互动服务：") }}{{ app.sidecarReady ? $t("已连接") : $t("未连接") }}{{ $t("。平台账号、任务与互动密钥按当前 Toolkit 账户保存在本机。") }}</p>
      <p>{{ $t("互动账号池独立于素材采集 Cookie 池与发布账号；平台登录成功后，仍须按下面的能力状态选择动作。") }}</p>
    </article>
    <article class="overview-card" :aria-busy="loading">
      <div class="overview-card-heading"><h2>{{ $t("平台能力") }}</h2><el-button :loading="loading" @click="load">{{ $t("刷新能力") }}</el-button></div>
      <p>{{ $t("评论、点赞、收藏、关注已开放；具体可用动作以各平台能力为准。请先添加平台账号并登录，再提交互动任务。") }}</p>
      <el-alert v-if="error" :title="$t(error)" type="error" :closable="false" show-icon />
      <el-table v-else :data="platforms" row-key="platform" :empty-text="$t(&quot;暂无平台能力数据&quot;)" v-loading="loading">
        <el-table-column :label="$t(&quot;平台&quot;)" min-width="110"><template #default="{ row }">{{ $t(row.label || PLATFORM_LABELS[row.platform] || row.platform) }}</template></el-table-column>
        <el-table-column v-for="action in actions" :key="action.value" :label="$t(action.label)" min-width="100">
          <template #default="{ row }"><el-tag :type="enabled(row, action.value) ? 'success' : 'info'" size="small">{{ enabled(row, action.value) ? $t("已开放") : $t("不可用") }}</el-tag><p v-if="!enabled(row, action.value)" class="capability-reason">{{ $t(reason(row, action.value)) }}</p></template>
        </el-table-column>
        <el-table-column :label="$t(&quot;说明&quot;)" min-width="200"><template #default="{ row }">{{ $t(row.reason) || $t("可用动作以当前平台能力为准") }}</template></el-table-column>
      </el-table>
    </article>
  </section>
</template>

<style scoped>
.engagement-overview { display: grid; gap: var(--space-xl); min-width: 0; }
.overview-shortcuts { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--space-lg); }
.overview-shortcut { padding: var(--space-xl); border: 1px solid var(--color-border-secondary); border-radius: var(--radius-lg); color: var(--color-text-primary); background: var(--grad-page); text-decoration: none; }
.overview-shortcut svg { color: #fff; }
.overview-shortcut:hover { box-shadow: var(--shadow-bottom); }
.overview-shortcut h2, .overview-card h2 { margin: 0; font-size: var(--font-card-title); line-height: 26px; font-weight: 600; }
.overview-shortcut h2 { margin-top: var(--space-md); }
.overview-shortcut p, .overview-card p { margin: var(--space-sm) 0 0; color: var(--color-text-secondary); line-height: 1.6; }
.overview-card { display: grid; gap: var(--space-md); padding: var(--space-xl); border-radius: var(--radius-lg); background: var(--color-fill-white); }
.overview-card-heading { display: flex; align-items: center; justify-content: space-between; gap: var(--space-lg); }
.overview-card .capability-reason { font-size: var(--font-meta); color: var(--color-text-tertiary); }
@media (max-width: 1100px) { .overview-shortcuts { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 600px) { .overview-shortcuts { grid-template-columns: 1fr; } }
</style>
