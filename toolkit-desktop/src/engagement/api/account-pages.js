import { api } from './client.js'

// 浏览器打开操作不依赖持久存在的 Pinia 实例，页面热更新后也能直接调用。
export async function openAccountPage(account) {
  const session = await api.post('/api/platforms/login', {
    platform: account.platform, refreshAccountId: account.id, loginMode: 'page',
  })
  return waitForAccountPage(session)
}

export async function waitForAccountPage(session) {
  const deadline = Date.now() + 30000
  while (session.state === 'waiting_for_user' && Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, 500))
    session = await api.get(`/api/platforms/login/${session.id}`)
  }
  if (session.state === 'page_open' || session.state === 'completed') return session
  throw new Error(session.detail || '页面仍在打开中，请稍候查看浏览器')
}
