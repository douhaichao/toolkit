// Key 模式选择：'cyok'（自己的 Key，本机直连云，费用走用户自己账户）
//             | 'official'（官方 Key 代理模式，走后端 /api/proxy/*，按价目实时扣平台余额）。
// 影响「AI 生成类」及数字人 Wan 3.0（含参考配音）的调用链路；切换须由用户明确选择。
// 本机持久化（localStorage），切换即广播，各功能页/提示条实时刷新。

const KEY = 'tk_key_mode'
const EVT = 'tk-key-mode-changed'

export function getKeyMode() {
  return localStorage.getItem(KEY) === 'official' ? 'official' : 'cyok'
}

export function isOfficialMode() { return getKeyMode() === 'official' }

export function setKeyMode(mode) {
  localStorage.setItem(KEY, mode === 'official' ? 'official' : 'cyok')
  window.dispatchEvent(new Event(EVT))
}

// 订阅模式变化，返回取消订阅函数（onBeforeUnmount 调用）。
export function onKeyModeChanged(handler) {
  window.addEventListener(EVT, handler)
  return () => window.removeEventListener(EVT, handler)
}

export const MODE_LABEL = {
  official: '官方Key · 代理模式',
  cyok: '自己的Key · CYOK模式',
}
