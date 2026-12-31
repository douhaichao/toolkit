import { defineStore } from 'pinia'
import { api, downloadUpdate, runInstaller, appPlatform } from './api'
import { getToken, setToken, getBaseUrl, APP_VERSION_CODE } from './config'
import { clearBuiltinKeys } from './builtinKeys'
import { locale, t } from './i18n/index.js'

// 当前运行平台（供检查更新按 platform 匹配后端发布记录）：
// 当前支持 windows / mac-M（Apple M 系列）；旧包可能仍上报已停用的平台。
//
// 取值来自 Rust 的 app_platform 命令（编译期 target_os + target_arch），**不能靠 UA 判断**——
// macOS 的 WebKit UA 不能可靠提供架构，因此原生包始终以 Rust 编译目标为准。
//
// 结果缓存：编译期常量，一个进程内不会变，没必要每次 check 都过一次 IPC。
let _platform = ''
async function detectPlatform() {
  if (_platform) return _platform
  try {
    _platform = await appPlatform()
  } catch (_) {
    // 非 Tauri 环境（npm run dev:web 纯浏览器预览）没有 invoke，退回粗略判断。
    // 此路径只用于看 UI，检查更新本就不可用，分不出 Mac 架构无妨。
    _platform = /Mac/i.test(navigator.userAgent || '') ? 'mac-M' : 'windows'
  }
  return _platform
}

// 下载去重：同一次会话内 check 的后台下载与用户点「安装」可能并发，用一个在途 promise 复用，避免重复下载。
let _dlPromise = null

export const useUser = defineStore('user', {
  state: () => ({
    token: getToken(),
    me: null, // { username, referral_code, is_admin, ... }
    meSession: null, // The token/origin proven by this /me response; never persisted.
    meRequestVersion: 0,
    config: null, // /api/config: { brand, ... }
    membershipRows: null, // /api/membership-records 逐笔开通记录
    subscribeOpen: false, // 订阅/兑换弹窗开关（全局）
    subscribeTab: 'plans', // 打开时定位的分页：plans 开通套餐 / redeem 兑换码
  }),
  getters: {
    isLoggedIn: (s) => !!s.token,
    // 当前会员状态：只认「全平台VIP」（plan_code === 'all'，2026-07 起唯一付费档位）。
    // 历史单平台记录（视频号VIP 等旧档）不再参与展示——与 isAllPlatformVip 的判定口径一致，
    // 避免出现「实际开的全平台、左下角却显示视频号VIP」的错位。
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
      return { isVip: false, label: '免费', daysLeft: null, expireAt: null }
    },
    // 会员记录是否已拉取（null=未拉取，用于门禁避免闪现）。
    membershipLoaded: (s) => s.membershipRows !== null,
    // 是否持有生效中的「全平台流程VIP」（plan_code === 'all' 且未过期）。
    // 桌面端全部功能仅对该档位开放；后端仍对各接口做真实计费校验，这里只做访问门禁。
    isAllPlatformVip: (s) => {
      const rows = s.membershipRows || []
      const now = Date.now()
      return rows.some((r) => {
        if (r.plan_code !== 'all' || !r.expire_at) return false
        const exp = new Date(String(r.expire_at).replace(' ', 'T')).getTime()
        return !Number.isNaN(exp) && exp > now
      })
    },
    // 三级用户等级（UI 门禁；后端各接口仍做真实校验）：
    //   free：未开通 VIP —— 只能浏览，所有操作按钮不可点；
    //   vip：全平台VIP 生效中 —— 可做文本解析等全部操作、可用开放平台接口（2026-09-26 起），但不能下载视频；
    //   svip：VIP + 后台开启 SVIP(is_svip) —— 可下载视频；开放平台里另可见可用视频号接口。
    userLevel() {
      // 优先用服务端算好的三级身份（已叠加会员有效性 + 管理员恒 svip），与网页端完全一致，
      // 避免前端自己重算漏掉「管理员恒 SVIP」等规则导致 SVIP 误显示为 VIP。
      // 服务端返回 guest/vip/svip；本端门禁用 free 表示未开通，故 guest 归一为 free。
      const lv = this.me?.user_level
      if (lv) return lv === 'guest' ? 'free' : lv
      // me 未加载完时回落本地推算（会员记录 + is_svip），避免闪现误判。
      if (!this.isAllPlatformVip) return 'free'
      return this.me?.is_svip ? 'svip' : 'vip'
    },
    userLevelLabel() {
      return { free: '免费用户', vip: 'VIP', svip: 'SVIP' }[this.userLevel] || '免费用户'
    },
    canParse() { return this.userLevel !== 'free' },      // 文本解析类操作
    // 下载视频：2026-08 起放开到 VIP —— 这个能力到处都有，不再拿它当门槛。
    // 视频号是例外，仍只对 SVIP 开放：它不靠本标志控制，而是由 /api/tools 按身份决定返不返回
    // （registry 的 svip_only），VIP 拿到的工具列表里根本没有它。
    canDownload() { return this.userLevel === 'vip' || this.userLevel === 'svip' },
  },
  actions: {
    async login(username, password) {
      // channel: 'desktop' —— 按端顶号：只挤掉旧的桌面会话，不影响网页端在线
      const data = await api.post('/api/login', { username, password, channel: 'desktop' })
      this.token = data.token
      setToken(data.token)
      await this.loadMe()
      return data
    },
    async register(username, password, referral_code) {
      const data = await api.post('/api/register', { username, password, referral_code, channel: 'desktop' })
      this.token = data.token
      setToken(data.token)
      await this.loadMe()
      return data
    },
    // 用网页生成的一次性登录码换取登录态（跨端一键登录，免二次输密码）。
    async loginWithCode(code) {
      const data = await api.post('/api/auth/handoff/redeem', { code: (code || '').trim() })
      this.token = data.token
      setToken(data.token)
      await this.loadMe()
      return data
    },
    async loadMe() {
      const token = getToken(), apiOrigin = getBaseUrl(), version = ++this.meRequestVersion
      const me = await api.get('/api/me')
      if (!token || this.token !== token || getToken() !== token || getBaseUrl() !== apiOrigin || this.meRequestVersion !== version) return null
      this.me = me
      this.meSession = { token, apiOrigin, userId: me?.id }
      return this.me
    },
    async loadConfig() {
      try {
        this.config = await api.get('/api/config')
      } catch (_) {
        this.config = null
      }
    },
    async loadMembership() {
      try {
        const data = await api.get('/api/membership-records')
        this.membershipRows = data.rows || []
      } catch (_) {
        this.membershipRows = []
      }
      return this.membershipRows
    },
    openSubscribe(tab = 'plans') {
      this.subscribeTab = tab === 'redeem' ? 'redeem' : 'plans'
      this.subscribeOpen = true
    },
    logout() {
      this.meRequestVersion++
      this.meSession = null
      this.token = ''
      this.me = null
      this.membershipRows = null
      clearBuiltinKeys()   // 清掉会话内缓存的平台内置 Key，避免残留给下一个账号
      setToken('')
    },
  },
})

