// 全局 UI 事件总线：跨组件打开「设置」弹窗到指定分区、广播「Key 已保存」。
// 沿用项目既有的 window CustomEvent 机制（见 main.js 的 tk-open-settings、AppShell 的监听）。

// 打开「设置」弹窗并定位到某个分区（general | model | about）。
export function openSettings(section = 'general') {
  window.dispatchEvent(new CustomEvent('tk-open-settings', { detail: { section } }))
}

// 快捷：打开「设置 · 模型设置」，供各功能页的「去配置 Key」引导统一调用。
export function openModelSettings() {
  openSettings('model')
}

// 打开「余额与账单」弹窗（AppShell 挂载 BillingDialog 并监听此事件）。
export function openBilling() {
  window.dispatchEvent(new Event('tk-open-billing'))
}

// 保存 Key 后广播，让当前挂载的功能页刷新「是否已配置」状态。
export function emitKeysSaved() {
  window.dispatchEvent(new Event('tk-keys-saved'))
}

// 订阅「Key 已保存」，返回取消订阅函数（在 onBeforeUnmount 调用）。
export function onKeysSaved(handler) {
  window.addEventListener('tk-keys-saved', handler)
  return () => window.removeEventListener('tk-keys-saved', handler)
}
