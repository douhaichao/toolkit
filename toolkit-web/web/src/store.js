import { defineStore } from 'pinia'
import api from './api'
import { money2 } from './money'

export const useUser = defineStore('user', {
  state: () => ({
    me: null,
    meSession: null, // Owner/token/origin proven by /me, held only in memory.
    meRequestVersion: 0,
    config: {},
    membershipRows: null,     // /api/membership-records 逐笔开通记录（null=未拉取）
    planOpen: false,          // 全平台VIP / 套餐开通弹窗（全局）
    desktopLoginOpen: false,  // 「登录桌面客户端」一键登录弹窗（全局）
  }),
  getters: {
    isAdmin: (s) => !!(s.me && s.me.is_admin),
    // 余额一律按分四舍五入（服务端已 round，这里再兜一层，防浮点漂出 40.809999999999995）。
    // 数值用于比较/判断；显示请走 money()/yuan()（见 src/money.js），保证固定两位小数。
    total: (s) => money2(s.me ? s.me.total_balance : 0),
    // 当前开放的在线支付方式（服务端 /api/config 下发，见 main.py 的 PAY_METHODS）。
    // 支付宝尚未对接，服务端只放 wechat；支付弹窗按它决定哪个渠道可选、哪个置灰。
    payMethods: (s) => s.config.methods || ['wechat'],
    canPayBy: (s) => (m) => (s.config.methods || ['wechat']).includes(m),
    // 三级身份（服务端 /api/me 下发，管理员恒 svip）：
    //   guest 游客（未登录/会员无效/已过期）、vip 会员有效、svip 会员有效+已开下载。
    userLevel: (s) => (s.me ? (s.me.is_admin ? 'svip' : (s.me.user_level || 'guest')) : 'guest'),
    userLevelLabel: (s) => ({ guest: '游客', vip: 'VIP', svip: 'SVIP' }[
      s.me ? (s.me.is_admin ? 'svip' : (s.me.user_level || 'guest')) : 'guest']),
    // 下载（抖音/小红书/B站/快手）：2026-08 起放开到 VIP —— 这个能力到处都有，不再拿它当门槛。
    // 视频号是例外，仍只对 SVIP 开放：它不靠本标志控制，而是由 /api/tools 按身份决定返不返回
    // （registry 的 svip_only），VIP 拿到的工具列表里根本没有它。
    canDownload: (s) => !!(s.me && (s.me.is_admin
      || s.me.user_level === 'vip' || s.me.user_level === 'svip')),
    canOpenapi: (s) => !!(s.me && (s.me.is_admin || s.me.user_level === 'vip' || s.me.user_level === 'svip')),
    // 能否用「视频转文本」：会员有效即可（VIP 或 SVIP）；游客/会员过期不可用（与桌面端一致）。
    canParse: (s) => !!(s.me && (s.me.is_admin || s.me.user_level === 'vip' || s.me.user_level === 'svip')),
    // 当前会员状态：只认「全平台VIP」（plan_code === 'all'，2026-07 起唯一付费档位）。
    // 历史单平台记录（视频号VIP 等旧档）不再参与展示——与桌面端 store 的口径一致，
    // 避免「实际开的全平台、界面却显示视频号VIP」的错位。
    membership: (s) => {
      const rows = s.membershipRows || []
      const now = Date.now()
      let best = null
      for (const r of rows) {
        if (r.plan_code !== 'all' || !r.expire_at) continue
        const exp = new Date(String(r.expire_at).replace(' ', 'T')).getTime()
        if (Number.isNaN(exp) || exp <= now) continue
        if (!best || exp > best.exp) best = { exp, name: r.plan_name || '全平台VIP', raw: r.expire_at }
      }
      if (best) {
        const daysLeft = Math.max(0, Math.ceil((best.exp - now) / 86400000))
        return { isVip: true, label: best.name, daysLeft, expireAt: String(best.raw).slice(0, 10) }
      }
      return { isVip: false, label: '免费版', daysLeft: null, expireAt: null }
    },
    // 会员记录是否已拉取（null=未拉取，避免到期提醒闪现）。
    membershipLoaded: (s) => s.membershipRows !== null,
  },
  actions: {
    openPlan() { this.planOpen = true },
    openDesktopLogin() { this.desktopLoginOpen = true },
    async loadConfig() {
      this.config = (await api.get('/api/config')).data
      return this.config
    },
    async loadMe() {
      const token = localStorage.getItem('tk'), apiOrigin = location.origin
      const version = ++this.meRequestVersion
      if (!token) { this.invalidateSession(); return null }
      if (this.meSession && (this.meSession.token !== token || this.meSession.apiOrigin !== apiOrigin)) {
        this.meSession = null
        this.me = null
      }
      try {
        const response = await api.get('/api/me')
        // The shared interceptor reads storage at dispatch time. Check the actual
        // request header as well as the captured token so a switched request can
        // never prove a cached account under a different token.
        if (version !== this.meRequestVersion || token !== localStorage.getItem('tk') || apiOrigin !== location.origin
          || response.config?.headers?.Authorization !== `Bearer ${token}` || !response.data?.id) return null
        this.me = response.data
        this.meSession = { token, apiOrigin, userId: response.data.id }
      } catch (error) {
        if (version === this.meRequestVersion) this.meSession = null
        throw error
      }
      return this.me
    },
    async loadMembership() {
      try {
        this.membershipRows = (await api.get('/api/membership-records')).data.rows || []
      } catch (_) {
        this.membershipRows = []
      }
      return this.membershipRows
    },
    setToken(t) {
      if (t !== localStorage.getItem('tk')) this.invalidateSession()
      localStorage.setItem('tk', t)
    },
    invalidateSession() {
      this.meRequestVersion++
      this.meSession = null
      this.me = null
      this.membershipRows = null
    },
    logout() {
      localStorage.removeItem('tk')
      this.invalidateSession()
    },
  },
})
