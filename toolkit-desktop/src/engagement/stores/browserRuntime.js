import { defineStore } from 'pinia'

import { api } from '../api/client.js'
import { useAppStore } from './app.js'

export const RUNTIME_STATE_LABELS = {
  not_installed: '未安装',
  downloading: '正在下载',
  ready: '可用',
  verification_failed: '校验失败',
  platform_mismatch: '版本不匹配',
}

const POLL_INTERVAL_MS = 1000

export const useBrowserRuntimeStore = defineStore('engagement-browserRuntime', {
  state: () => ({
    state: 'not_installed',
    usable: false,
    executablePath: null,
    platformKey: '',
    issues: [],
    progress: { running: false, percent: 0, message: '', failed: false, cancelled: false },
    manifest: {},
    loading: false,
    error: null,
    pollTimer: null,
    pollingEnabled: false,
  }),
  getters: {
    stateLabel(state) {
      return RUNTIME_STATE_LABELS[state.state] ?? state.state
    },
    needsAttention(state) {
      return state.state === 'verification_failed' || state.state === 'platform_mismatch'
    },
    canDownload(state) {
      return !state.progress.running && state.state === 'not_installed'
    },
    canRepair(state) {
      return !state.progress.running && state.state !== 'not_installed' && !state.usable
    },
  },
  actions: {
    apply(payload) {
      this.state = payload.state
      this.usable = payload.usable
      this.executablePath = payload.executablePath
      this.platformKey = payload.platformKey
      this.issues = payload.issues ?? []
      this.progress = payload.progress ?? this.progress
      this.manifest = payload.manifest ?? {}
      this.syncPolling()
    },
    async load() {
      this.loading = true
      this.error = null
      try {
        try {
          await useAppStore().ensureSidecar()
        } catch {
          throw new Error('无法连接本地服务。请通过桌面客户端启动。')
        }
        this.apply(await api.get('/api/browser-runtime'))
      } catch (error) {
        this.error = error.message
      } finally {
        this.loading = false
      }
    },
    async download() {
      this.error = null
      try {
        this.apply(await api.post('/api/browser-runtime/download'))
      } catch (error) {
        this.error = error.message
      }
    },
    async cancel() {
      try {
        this.apply(await api.post('/api/browser-runtime/cancel'))
      } catch (error) {
        this.error = error.message
      }
    },
    async repair() {
      this.error = null
      try {
        this.apply(await api.post('/api/browser-runtime/repair'))
      } catch (error) {
        this.error = error.message
      }
    },
    // 下载期间才轮询，装好之后不再空转。
    syncPolling() {
      if (!this.pollingEnabled) return
      if (this.progress.running && this.pollTimer === null) {
        this.pollTimer = setInterval(() => this.load(), POLL_INTERVAL_MS)
      } else if (!this.progress.running && this.pollTimer !== null) {
        clearInterval(this.pollTimer)
        this.pollTimer = null
      }
    },
    stopPolling() {
      this.pollingEnabled = false
      if (this.pollTimer !== null) {
        clearInterval(this.pollTimer)
        this.pollTimer = null
      }
    },
    startPolling() {
      this.pollingEnabled = true
      this.syncPolling()
    },
  },
})
