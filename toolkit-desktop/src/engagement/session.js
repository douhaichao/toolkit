import { invoke } from '@tauri-apps/api/core'
import { getBaseUrl, getToken } from '../config'
import { configureLocalApi, resetLocalApi } from './api/client.js'
import { createEngagementSession } from './lifecycle.js'

const session = createEngagementSession({
  getIdentity: () => ({ apiBase: getBaseUrl(), token: getToken() }),
  invoke,
  configure: configureLocalApi,
  reset: resetLocalApi,
})

export const ensureEngagement = () => session.ensure()
export const revokeEngagement = () => session.revoke()
