import { acceptHMRUpdate, defineStore } from 'pinia'

import { api } from '../../api.js'

const EMPTY = () => ({
  loaded: false,
  loading: false,
  purchasing: false,
  error: null,
  vipActive: false,
  extraGroups: 0,
  perPlatformLimit: 1,
  expansionPrice: 10,
  balance: 0,
  platforms: [],
  localCounts: {},
  pendingPurchaseId: null,
  sessionEpoch: 0,
  requestRevision: 0,
})

function requestId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, token => {
    const value = Math.floor(Math.random() * 16)
    return (token === 'x' ? value : ((value & 3) | 8)).toString(16)
  })
}

function purchaseOutcomeMayBeUnknown(status) {
  return !(Number.isInteger(status) && status >= 400 && status < 500 && status !== 408)
}

export const useEntitlementsStore = defineStore('engagement-entitlements', {
  state: EMPTY,
  getters: {
    lowBalance: (state) => state.balance < state.expansionPrice,
  },
  actions: {
    apply(payload) {
      this.vipActive = payload.vip_active === true
      this.extraGroups = Number(payload.extra_groups ?? 0)
      this.perPlatformLimit = Number(payload.per_platform_limit ?? 1)
      this.expansionPrice = Number(payload.expansion_price ?? 10)
      this.balance = Number(payload.balance ?? 0)
      this.platforms = Array.isArray(payload.platforms) ? payload.platforms : []
      this.loaded = true
      this.error = null
    },
    async load() {
      const epoch = this.sessionEpoch
      const request = ++this.requestRevision
      this.loading = true
      this.error = null
      try {
        const payload = await api.get('/api/desktop/comment/entitlements')
        if (epoch === this.sessionEpoch && request === this.requestRevision && !this.purchasing) this.apply(payload)
      } catch (error) {
        if (epoch === this.sessionEpoch && request === this.requestRevision) this.error = error?.message ?? '评论权益读取失败'
        throw error
      } finally {
        if (epoch === this.sessionEpoch && request === this.requestRevision) this.loading = false
      }
    },
    setLocalAccounts(accounts = [], capacityGroups = null) {
      const source = Array.isArray(capacityGroups) ? capacityGroups : accounts
      this.localCounts = source.reduce((counts, item) => {
        counts[item.platform] = Array.isArray(capacityGroups)
          ? Number(item.total ?? 0)
          : (counts[item.platform] ?? 0) + 1
        return counts
      }, {})
    },
    platformCapacity(platform) {
      const cloud = this.platforms.find((item) => item.platform === platform)
      return {
        platform,
        used: Math.max(Number(cloud?.used ?? 0), Number(this.localCounts[platform] ?? 0)),
        limit: Number(cloud?.limit ?? this.perPlatformLimit),
      }
    },
    canAdd(platform) {
      const capacity = this.platformCapacity(platform)
      return this.vipActive && capacity.used < capacity.limit
    },
    async purchaseExpansion() {
      const epoch = this.sessionEpoch
      const id = this.pendingPurchaseId ?? requestId()
      this.pendingPurchaseId = id
      this.requestRevision++
      this.loading = false
      this.purchasing = true
      this.error = null
      try {
        const payload = await api.post('/api/desktop/comment/expansions', { request_id: id })
        if (epoch !== this.sessionEpoch) return
        this.apply(payload)
        this.pendingPurchaseId = null
      } catch (error) {
        if (epoch === this.sessionEpoch) {
          this.error = error?.message ?? '扩容失败'
          if (!purchaseOutcomeMayBeUnknown(error?.status)) this.pendingPurchaseId = null
        }
        throw error
      } finally {
        if (epoch === this.sessionEpoch) {
          this.requestRevision++
          this.loading = false
          this.purchasing = false
        }
      }
    },
    revokeSession() {
      const epoch = this.sessionEpoch + 1
      this.$reset()
      this.sessionEpoch = epoch
    },
  },
})

if (import.meta.hot) import.meta.hot.accept(acceptHMRUpdate(useEntitlementsStore, import.meta.hot))
