import { createApp, watch } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import { ElMessageBox } from './i18n/messages.js'
import { initializeI18n, installI18n, t } from './i18n/index.js'
import 'element-plus/dist/index.css'

import './styles/tokens.css'
import './styles/theme.css'
import './styles/vivid.css'

import { listen } from '@tauri-apps/api/event'
import { invoke } from '@tauri-apps/api/core'

import App from './App.vue'
import router from './router'
import { useUser } from './store'
import { getBaseUrl } from './config'
import { accountNamespace } from './video-insights/store.js'
import { localRunner } from './video-insights/runtime.js'
import { desktopDigitalHumanTasks, bindDesktopTaskExitGuard } from './digitalHuman/taskCoordinator.js'
import { confirmedDigitalHumanIdentity } from './digitalHuman/identity.js'
import { revokeEngagement } from './engagement/session.js'

async function bootstrap() {
await initializeI18n()
const app = createApp(App)
const pinia = createPinia()
app.use(pinia)
app.use(router)
app.use(ElementPlus)
installI18n(app)
app.mount('#app')
const insightUser = useUser()
watch(() => {
  const identity = confirmedDigitalHumanIdentity()
  return [identity?.owner || '', identity?.token || '']
}, (next, previous) => {
  if (previous?.[0] && (next[0] !== previous[0] || next[1] !== previous[1])) {
    desktopDigitalHumanTasks.pauseAccount(previous[0])
  }
  if (!next[0]) return
  for (const mode of ['official', 'byok']) {
    void desktopDigitalHumanTasks.bootstrap(next[0], mode).catch(() => {})
  }
}, { immediate: true, flush: 'sync' })

// The existing native exit guard has a single flag shared by local work.
bindDesktopTaskExitGuard(desktopDigitalHumanTasks, localRunner,
  running => invoke('insight_set_running', { running }))
watch(() => [insightUser.me?.id, insightUser.token], (next, previous) => {
  if (!previous || (next[0] === previous[0] && next[1] === previous[1])) return
  // The first /me result confirms an existing token; it is not an account switch.
  if (previous[0] == null && next[0] != null && next[1] === previous[1]) return
  // Abort before resetting stores: a late response may never repopulate another user's workspace.
  revokeEngagement().catch(() => {})
  for (const [id, store] of pinia._s) {
    if (!id.startsWith('engagement-')) continue
    store.stopPolling?.()
    if (store.revokeSession) store.revokeSession()
    else store.$reset()
  }
}, { flush: 'sync' })
watch(() => [insightUser.me?.id, insightUser.token], (next, previous) => {
  if (previous?.[0] != null && (next[0] !== previous[0] || !next[1])) localRunner.pauseAccount(accountNamespace(getBaseUrl(), previous[0]))
})
window.addEventListener('tk-api-origin-changed', event => {
  if (insightUser.me?.id != null) desktopDigitalHumanTasks.pauseAccount(`${event.detail.previous}|${insightUser.me.id}`)
  if (insightUser.me?.id != null) localRunner.pauseAccount(accountNamespace(event.detail.previous, insightUser.me.id))
  insightUser.logout()
  router.replace('/login')
})
window.addEventListener('beforeunload', event => {
  if (localRunner.hasActive() || desktopDigitalHumanTasks.hasActive()) { event.preventDefault(); event.returnValue = t('本机任务将暂停，云端调用可能仍产生费用。') }
})

// 401 统一处理：清 token 后回登录页
window.addEventListener('tk-unauthorized', () => {
  insightUser.logout()
  if (router.currentRoute.value.name !== 'login') router.replace('/login')
})
let exitDialogOpen = false
listen('insight-close-request', async () => {
  if (exitDialogOpen) return
  exitDialogOpen = true
  try {
    const warning = desktopDigitalHumanTasks.hasActive()
      ? '数字人任务将暂停。云端调用可能仍继续计费，重启后只会查询已有任务；未提交步骤需重新确认。确定退出？'
      : '本机视频理解任务将暂停。供应商调用可能仍继续计费，重启后需手动继续。确定退出？'
    await ElMessageBox.confirm(warning, '本机任务进行中', { confirmButtonText:'退出', cancelButtonText:'继续运行' })
    await invoke('insight_confirm_exit')
  } catch { /* User chose to keep the application running. */ }
  finally { exitDialogOpen = false }
}).catch(() => {})

// 系统托盘「快捷操作」：Rust 端发来 tray-nav 事件——路由类直接跳转，
// 设置为弹窗（转成 window 事件交给 AppShell 打开）。登录守卫会自动拦未登录。
listen('tray-nav', ({ payload }) => {
  if (payload === 'settings') window.dispatchEvent(new CustomEvent('tk-open-settings'))
  else if (typeof payload === 'string' && payload.startsWith('/')) router.push(payload)
}).catch(() => { /* 非 Tauri 环境（纯网页预览）忽略 */ })

// 屏蔽右键菜单（禁用 WebView 原生「重新加载 / 检查」等右键菜单）
window.addEventListener('contextmenu', (e) => e.preventDefault())
}
void bootstrap()
