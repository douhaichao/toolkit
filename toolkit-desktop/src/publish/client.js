import { invoke } from '@tauri-apps/api/core'
import { getBaseUrl, getToken } from '../config'
import { creationEnabled } from '../../../toolkit-web/web/src/creation/features.mjs'
export async function publishCommand(command, args = {}) {
  const auth = { apiBase: getBaseUrl(), token: getToken() }
  const result = await invoke(command, { ...args, auth })
  if (auth.apiBase !== getBaseUrl() || auth.token !== getToken()) throw new Error('Toolkit 账号已变化，请重新加载发布记录')
  return result
}

let pendingDelivery = null
export function stagePublishDelivery(bundle, resolvedAssets, expectedAuth) {
  if (!creationEnabled) throw Error('作品功能暂未开放')
  if (!expectedAuth || expectedAuth.apiBase !== getBaseUrl() || expectedAuth.token !== getToken()) throw Error('Toolkit 账号已变化，未接入旧交付包')
  pendingDelivery = { bundle: structuredClone(bundle), resolvedAssets: structuredClone(resolvedAssets), apiBase: getBaseUrl(), token: getToken() }
}
export function consumePublishDelivery() {
  if (!creationEnabled) return null
  const pending = pendingDelivery
  pendingDelivery = null
  if (!pending || pending.apiBase !== getBaseUrl() || pending.token !== getToken()) return null
  return { bundle: pending.bundle, resolvedAssets: pending.resolvedAssets }
}

// The confirmation describes one exact identity and platform. A later account or
// platform change invalidates that confirmation before the cleanup command.
export async function clearPublishProfileAfterConfirmation(platform, currentPlatform, confirm) {
  const expected = { apiBase: getBaseUrl(), token: getToken() }
  await confirm()
  if (platform !== currentPlatform() || expected.apiBase !== getBaseUrl() || expected.token !== getToken()) throw Error('账号或平台已变化，原清理确认已失效')
  return publishCommand('publish_clear_profile', { platform })
}