// 应用升级：登录后检查一次。
// - 非强制：静默后台下载安装包，就绪后在个人信息区提醒「免流量安装」。
// - 强制：置 force 标记，由 AppShell 弹出阻断式弹窗，必须更新才能继续用。
export const useUpdate = defineStore('update', {
  state: () => ({
    checked: false,
    hasUpdate: false,
    force: false,
    latest: null,        // { version, version_code, download_url, file_name, release_notes:{zh} }
    downloading: false,
    downloaded: '',      // 安装包已下载到的本机路径（非强制流程就绪的标志）
    installing: false,
    error: '',
  }),
  getters: {
    // 非强制 + 已下载好 → 展示「免流量安装」提醒
    readyToInstall: (s) => s.hasUpdate && !s.force && !!s.downloaded,
    versionLabel: (s) => (s.latest?.version ? 'v' + s.latest.version : ''),
    notes: (s) => {
      const n = s.latest?.release_notes || {}
      return n[locale.value === 'en' ? 'en' : 'zh'] || t('有新版本可用')
    },
  },
  actions: {
    async check() {
      try {
        const data = await api.get('/api/app/version/check', {
          platform: await detectPlatform(), version_code: APP_VERSION_CODE, channel: 'production',
        })
        this.checked = true
        if (!data || !data.has_update || !data.latest || !data.latest.download_url) {
          this.hasUpdate = false
          return
        }
        this.hasUpdate = true
        this.force = !!data.force_update
        this.latest = data.latest
        // 强制/非强制都后台预下载：非强制就绪后提醒「免流量安装」，强制让弹窗按钮秒装。
        this.autoDownload()
      } catch (_) {
        /* 网络异常/非 Tauri 预览：静默，不打扰用户 */
      }
    },
    // 后台下载安装包。幂等 + 并发去重：已下载直接返回；在途则复用同一 promise。
    autoDownload() {
      if (this.downloaded) return Promise.resolve(this.downloaded)
      if (_dlPromise) return _dlPromise
      if (!this.latest?.download_url) return Promise.resolve('')
      this.downloading = true
      this.error = ''
      const fn = this.latest.file_name || `xiats-toolkit-${this.latest.version || 'latest'}-setup.exe`
      _dlPromise = downloadUpdate(this.latest.download_url, fn)
        .then((dest) => { this.downloaded = dest; return dest })
        .catch((e) => { this.error = String(e?.message || e); return '' })
        .finally(() => { this.downloading = false; _dlPromise = null })
      return _dlPromise
    },
    // 安装：确保已下载（等待在途下载）→ 运行安装包（随后应用退出）。
    async install() {
      const dest = this.downloaded || (await this.autoDownload())
      if (!dest) throw new Error(this.error || '安装包下载失败，请重试')
      this.installing = true
      try {
        await runInstaller(dest)   // 成功后应用即退出，让位安装程序
      } catch (e) {
        this.installing = false
        throw e
      }
    },
  },
})
