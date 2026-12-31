import { defineStore } from 'pinia'

import { ensureEngagement } from '../session.js'

export const useAppStore = defineStore('engagement-app', {
  state: () => ({
    sessionEpoch: 0,
    startupRequest: 0,
    sidecar: {
      ready: false,
      baseUrl: null,
      mode: 'unavailable',
    },
    // 启动状态单独记录，供 App Shell 显示，不影响 ensureSidecar 的抛错语义。
    startup: {
      state: 'idle', // idle | starting | ready | failed
      error: null,
    },
  }),
  getters: {
    sidecarReady(state) {
      return state.startup.state === 'ready'
    },
  },
  actions: {
    revokeSession() {
      const epoch = this.sessionEpoch + 1
      const request = this.startupRequest + 1
      this.$reset()
      this.sessionEpoch = epoch
      this.startupRequest = request
    },
    async ensureSidecar() {
      const epoch = this.sessionEpoch
      const info = await ensureEngagement()
      if (epoch !== this.sessionEpoch) throw new Error('互动会话已失效，请重新进入工作台')
      if (!info?.ready) throw new Error('互动服务尚未就绪，请重试启动')
      this.sidecar = {
        ready: info.ready,
        baseUrl: info.baseUrl ?? null,
        mode: info.mode,
      }
      return this.sidecar
    },
    /** 应用启动时调用：拉起本地 sidecar 并把结果显示在界面上，失败不抛。 */
    async startSidecar() {
      const epoch = this.sessionEpoch
      const request = ++this.startupRequest
      this.startup = { state: 'starting', error: null }
      try {
        await this.ensureSidecar()
        if (epoch !== this.sessionEpoch || request !== this.startupRequest) return this.startup
        this.startup = { state: 'ready', error: null }
      } catch (error) {
        if (epoch !== this.sessionEpoch || request !== this.startupRequest) return this.startup
        this.startup = {
          state: 'failed',
          error: error?.message ?? '本地服务启动失败',
        }
      }
      return this.startup
    },
  },
})
