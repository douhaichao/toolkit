import { defineStore } from 'pinia'

import { api } from '../api/client.js'
import { waitForAccountPage } from '../api/account-pages.js'
import { useAppStore } from './app.js'

const PAGE_SIZE = 10
const MAX_PAGES = 3
const MAX_VISIBLE_BATCHES = PAGE_SIZE * MAX_PAGES

function toQuery(filters) {
  const params = new URLSearchParams()
  if (filters.status) params.set('status', filters.status)
  if (filters.action) params.set('action', filters.action)
  params.set('limit', String(PAGE_SIZE))
  params.set('offset', String(filters.offset ?? 0))
  return `?${params.toString()}`
}

export const useTasksStore = defineStore('engagement-tasks', {
  state: () => ({
    batches: [],
    total: 0,
    detail: null,
    // 等待人工处理验证码/风控的任务，全局可见。
    takeovers: [],
    loading: false,
    busy: false,
    error: null,
    filters: { status: '', action: '', limit: PAGE_SIZE, offset: 0 },
  }),
  getters: {
    /** 有任何一个批次在跑或有人在等，就需要保持轮询。 */
    needsPolling(state) {
      return (
        state.takeovers.length > 0 ||
        state.batches.some((batch) => batch.status === 'running')
      )
    },
    page(state) {
      return Math.floor(state.filters.offset / PAGE_SIZE) + 1
    },
  },
  actions: {
    async ensureReady() {
      try {
        await useAppStore().ensureSidecar()
      } catch {
        throw new Error('无法连接本地服务。请通过桌面客户端启动，浏览器直接打开时任务数据不可用。')
      }
    },
    async load() {
      this.loading = true
      this.error = null
      try {
        await this.ensureReady()
        const payload = await api.get(`/api/interaction-batches${toQuery(this.filters)}`)
        this.batches = payload.batches.slice(0, PAGE_SIZE)
        this.total = Math.min(payload.total, MAX_VISIBLE_BATCHES)
        await this.loadTakeovers()
      } catch (error) {
        this.error = error.message
      } finally {
        this.loading = false
      }
    },
    async loadTakeovers() {
      const payload = await api.get('/api/takeovers')
      this.takeovers = payload.takeovers
    },
    setFilter(patch) {
      this.filters = { ...this.filters, ...patch, limit: PAGE_SIZE, offset: 0 }
      return this.load()
    },
    setPage(page) {
      const lastPage = Math.max(1, Math.min(MAX_PAGES, Math.ceil(this.total / PAGE_SIZE)))
      const targetPage = Math.max(1, Math.min(lastPage, Math.floor(Number(page)) || 1))
      this.filters = { ...this.filters, limit: PAGE_SIZE, offset: (targetPage - 1) * PAGE_SIZE }
      return this.load()
    },
    async openDetail(batchId) {
      this.error = null
      try {
        await this.ensureReady()
        this.detail = await api.get(`/api/interaction-batches/${batchId}`)
        return this.detail
      } catch (error) {
        this.error = error.message
        return null
      }
    },
    closeDetail() {
      this.detail = null
    },
    async inspectTarget(batchId) {
      this.error = null
      try {
        await this.ensureReady()
        return await api.get(`/api/interaction-batches/${batchId}`)
      } catch (error) {
        this.error = error.message
        return null
      }
    },
    async openTarget(batchId, accountId) {
      this.error = null
      try {
        await this.ensureReady()
        const session = await api.post(`/api/interaction-batches/${batchId}/open-target`, { accountId })
        return await waitForAccountPage(session)
      } catch (error) {
        this.error = error.message
        return null
      }
    },
    async control(batchId, path) {
      this.busy = true
      this.error = null
      try {
        await this.ensureReady()
        const payload = await api.post(`/api/interaction-batches/${batchId}/${path}`)
        if (this.detail?.batchId === batchId) this.detail = payload
        await this.load()
        return payload
      } catch (error) {
        this.error = error.message
        return null
      } finally {
        this.busy = false
      }
    },
    pause(batchId) {
      return this.control(batchId, 'pause')
    },
    resume(batchId) {
      return this.control(batchId, 'resume')
    },
    cancel(batchId) {
      return this.control(batchId, 'cancel')
    },
    /** 人工处理验证码/风控后的选择：继续核对，或直接终止这条任务。 */
    async resolveTakeover(takeoverId, decision) {
      this.busy = true
      this.error = null
      try {
        await this.ensureReady()
        const payload = await api.post(`/api/takeovers/${takeoverId}/resolve`, { decision })
        await this.load()
        return payload
      } catch (error) {
        this.error = error.message
        return null
      } finally {
        this.busy = false
      }
    },
  },
})
