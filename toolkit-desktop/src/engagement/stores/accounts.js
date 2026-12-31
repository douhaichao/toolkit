import { acceptHMRUpdate, defineStore } from 'pinia'

import { api } from '../api/client.js'
import { useAppStore } from './app.js'

export const PLATFORM_LABELS = {
  toutiao: '今日头条',
  xiaohongshu: '小红书',
  douyin: '抖音',
  kuaishou: '快手',
  bilibili: 'B站',
}

export const SESSION_STATE_LABELS = {
  unknown: '未检测',
  valid: '登录正常',
  invalid: '登录失效',
  verification_required: '需要验证',
}

export const TRACKED_ACTIONS = [
  { key: 'comment', label: '评论' },
  { key: 'like', label: '点赞' },
  { key: 'favorite', label: '收藏' },
  { key: 'follow', label: '关注' },
  { key: 'share', label: '转发' },
]

function toQuery(filters) {
  const params = new URLSearchParams()
  if (filters.platform) params.set('platform', filters.platform)
  if (filters.usageState) params.set('usageState', filters.usageState)
  if (filters.sessionState) params.set('sessionState', filters.sessionState)
  if (filters.tags?.length) params.set('tags', filters.tags.join(','))
  if (filters.search) params.set('search', filters.search)
  if (filters.startDate) params.set('startDate', filters.startDate)
  if (filters.endDate) params.set('endDate', filters.endDate)
  if (filters.limit) params.set('limit', String(filters.limit))
  const query = params.toString()
  return query ? `?${query}` : ''
}

export const useAccountsStore = defineStore('engagement-accounts', {
  state: () => ({
    accounts: [],
    groups: [],
    capacityGroups: [],
    loading: false,
    error: null,
    // 「本次使用」只是当前批次的选择，不写回账号的全局启停状态。
    selectedIds: [],
    blocked: [],
    filters: {
      platform: '',
      usageState: '',
      sessionState: '',
      tags: [],
      search: '',
      startDate: '',
      endDate: '',
      limit: 200,
    },
  }),
  getters: {
    knownTags(state) {
      return [...new Set(state.accounts.flatMap((account) => account.tags))].sort()
    },
    selectedAccounts(state) {
      return state.accounts.filter((account) => state.selectedIds.includes(account.id))
    },
    pausedCount(state) {
      return state.groups.reduce((total, group) => total + group.paused, 0)
    },
  },
  actions: {
    async load() {
      this.loading = true
      this.error = null
      try {
        try {
          await useAppStore().ensureSidecar()
        } catch {
          // 在普通浏览器里打开时没有 Tauri 运行时，给一句能照着做的提示。
          throw new Error('无法连接本地服务。请通过桌面客户端启动，浏览器直接打开时账号数据不可用。')
        }
        const payload = await api.get(`/api/accounts${toQuery(this.filters)}`)
        this.accounts = payload.accounts
        this.groups = payload.groups
        this.capacityGroups = Array.isArray(payload.capacityGroups)
          ? payload.capacityGroups
          : this.accounts.reduce((groups, account) => {
              const group = groups.find(item => item.platform === account.platform)
              if (group) group.total++
              else groups.push({ platform: account.platform, total: 1, paused: account.usageState === 'paused' ? 1 : 0 })
              if (group && account.usageState === 'paused') group.paused++
              return groups
            }, [])
        // 已经不在结果里的账号自动退出本次选择，避免提交幽灵账号。
        const visible = new Set(this.accounts.map((account) => account.id))
        this.selectedIds = this.selectedIds.filter((id) => visible.has(id))
      } catch (error) {
        this.error = error.message
      } finally {
        this.loading = false
      }
    },
    setFilter(patch) {
      this.filters = { ...this.filters, ...patch }
      return this.load()
    },
    resetFilters() {
      this.filters = {
        platform: '',
        usageState: '',
        sessionState: '',
        tags: [],
        search: '',
        startDate: '',
        endDate: '',
        limit: 200,
      }
      return this.load()
    },
    async createAccount(payload) {
      await api.post('/api/accounts', payload)
      await this.load()
    },
    async setUsageState(accountId, usageState) {
      await api.post(`/api/accounts/${accountId}/usage-state`, { usageState })
      await this.load()
    },
    async setTags(accountId, tags) {
      await api.post(`/api/accounts/${accountId}/tags`, { tags })
      await this.load()
    },
    async saveCredential(accountId, credentialType, value) {
      const result = await api.post(`/api/accounts/${accountId}/credentials`, {
        credentialType,
        value,
      })
      await this.load()
      return result.verifyResult
    },
    async verifyCredential(accountId, credentialType) {
      const result = await api.post(`/api/accounts/${accountId}/credentials/verify`, {
        credentialType,
      })
      await this.load()
      return result.verifyResult
    },
    async clearCredential(accountId, credentialType) {
      await api.post(`/api/accounts/${accountId}/credentials/clear`, { credentialType })
      await this.load()
    },
    async deleteAccount(accountId, { purgeCredentials = true, purgeProfile = false } = {}) {
      const outcome = await api.post(`/api/accounts/${accountId}/delete`, {
        purgeCredentials,
        purgeProfile,
      })
      await this.load()
      return outcome
    },
    async validateSelection() {
      const result = await api.post('/api/accounts/selection/validate', {
        accountIds: this.selectedIds,
      })
      this.blocked = result.blocked
      return result
    },
  },
})

if (import.meta.hot) {
  import.meta.hot.accept(acceptHMRUpdate(useAccountsStore, import.meta.hot))
}
