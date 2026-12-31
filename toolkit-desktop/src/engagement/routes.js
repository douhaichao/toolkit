export const engagementTabs = [
  { path: 'overview', label: '总览' },
  { path: 'accounts', label: '账号管理' },
  { path: 'interaction', label: '互动执行' },
  { path: 'tasks', label: '任务中心' },
  { path: 'audit', label: '操作日志' },
  { path: 'settings', label: '互动设置' },
]

// Mounted beneath the desktop AppShell; use its existing authentication guard.
export const engagementRoutes = [{
  path: '/engagement',
  name: 'engagement-workspace',
  component: () => import('./EngagementLayout.vue'),
  redirect: { name: 'engagement-overview' },
  children: [
    { path: 'overview', name: 'engagement-overview', component: () => import('./views/DashboardView.vue') },
    { path: 'accounts', name: 'engagement-accounts', component: () => import('./views/AccountsView.vue') },
    { path: 'interaction', name: 'engagement-interaction', component: () => import('./views/InteractionView.vue') },
    { path: 'tasks', name: 'engagement-tasks', component: () => import('./views/TasksView.vue') },
    { path: 'audit', name: 'engagement-audit', component: () => import('./views/AuditView.vue') },
    { path: 'settings', name: 'engagement-settings', component: () => import('./views/SettingsView.vue') },
  ],
}]
