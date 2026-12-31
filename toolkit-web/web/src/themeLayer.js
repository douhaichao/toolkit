// 深色秀场层按路由边界切换（DESIGN-SYSTEM.md 第9章）。
// 路由在 meta.theme 里声明 'dark'，导航完成后把 .theme-dark 挂到 <html>：页面本身、
// 挂在 body 上的 Element Plus 弹层和浏览器原生控件一起切换，同一页面不会半深半浅。
// 页面完成深色改造后再给路由加 meta，未改造的页面保持浅色工坊层。
export const DARK_CLASS = 'theme-dark'
const DARK_THEME_COLOR = '#050508'

export function themeLayerOf(route) {
  return route?.meta?.theme === 'dark' ? 'dark' : 'light'
}

export function applyThemeLayer(route, doc = globalThis.document) {
  const root = doc?.documentElement
  if (!root) return
  const dark = themeLayerOf(route) === 'dark'
  root.classList.toggle(DARK_CLASS, dark)
  // 移动浏览器地址栏颜色跟随所在层；浅色值取 index.html 原配置
  const meta = doc.querySelector?.('meta[name="theme-color"]')
  if (!meta) return
  if (meta.dataset.light === undefined) meta.dataset.light = meta.getAttribute('content') || ''
  meta.setAttribute('content', dark ? DARK_THEME_COLOR : meta.dataset.light)
}
