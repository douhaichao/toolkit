import { defineStore } from 'pinia'

import { api } from '../api/client.js'
import { useAppStore } from './app.js'

export const RESULT_LABELS = {
  succeeded: '成功',
  failed: '失败',
  skipped: '已跳过',
  cancelled: '已取消',
  unknown: '结果未知',
}

export const RESULT_TONE = {
  succeeded: 'success',
  failed: 'danger',
  skipped: 'info',
  cancelled: 'info',
  unknown: 'warning',
}

export const CONTROL_EVENT_LABELS = {
  paused: '暂停',
  resumed: '恢复',
  cancelled: '取消',
  takeover_resumed: '人工处理后继续',
  takeover_aborted: '人工终止',
}

/** 浏览器时区。日期筛选按用户看到的日历日解释，不按 UTC。 */
function localTimezone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}

function toQuery(filters, { paged = true } = {}) {
  const params = new URLSearchParams()
  if (filters.platform) params.set('platform', filters.platform)
  if (filters.accountId) params.set('accountId', String(filters.accountId))
  if (filters.action) params.set('action', filters.action)
  if (filters.result) params.set('result', filters.result)
  if (filters.startDate) params.set('startDate', filters.startDate)
  if (filters.endDate) params.set('endDate', filters.endDate)
  params.set('tz', localTimezone())
  if (paged) {
    params.set('limit', String(filters.limit ?? 50))
    params.set('offset', String(filters.offset ?? 0))
  }
  return `?${params.toString()}`
}

export const useAuditStore = defineStore('engagement-audit', {
  state: () => ({
    logs: [],
    total: 0,
    // 评论/点赞/转发的总数与结果明细，口径与列表筛选一致。
    stats: null,
    loading: false,
    exporting: false,
    exported: null,
    error: null,
    filters: {
      platform: '',
      accountId: null,
      action: '',
      result: '',
      startDate: '',
      endDate: '',
      limit: 50,
      offset: 0,
    },
  }),
  getters: {
    page(state) {
      return Math.floor(state.filters.offset / state.filters.limit) + 1
    },
    hasFilters(state) {
      return Boolean(
        state.filters.platform ||
          state.filters.accountId ||
          state.filters.action ||
          state.filters.result ||
          state.filters.startDate,
      )
    },
  },
  actions: {
    async ensureReady() {
      try {
        await useAppStore().ensureSidecar()
      } catch {
        throw new Error('无法连接本地服务。请通过桌面客户端启动，浏览器直接打开时日志不可用。')
      }
    },
    async load() {
      this.loading = true
      this.error = null
      this.exported = null
      try {
        await this.ensureReady()
        const query = toQuery(this.filters)
        const [page, stats] = await Promise.all([
          api.get(`/api/operation-logs${query}`),
          api.get(`/api/operation-logs/stats${toQuery(this.filters, { paged: false })}`),
        ])
        this.logs = page.logs
        this.total = page.total
        this.stats = stats
      } catch (error) {
        this.error = error.message
      } finally {
        this.loading = false
      }
    },
    setFilter(patch) {
      this.filters = { ...this.filters, ...patch, offset: 0 }
      return this.load()
    },
    setPage(page) {
      this.filters = { ...this.filters, offset: (page - 1) * this.filters.limit }
      return this.load()
    },
    resetFilters() {
      this.filters = {
        platform: '',
        accountId: null,
        action: '',
        result: '',
        startDate: '',
        endDate: '',
        limit: 50,
        offset: 0,
      }
      return this.load()
    },
    /** 导出当前筛选结果。由 sidecar 落盘，界面只展示保存路径。 */
    async exportCsv() {
      this.exporting = true
      this.error = null
      try {
        await this.ensureReady()
        this.exported = await api.post(
          `/api/operation-logs/export${toQuery(this.filters, { paged: false })}`,
        )
        return this.exported
      } catch (error) {
        this.error = error.message
        return null
      } finally {
        this.exporting = false
      }
    },
  },
})
