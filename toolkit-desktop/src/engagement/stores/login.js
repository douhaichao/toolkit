import { defineStore } from 'pinia'

import { api } from '../api/client.js'

export const LOGIN_STATE_LABELS = {
  waiting_for_user: '等待你在浏览器中登录',
  succeeded: '已读到登录态',
  completed: '账号已保存',
  failed: '登录失败',
  aborted: '已终止',
}

const POLL_INTERVAL_MS = 1200

export const useLoginStore = defineStore('engagement-login', {
  state: () => ({
    session: null,
    error: null,
    busy: false,
    pollTimer: null,
    pollingEnabled: true,
    generation: 0,
    sessionEpoch: 0,
    statusRequest: 0,
    qrSavedPath: '',
  }),
  getters: {
    active(state) {
      return state.session !== null && !['completed', 'failed', 'aborted'].includes(state.session.state)
    },
    awaitingUser(state) {
      return state.session?.state === 'waiting_for_user'
    },
    readyToSave(state) {
      return state.session?.state === 'succeeded'
    },
    needsManualName(state) {
      return state.session?.needsManualName === true
    },
  },
  actions: {
    revokeSession() {
      const generation = this.generation + 1
      const statusRequest = this.statusRequest + 1
      const sessionEpoch = this.sessionEpoch + 1
      this.stopPolling()
      this.$reset()
      this.generation = generation
      this.statusRequest = statusRequest
      this.sessionEpoch = sessionEpoch
      this.pollingEnabled = false
    },
    apply(session) {
      if (session?.id !== this.session?.id || session?.qrCode?.imageDataUrl !== this.session?.qrCode?.imageDataUrl || session?.state !== 'waiting_for_user') this.qrSavedPath = ''
      this.session = session
      this.syncPolling()
      return session
    },
    async start({ platform = 'toutiao', refreshAccountId = null, checkOnly = false, loginMode = 'browser' } = {}) {
      this.pollingEnabled = true
      const generation = ++this.generation
      const sessionEpoch = this.sessionEpoch
      this.error = null
      this.busy = true
      try {
        const result = await api.post('/api/platforms/login', { platform, refreshAccountId, ...(checkOnly ? { checkOnly: true } : {}), ...(loginMode === 'qr' ? { loginMode } : {}) })
        if (generation !== this.generation) {
          if (sessionEpoch === this.sessionEpoch && !['completed', 'failed', 'aborted'].includes(result.state)) await api.post(`/api/platforms/login/${result.id}/abort`)
          return null
        }
        this.apply(result)
      } catch (error) {
        if (generation !== this.generation) return null
        this.error = error.message
        this.session = null
      } finally {
        if (generation === this.generation) this.busy = false
      }
      return this.session
    },
    async refreshStatus() {
      if (this.session === null || this.busy) return null
      const current = this.session.id
      const request = ++this.statusRequest
      try {
        const result = await api.get(`/api/platforms/login/${current}`)
        if (request !== this.statusRequest || this.session?.id !== current || !this.awaitingUser) return null
        this.error = null
        return this.apply(result)
      } catch (error) {
        if (request !== this.statusRequest || this.session?.id !== current || !this.awaitingUser) return null
        this.error = error.message
        this.session = { ...this.session, qrCode: null }
        this.qrSavedPath = ''
        return null
      }
    },
    async complete(displayName = '') {
      if (this.session === null || this.busy) return null
      const generation = this.generation
      const current = this.session.id
      this.error = null
      this.busy = true
      try {
        const result = await api.post(`/api/platforms/login/${current}/complete`, { displayName })
        if (generation !== this.generation || this.session?.id !== current) return null
        return this.apply(result)
      } catch (error) {
        if (generation !== this.generation || this.session?.id !== current) return null
        this.error = error.message
        return null
      } finally {
        if (generation === this.generation && this.session?.id === current) this.busy = false
      }
    },
    async recheck() {
      if (!this.awaitingUser || this.busy) return
      const current = this.session.id
      this.error = null
      this.busy = true
      try {
        const result = await api.post(`/api/platforms/login/${current}/recheck`, {})
        if (this.session?.id === current && this.awaitingUser) this.apply(result)
      } catch (error) {
        if (this.session?.id === current && this.awaitingUser) this.error = error.message
      } finally {
        if (this.session?.id === current) this.busy = false
      }
    },
    async abort() {
      if (this.session === null || !this.active) return
      const current = this.session.id
      try {
        const result = await api.post(`/api/platforms/login/${current}/abort`)
        if (this.session?.id === current && this.active) this.apply(result)
      } catch (error) {
        if (this.session?.id === current) this.error = error.message
      }
    },
    async refreshQr() {
      if (!this.awaitingUser || this.busy) return
      const current = this.session.id
      ++this.statusRequest
      this.session = { ...this.session, qrCode: null }
      this.busy = true
      this.error = null
      this.qrSavedPath = ''
      try {
        const result = await api.post(`/api/platforms/login/${current}/qr/refresh`, {})
        if (this.session?.id === current && this.awaitingUser) this.apply(result)
      } catch (error) {
        if (this.session?.id === current && this.awaitingUser) this.error = error.message
      } finally {
        if (this.session?.id === current) this.busy = false
      }
    },
    async exportQr() {
      if (!this.awaitingUser || this.busy || this.session.qrCode?.status !== 'ready') return
      const current = this.session.id
      const source = this.session.qrCode.imageDataUrl
      this.busy = true
      this.error = null
      try {
        const result = await api.post(`/api/platforms/login/${current}/qr/export`, {})
        if (this.session?.id === current && this.awaitingUser && this.session.qrCode?.imageDataUrl === source) this.qrSavedPath = result.path
      } catch (error) {
        if (this.session?.id === current && this.awaitingUser) this.error = error.message
      } finally {
        if (this.session?.id === current) this.busy = false
      }
    },
    reset() {
      this.generation++
      this.statusRequest++
      this.stopPolling()
      this.session = null
      this.error = null
      this.busy = false
      this.qrSavedPath = ''
    },
    // 只有登录还在进行时才轮询。
    syncPolling() {
      if (!this.pollingEnabled) return
      const shouldPoll = this.session !== null && this.session.state === 'waiting_for_user'
      if (shouldPoll && this.pollTimer === null) {
        this.pollTimer = setInterval(() => this.refreshStatus(), POLL_INTERVAL_MS)
      } else if (!shouldPoll && this.pollTimer !== null) {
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
