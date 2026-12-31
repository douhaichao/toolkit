<script setup>
import { t, locale } from '../i18n/index.js'

import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { createLocaleRequestGuard } from '../i18n/metadata-request.mjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Wallet, CreditCard, Layers, Users as UsersIcon,
         Settings as SettingsIcon, Wrench, Play, CircleCheck, CircleX, CircleAlert,
         Search, ChevronRight, Download, HardDrive, Package, Film, Sparkles,
         TrendingUp, KeyRound, Crown } from '../icons/index.js'
import api, { apiErr } from '../api'
import { money, yuan } from '../money'

const tab = ref('report')

/* ---------- 运营报表 ---------- */
const rev = ref({})
const days = ref(30)
async function loadReport() {
  try { rev.value = (await api.get('/api/admin/stats/revenue', { params: { days: days.value } })).data } catch (e) {}
}
const revCards = computed(() => [
  { label: t("累计总收入"), value: yuan(rev.value.total_income), icon: Wallet, tone: 'success' },
  { label: t("订阅收入"), value: yuan(rev.value.subscription_income), icon: CreditCard, tone: 'brand' },
  { label: t("余额充值收入"), value: yuan(rev.value.balance_income), icon: Wallet, tone: 'info' },
  { label: t("在订套餐数"), value: rev.value.active_subscriptions ?? 0, icon: Layers, tone: 'default' },
])
const daily = computed(() => rev.value.daily || [])
const maxIncome = computed(() => Math.max(1, ...daily.value.map((r) => r.income)))
const planNameMap = computed(() => Object.fromEntries(plans.value.map((p) => [p.code, locale.value === 'en' ? (p.name_en || t(p.name)) : p.name])))
const toolNameMap = { 'video-download': '视频号下载', xhs: '小红书下载', douyin: '抖音下载', bilibili: 'B站下载', kuaishou: '快手下载' }

/* ---------- 充值记录 ---------- */
const recharges = ref([])
const rechargeTotal = ref(0)
const RECHARGE_METHOD = { manual: '手动', test: '测试', admin: '管理员', wechat: '微信', alipay: '支付宝' }
const RECHARGE_METHOD_TYPE = { wechat: 'success', alipay: 'primary', admin: 'warning', test: 'info', manual: 'info' }
async function loadRecharges() {
  try {
    const d = (await api.get('/api/admin/recharges')).data
    recharges.value = d.rows || []
    rechargeTotal.value = d.total_amount || 0
  } catch (e) {}
}

/* ---------- 套餐管理 ---------- */
const plans = ref([])
async function loadPlans() {
  try { plans.value = (await api.get('/api/admin/plans')).data.rows || [] } catch (e) {}
}
async function savePlan(p) {
  try {
    await api.put('/api/admin/plans/' + p.code, {
      name: p.name, name_en: p.name_en || '', monthly_price: Number(p.monthly_price), monthly_quota: Number(p.monthly_quota),
      is_unlimited: p.is_unlimited, annual_discount: Number(p.annual_discount),
      sort: Number(p.sort), enabled: p.enabled,
    })
    ElMessage.success(t("已保存")); loadPlans()
  } catch (e) { ElMessage.error(apiErr(e, t("保存失败"))) }
}

/* ---------- 会员开通记录（逐笔流水，含起止时间） ---------- */
const memRecords = ref([])
const MEM_SOURCE = { paid: '线上支付', wechat: '微信', alipay: '支付宝', balance: '余额', test: '测试', admin: '后台', backfill: '历史回填' }
const MEM_SOURCE_TYPE = { wechat: 'success', alipay: 'primary', balance: 'warning', test: 'info', admin: 'info', backfill: 'info', paid: 'success' }
async function loadMemRecords() {
  try { memRecords.value = (await api.get('/api/admin/membership-records')).data.rows || [] } catch (e) {}
}
const fmt = (s) => (s ? s.slice(0, 16).replace('T', ' ') : '—')

/* ---------- 凭证维护 ---------- */
const cookies = ref([])
async function loadCookies() {
  try { cookies.value = (await api.get('/api/admin/cookies')).data.rows || [] } catch (e) {}
}
async function saveCookie(c) {
  try {
    await api.put('/api/admin/cookies/' + c.platform, {
      name: c.name, cookie: c.cookie, storage_state: c.storage_state,
      enabled: c.enabled, note: c.note,
    })
    ElMessage.success(t("已保存")); loadCookies()
  } catch (e) { ElMessage.error(apiErr(e, t("保存失败"))) }
}

/* ---------- 系统设置（配置进库，后台维护） ----------
   50+ 项配置按 group 拆成二级 Tab（分组与顺序由后端 settings_defs.GROUP_ORDER 给），
   左侧导航切换 + 搜索跨组定位；algorithm 调参（advanced）默认折叠；只提交改动过的项。 */
const settingGroups = ref([])
const canEncrypt = ref(true)
const savingSettings = ref(false)
const setGroup = ref('')         // 当前二级 Tab
const setQuery = ref('')         // 搜索词（非空时跨组展示命中项）
const advOpen = ref({})          // group -> 是否展开高级参数
const setBaseline = ref({})      // key -> 载入时的值，用于脏值比对

const GROUP_ICON = {
  '基础': SettingsIcon, '支付': CreditCard, '运维': Wrench, '采集': Download,
  '存储': HardDrive, '应用分发': Package, '视频超清': Film, 'AI 能力': Sparkles,
}
const groupIcon = (g) => GROUP_ICON[g] || SettingsIcon
const settingMetadata = createLocaleRequestGuard(() => locale.value)
const opsMetadata = createLocaleRequestGuard(() => locale.value)
onUnmounted(() => { settingMetadata.dispose(); opsMetadata.dispose() })

// Refresh translated metadata without losing unsaved setting values or secret inputs.
async function refreshSettingLabels() {
  const request = settingMetadata.begin()
  try {
    const { data } = await api.get('/api/admin/settings')
    if (!request.isCurrent()) return
    const incoming = new Map((data.rows || []).map(group => [group.group, group]))
    for (const group of settingGroups.value) {
      const translated = incoming.get(group.group)
      if (!translated) continue
      group.group_label = translated.group_label
      group.desc = translated.desc
      const items = new Map(translated.items.map(item => [item.key, item]))
      for (const item of group.items) {
        const match = items.get(item.key)
        if (match) { item.label = match.label; item.note = match.note }
      }
    }
  } catch (_) { /* Existing settings remain editable if metadata refresh fails. */ }
}
watch(locale, () => { settingGroups.value.length ? refreshSettingLabels() : loadSettings(); loadOps() })

async function loadSettings() {
  const request = settingMetadata.begin()
  try {
    const d = (await api.get('/api/admin/settings')).data
    if (!request.isCurrent()) return
    settingGroups.value = d.rows || []
    canEncrypt.value = d.can_encrypt
    setBaseline.value = Object.fromEntries(
      settingGroups.value.flatMap((g) => g.items.map((it) => [it.key, String(it.value ?? '')])))
    // 分组可能因后端调整而消失，兜底选第一个
    if (!settingGroups.value.some((g) => g.group === setGroup.value)) {
      setGroup.value = settingGroups.value[0]?.group || ''
    }
  } catch (e) {}
}

// 敏感项后端不回显，填了才算改；其余与载入值比对
function isDirty(it) {
  const cur = String(it.value ?? '')
  return it.is_secret ? cur !== '' : cur !== (setBaseline.value[it.key] ?? '')
}
const dirtyItems = computed(() => settingGroups.value.flatMap((g) => g.items).filter(isDirty))
const dirtyByGroup = computed(() => Object.fromEntries(
  settingGroups.value.map((g) => [g.group, g.items.filter(isDirty).length])))

const setQ = computed(() => setQuery.value.trim().toLowerCase())
const matches = (it) => !setQ.value ||
  `${it.label} ${t(it.label)} ${it.key} ${it.note || ''} ${t(it.note || '')}`.toLowerCase().includes(setQ.value)
const hitsByGroup = computed(() => Object.fromEntries(
  settingGroups.value.map((g) => [g.group, g.items.filter(matches).length])))

// 搜索中=跨组只显示命中项；否则只显示当前分组
const visibleGroups = computed(() => {
  if (!setQ.value) return settingGroups.value.filter((g) => g.group === setGroup.value)
  return settingGroups.value
    .map((g) => ({ ...g, items: g.items.filter(matches) }))
    .filter((g) => g.items.length)
})
// 高级项统一排到组尾，这样一个折叠开关就能盖住它们
const ordered = (g) => [...g.items.filter((it) => !it.advanced), ...g.items.filter((it) => it.advanced)]
const advCount = (g) => g.items.filter((it) => it.advanced).length
const advStart = (g) => (advCount(g) ? g.items.length - advCount(g) : -1)
// 搜索命中高级项时直接展开，否则搜了也看不见
const advVisible = (g) => !!advOpen.value[g.group] || !!setQ.value

function pickGroup(name) {
  setGroup.value = name
  setQuery.value = ''
}

async function saveSettings() {
  const items = dirtyItems.value.map((it) => ({ key: it.key, value: String(it.value ?? '') }))
  if (!items.length) { ElMessage.info(t("没有改动需要保存")); return }
  savingSettings.value = true
  try {
    await api.put('/api/admin/settings', { items })
    ElMessage.success(t("已保存 {p0} 项", { p0: items.length })); await loadSettings()
  } catch (e) { ElMessage.error(apiErr(e, t("保存失败"))) }
  finally { savingSettings.value = false }
}

/* ---------- 运维面板（按顺序手动触发） ---------- */
const opsActions = ref([])
const opsRecent = ref([])
const opsRunning = ref('')
const opsResult = ref({})       // action -> { status, message }
const OPS_STATUS_TYPE = { success: 'success', failed: 'danger', running: 'warning' }
const OPS_STATUS_TEXT = { success: '已完成', failed: '失败', running: '执行中' }
async function loadOps() {
  const request = opsMetadata.begin()
  try {
    const d = (await api.get('/api/admin/ops')).data
    if (!request.isCurrent()) return
    opsActions.value = d.actions || []
    opsRecent.value = d.recent || []
  } catch (e) {}
}
async function runOp(a) {
  if (a.danger) {
    try {
      await ElMessageBox.confirm(t("「{p0}」为危险操作，且不可恢复，确认执行？", { p0: t(a.label) }), t("确认执行"), {
        type: 'warning', confirmButtonText: t("执行"), cancelButtonText: t("取消"),
      })
    } catch (e) { return }   // 取消
  }
  opsRunning.value = a.action
  try {
    const r = (await api.post('/api/admin/ops/' + a.action)).data
    opsResult.value = { ...opsResult.value, [a.action]: { status: r.status, message: r.message } }
    r.status === 'success' ? ElMessage.success(r.message || t("已完成")) : ElMessage.warning(r.message || t("未通过"))
    await loadOps()
  } catch (e) {
    const msg = apiErr(e, t("执行失败"))
    opsResult.value = { ...opsResult.value, [a.action]: { status: 'failed', message: msg } }
    ElMessage.error(msg)
  } finally { opsRunning.value = '' }
}

/* ---------- 用户管理 ---------- */
// 筛选 + 分页都在服务端做：用户上万后全量拉一次会把接口和页面一起拖垮。
const users = ref([])
const usersLoading = ref(false)
const usersTotal = ref(0)
const uq = ref({ q: '', level: '', start: '', end: '', page: 1, page_size: 20 })
const LEVEL_OPTIONS = [
  { value: '', label: '全部身份' },
  { value: 'guest', label: '游客' },
  { value: 'vip', label: 'VIP' },
  { value: 'svip', label: 'SVIP' },
]

// 改筛选条件时「回第 1 页」和分页条自身的 change 可能各发一次请求，先回来的慢响应会盖掉
// 后发的快响应。用递增序号丢弃过期结果 —— 只认最后一次请求。
let usersSeq = 0
async function loadUsers() {
  const seq = ++usersSeq
  usersLoading.value = true
  try {
    const { data } = await api.get('/api/admin/users', { params: { ...uq.value } })
    if (seq !== usersSeq) return
    users.value = data.rows || []
    usersTotal.value = data.total || 0
    // 筛完/删完导致当前页越界（比如停在第 5 页但只剩 2 页）就跳到最后一页，别停在空白页
    if (!users.value.length && usersTotal.value && uq.value.page > 1) {
      uq.value.page = Math.max(1, Math.ceil(usersTotal.value / uq.value.page_size))
      return loadUsers()
    }
  } catch (e) {
    if (seq === usersSeq) ElMessage.error(apiErr(e, t("加载用户失败")))
  } finally {
    if (seq === usersSeq) usersLoading.value = false
  }
}

/** 改了筛选条件必须回到第 1 页 —— 停在第 5 页上筛出 3 条会看到空列表。 */
function searchUsers() { uq.value.page = 1; loadUsers() }
function resetUsers() {
  uq.value = { q: '', level: '', start: '', end: '', page: 1, page_size: uq.value.page_size }
  loadUsers()
}
async function recharge(u) {
  try {
    const { value } = await ElMessageBox.prompt(t("给 {p0} 充值金额：", { p0: u.username }), t("充值"), {
      inputPattern: /^\d+(\.\d+)?$/, inputErrorMessage: t("请输入数字"),
    })
    await api.post('/api/admin/recharge', { user_id: u.id, amount: Number(value) })
    ElMessage.success(t("已充值")); loadUsers()
  } catch (e) { if (e !== 'cancel') ElMessage.error(apiErr(e, t("充值失败"))) }
}
async function changePwd(u) {
  try {
    const { value } = await ElMessageBox.prompt(t("给「{p0}」设置新密码（至少 6 位）：", { p0: u.username }), t("重置密码"), {
      inputType: 'password',
      inputValidator: (v) => (!!v && v.length >= 6) || t("密码至少 6 位"),
      confirmButtonText: t("确定"), cancelButtonText: t("取消"),
    })
    await api.post(`/api/admin/users/${u.id}/password`, { password: value })
    ElMessage.success(t("密码已重置"))
  } catch (e) { if (e !== 'cancel') ElMessage.error(apiErr(e, t("重置失败"))) }
}
// 身份标签：会员有效 + 已开下载 = SVIP；会员有效 = VIP；否则游客（会员过期也在此归零）。
function levelTag(row) {
  if (row.is_admin) return { text: 'SVIP', type: 'success' }
  return ({ guest: { text: t("游客"), type: 'info' },
            vip: { text: 'VIP', type: 'warning' },
            svip: { text: 'SVIP', type: 'success' } })[row.level] || { text: t("游客"), type: 'info' }
}
async function toggleSvip(u, val) {
  try {
    await api.post(`/api/admin/users/${u.id}/svip`, { allow: val })
    ElMessage.success(val ? t("已开启 SVIP（下载 + 开放平台）") : t("已关闭 SVIP"))
    loadUsers()   // 刷新身份列（SVIP 仅会员有效时生效）
  } catch (e) {
    ElMessage.error(apiErr(e, t("设置失败"))); loadUsers()   // 失败回滚显示
  }
}

/* ---------- 账号锁定 ---------- */
// 锁定 = 封号 + 余额清零，两件事都不可逆地影响用户，所以：原因必填、二次确认写清后果。
// 钱不会凭空消失——清掉的金额记在审计日志里，解锁时可勾选一并还回。
async function lockUser(u) {
  const total = money(Number(u.balance || 0) + Number(u.commission_balance || 0))
  try {
    const { value } = await ElMessageBox.prompt(
      t("将锁定「{p0}」：该账号立即退出登录且无法再登录，名下 API 凭证同时失效；", { p0: u.username }) +
      t("账上 ¥{p0}（真实 + 分销）会被清零。清零金额与本次原因都会记入锁定日志，解锁时可选择还回。请填写锁定原因：", { p0: total }),
      t("锁定账号"),
      {
        confirmButtonText: t("确认锁定"), cancelButtonText: t("取消"),
        confirmButtonClass: 'el-button--danger',
        inputPlaceholder: t("例如：恶意刷量 / 违规内容 / 支付欺诈（工单号）"),
        inputValidator: (v) => (!!v && v.trim().length > 0) || t("必须填写原因"),
      })
    await api.post(`/api/admin/users/${u.id}/lock`, { reason: value.trim() })
    ElMessage.success(t("已锁定，余额已清零并记入日志"))
    loadUsers()
  } catch (e) { if (e !== 'cancel') ElMessage.error(apiErr(e, t("锁定失败"))) }
}

// 解锁分两步问：先原因（同样入日志），再问钱还不还。把「动钱」放最后一步，
// 是因为它才是这次操作里不可逆的那半 —— 最后点的那个按钮就是它的后果。
async function unlockUser(u) {
  const cleared = money(u.lock_cleared || 0)
  try {
    const { value } = await ElMessageBox.prompt(
      t("解锁「{p0}」后该账号可正常登录使用。请填写解锁原因（可留空）：", { p0: u.username }), t("解锁账号"),
      {
        confirmButtonText: t("下一步"), cancelButtonText: t("取消"),
        inputPlaceholder: t("例如：申诉通过 / 误封（工单号）"),
      })
    // 还不还钱是笔账，不能默认替运营决定：用 confirm 的两个按钮显式二选一，
    // × / ESC 才是「我再想想」——所以要 distinguishCancelAndClose 把两者分开。
    const restore = await ElMessageBox.confirm(
      t("锁定时清掉的余额为 ¥{p0}，是否一并退还到该账号？", { p0: cleared }), t("解锁账号"),
      {
        confirmButtonText: t("退还 ¥{p0}", { p0: cleared }),
        cancelButtonText: t("不退还"),
        distinguishCancelAndClose: true,
        type: 'warning',
      })
      .then(() => true)
      .catch((a) => { if (a === 'cancel') return false; throw 'cancel' })
    await api.post(`/api/admin/users/${u.id}/unlock`,
                   { reason: (value || '').trim(), restore_balance: restore })
    ElMessage.success(restore ? t("已解锁并退还 ¥{p0}", { p0: cleared }) : t("已解锁（未退还余额）"))
    loadUsers()
  } catch (e) { if (e !== 'cancel') ElMessage.error(apiErr(e, t("解锁失败"))) }
}

/* 锁定日志：只读的审计流水，用户找上门时按用户名一搜就知道当时发生了什么。 */
const logsOpen = ref(false)
const logs = ref([])
const logsLoading = ref(false)
const logsTotal = ref(0)
const lq = ref({ q: '', action: '', page: 1, page_size: 20 })
const ACTION_OPTIONS = [
  { value: '', label: '全部操作' },
  { value: 'lock', label: '锁定' },
  { value: 'unlock', label: '解锁' },
]
async function loadLogs() {
  logsLoading.value = true
  try {
    const { data } = await api.get('/api/admin/user-locks/logs', { params: { ...lq.value } })
    logs.value = data.rows || []
    logsTotal.value = data.total || 0
  } catch (e) {
    ElMessage.error(apiErr(e, t("加载锁定日志失败")))
  } finally { logsLoading.value = false }
}
function searchLogs() { lq.value.page = 1; loadLogs() }
/** 从用户行直接打开该用户的日志（用户名精确带入搜索框）。 */
function openLogs(u) {
  lq.value = { q: u ? u.username : '', action: '', page: 1, page_size: lq.value.page_size }
  logsOpen.value = true
  loadLogs()
}

onMounted(() => {
  loadReport(); loadPlans(); loadMemRecords(); loadCookies(); loadUsers()
  loadSettings(); loadOps(); loadRecharges()
})
</script>

<template>
  <div>
    <h2 class="page-title"> {{ $t('运营管理') }} </h2>
    <el-tabs v-model="tab">
      <!-- 运营报表 -->
      <el-tab-pane name="report">
        <template #label><span class="tab-l"><TrendingUp :size="20" :weight="tab === 'report' ? 'fill' : 'regular'" /> {{ $t('运营报表') }} </span></template>
        <div class="metrics">
          <div v-for="c in revCards" :key="c.label" class="metric" :class="c.tone">
            <div class="ic"><component :is="c.icon" :size="20" /></div>
            <div>
              <div class="val">{{ c.value }}</div>
              <div class="lab">{{ $t(c.label) }}</div>
            </div>
          </div>
        </div>

        <el-card style="margin-top:16px">
          <template #header>
            <span> {{ $t('收入趋势') }} </span>
            <el-radio-group v-model="days" size="small" style="float:right" @change="loadReport">
              <el-radio-button :value="7"> {{ $t('近7天') }} </el-radio-button>
              <el-radio-button :value="30"> {{ $t('近30天') }} </el-radio-button>
              <el-radio-button :value="90"> {{ $t('近90天') }} </el-radio-button>
            </el-radio-group>
          </template>
          <div class="chart">
            <div v-for="r in daily" :key="r.date" class="bar-wrap" :title="r.date + ' ' + yuan(r.income)">
              <div class="bar" :style="{ height: (r.income / maxIncome * 100) + '%' }" />
              <div class="d">{{ r.date.slice(5) }}</div>
            </div>
          </div>
        </el-card>

        <div class="two">
          <el-card>
            <template #header><b> {{ $t('各工具使用量') }} </b></template>
            <el-table :data="rev.by_tool || []" size="small">
              <el-table-column :label="$t('工具')"><template #default="{ row }">{{ $t(toolNameMap[row.tool] || row.tool) }}</template></el-table-column>
              <el-table-column prop="count" :label="$t('成功次数')" align="right" />
            </el-table>
          </el-card>
          <el-card>
            <template #header><b> {{ $t('在订套餐分布') }} </b></template>
            <el-table :data="rev.by_plan || []" size="small">
              <el-table-column :label="$t('套餐')"><template #default="{ row }">{{ planNameMap[row.plan_code] || row.plan_code }}</template></el-table-column>
              <el-table-column prop="count" :label="$t('在订数')" align="right" />
              <template #empty> {{ $t('暂无付费订阅') }} </template>
            </el-table>
          </el-card>
        </div>
      </el-tab-pane>

      <!-- 充值记录 -->
      <el-tab-pane name="recharges">
        <template #label><span class="tab-l"><Wallet :size="20" :weight="tab === 'recharges' ? 'fill' : 'regular'" /> {{ $t('充值记录') }} </span></template>
        <el-card>
          <template #header><b> {{ $t('充值记录') }} </b>
            <span class="muted"> {{ $t('累计充值 ¥') }} {{ money(rechargeTotal) }}</span>
            <el-button size="small" style="float:right" @click="loadRecharges"> {{ $t('刷新') }} </el-button>
          </template>
          <el-table :data="recharges" stripe>
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column prop="username" :label="$t('用户')" width="140" />
            <el-table-column :label="$t('金额')" width="110" align="right">
              <template #default="{ row }">¥{{ money(row.amount) }}</template>
            </el-table-column>
            <el-table-column :label="$t('来源')" width="100">
              <template #default="{ row }"><el-tag size="small" :type="RECHARGE_METHOD_TYPE[row.method] || 'info'">{{ $t(RECHARGE_METHOD[row.method] || row.method) }}</el-tag></template>
            </el-table-column>
            <el-table-column prop="note" :label="$t('备注')" min-width="180" show-overflow-tooltip />
            <el-table-column :label="$t('时间')" width="170">
              <template #default="{ row }">{{ row.created_at ? row.created_at.slice(0, 19).replace('T', ' ') : '—' }}</template>
            </el-table-column>
            <template #empty> {{ $t('暂无充值记录') }} </template>
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- 套餐管理 -->
      <el-tab-pane name="plans">
        <template #label><span class="tab-l"><CreditCard :size="20" :weight="tab === 'plans' ? 'fill' : 'regular'" /> {{ $t('套餐配置') }} </span></template>
        <el-card>
          <template #header><b> {{ $t('套餐等级') }} </b> <span class="muted"> {{ $t('价格/次数可直接编辑，保存后即时生效') }} </span></template>
          <el-table :data="plans" stripe>
            <el-table-column prop="code" :label="$t('标识')" width="90" />
            <el-table-column :label="$t('中文名称')" width="180">
              <template #default="{ row }"><el-input v-model="row.name" size="small" /></template>
            </el-table-column>
            <el-table-column :label="$t('英文名称')" width="200">
              <template #default="{ row }"><el-input v-model="row.name_en" size="small" /></template>
            </el-table-column>
            <el-table-column :label="$t('月价(元)')" width="120" align="right">
              <template #default="{ row }"><el-input v-model="row.monthly_price" size="small" type="number" /></template>
            </el-table-column>
            <el-table-column :label="$t('月次数(-1不限)')" width="140" align="right">
              <template #default="{ row }"><el-input v-model="row.monthly_quota" size="small" type="number" /></template>
            </el-table-column>
            <el-table-column :label="$t('不限')" width="70" align="center">
              <template #default="{ row }"><el-switch v-model="row.is_unlimited" size="small" /></template>
            </el-table-column>
            <el-table-column :label="$t('年付折扣')" width="110" align="right">
              <template #default="{ row }"><el-input v-model="row.annual_discount" size="small" type="number" /></template>
            </el-table-column>
            <el-table-column :label="$t('启用')" width="70" align="center">
              <template #default="{ row }"><el-switch v-model="row.enabled" size="small" /></template>
            </el-table-column>
            <el-table-column :label="$t('操作')" width="90">
              <template #default="{ row }"><el-button size="small" type="primary" @click="savePlan(row)"> {{ $t('保存') }} </el-button></template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- 会员开通记录（逐笔流水） -->
      <el-tab-pane name="memrecords">
        <template #label><span class="tab-l"><Crown :size="20" :weight="tab === 'memrecords' ? 'fill' : 'regular'" /> {{ $t('会员开通记录') }} </span></template>
        <el-card>
          <template #header><b> {{ $t('会员开通记录') }} </b>
            <span class="muted"> {{ $t('每次开通/续费一条，含本次生效与到期时间') }} </span>
            <el-button size="small" style="float:right" @click="loadMemRecords"> {{ $t('刷新') }} </el-button>
          </template>
          <el-table :data="memRecords" stripe>
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column prop="username" :label="$t('用户')" width="130" />
            <el-table-column :label="$t('工具')"><template #default="{ row }">{{ $t(toolNameMap[row.tool] || row.tool) }}</template></el-table-column>
            <el-table-column prop="plan_name" :label="$t('套餐')" width="110" />
            <el-table-column :label="$t('周期')" width="80"><template #default="{ row }">{{ row.period === 'yearly' ? $t('年付') : $t('月付') }}</template></el-table-column>
            <el-table-column :label="$t('类型')" width="80"><template #default="{ row }">{{ row.action === 'renew' ? $t('续费') : $t('新开') }}</template></el-table-column>
            <el-table-column :label="$t('来源')" width="100"><template #default="{ row }">
              <el-tag size="small" :type="MEM_SOURCE_TYPE[row.source] || 'info'">{{ $t(MEM_SOURCE[row.source] || row.source) }}</el-tag>
            </template></el-table-column>
            <el-table-column :label="$t('金额')" width="90" align="right"><template #default="{ row }">¥{{ money(row.amount) }}</template></el-table-column>
            <el-table-column :label="$t('生效时间')" width="150"><template #default="{ row }">{{ fmt(row.start_at) }}</template></el-table-column>
            <el-table-column :label="$t('到期时间')" width="150"><template #default="{ row }">{{ fmt(row.expire_at) }}</template></el-table-column>
            <el-table-column :label="$t('开通时间')" width="150"><template #default="{ row }">{{ fmt(row.created_at) }}</template></el-table-column>
            <template #empty> {{ $t('暂无开通记录') }} </template>
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- 凭证维护 -->
      <el-tab-pane name="cookies">
        <template #label><span class="tab-l"><KeyRound :size="20" :weight="tab === 'cookies' ? 'fill' : 'regular'" /> {{ $t('凭证维护') }} </span></template>
        <el-card>
          <template #header><b> {{ $t('平台登录凭证') }} </b>
            <span class="muted"> {{ $t('采集时注入浏览器；填 Cookie 头或 storage_state（JSON，优先级更高）') }} </span>
          </template>
          <div v-for="c in cookies" :key="c.platform" class="ck">
            <div class="ck-head">
              <span class="ck-name">{{ c.name }} <code>{{ c.platform }}</code></span>
              <el-tag size="small" :type="c.has_cookie || c.has_storage ? 'success' : 'info'">
                {{ c.has_cookie || c.has_storage ? $t('已配置') : $t('未配置') }}
              </el-tag>
              <el-switch v-model="c.enabled" size="small" :active-text="$t('启用')" inline-prompt />
              <span class="ck-time"> {{ $t('更新于') }} {{ c.updated_at ? c.updated_at.slice(0, 16).replace('T', ' ') : '—' }}</span>
              <el-button size="small" type="primary" @click="saveCookie(c)"> {{ $t('保存') }} </el-button>
            </div>
            <el-input v-model="c.cookie" type="textarea" :rows="2" :placeholder="$t('Cookie 头，如 a=1; b=2 …')" resize="none" />
            <el-input v-model="c.storage_state" type="textarea" :rows="2" :placeholder="$t('Playwright storage_state JSON（可选，留空则用上面的 Cookie）')" resize="none" style="margin-top:8px" />
            <p v-if="c.note" class="ck-note">{{ c.note }}</p>
          </div>
        </el-card>
      </el-tab-pane>

      <!-- 系统设置 -->
      <el-tab-pane name="settings">
        <template #label><span class="tab-l"><SettingsIcon :size="20" :weight="tab === 'settings' ? 'fill' : 'regular'" /> {{ $t('系统设置') }} </span></template>
        <el-alert v-if="!canEncrypt" type="warning" :closable="false" show-icon style="margin-bottom:12px"
          :title="$t('未配置加密主密钥 WXV_SECRET_KEY，敏感项（支付 Secret / Server酱 key）暂无法保存到数据库；请先在 .env 设置后重启。')" />

        <div class="set-layout">
          <!-- 二级 Tab：按配置分组切换，搜索时跨组定位 -->
          <aside class="set-nav">
            <el-input v-model="setQuery" size="small" clearable :placeholder="$t('搜索配置名 / 键名 / 说明')">
              <template #prefix><Search :size="14" /></template>
            </el-input>
            <nav class="set-nav-list">
              <button v-for="g in settingGroups" :key="g.group" type="button"
                class="set-nav-item" :class="{ on: !setQ && g.group === setGroup, dim: setQ && !hitsByGroup[g.group] }"
                @click="pickGroup(g.group)">
                <component :is="groupIcon(g.group)" :size="24" :weight="!setQ && g.group === setGroup ? 'fill' : 'regular'" class="ic" />
                <span class="t">{{ g.group_label || $t(g.group) }}</span>
                <span v-if="setQ" class="badge">{{ hitsByGroup[g.group] || 0 }}</span>
                <span v-else-if="dirtyByGroup[g.group]" class="badge warn">{{ dirtyByGroup[g.group] }}</span>
                <span v-else class="badge">{{ g.items.length }}</span>
              </button>
            </nav>
          </aside>

          <section class="set-main">
            <el-card v-for="g in visibleGroups" :key="g.group" style="margin-bottom:16px">
              <template #header>
                <b>{{ g.group_label || $t(g.group) }}</b>
                <span class="muted">{{ $t(g.desc || '改后保存即时生效，随数据库一起迁移') }}</span>
              </template>
              <template v-for="(it, i) in ordered(g)" :key="it.key">
                <!-- 高级参数折叠条：高级项已排到组尾，一个开关盖住全部 -->
                <button v-if="i === advStart(g) && !setQ" type="button" class="adv-toggle"
                  @click="advOpen[g.group] = !advOpen[g.group]">
                  <ChevronRight :size="14" class="ic" :class="{ open: advOpen[g.group] }" /> {{ $t('高级参数（') }} {{ advCount(g) }}）
                  <span class="muted"> {{ $t('算法调参，非必要不动') }} </span>
                </button>
                <div v-show="!it.advanced || advVisible(g)" class="set-row">
                  <div class="set-label">
                    {{ $t(it.label) }}
                    <el-tag v-if="it.is_secret" size="small" type="info" effect="plain" style="margin-left:6px"> {{ $t('敏感·加密') }} </el-tag>
                    <el-tag v-if="isDirty(it)" size="small" type="warning" effect="plain" style="margin-left:6px"> {{ $t('已修改') }} </el-tag>
                    <code v-if="setQ" class="set-key">{{ it.key }}</code>
                    <div class="set-note" v-if="it.note">{{ $t(it.note) }}</div>
                  </div>
                  <div class="set-ctrl">
                    <el-switch v-if="it.type === 'bool'" v-model="it.value" active-value="true" inactive-value="false" />
                    <el-input v-else-if="it.is_secret" v-model="it.value" type="password" show-password
                      :placeholder="it.configured ? $t('已配置，留空表示不修改') : $t('未配置，输入以设置')" />
                    <el-input v-else v-model="it.value" :type="it.type === 'float' ? 'number' : 'text'"
                      :placeholder="$t(it.label)" />
                  </div>
                </div>
              </template>
            </el-card>
            <el-empty v-if="!visibleGroups.length" :description="$t('没有匹配的配置项')" />
          </section>
        </div>

        <div class="set-bar">
          <span class="muted">{{ dirtyItems.length ? $t('{p0} 项待保存', { p0: dirtyItems.length }) : $t('暂无改动') }}</span>
          <el-button type="primary" :loading="savingSettings" :disabled="!dirtyItems.length" @click="saveSettings">
            <SettingsIcon :size="16" style="margin-right:6px" /> {{ $t('保存修改') }} </el-button>
        </div>
      </el-tab-pane>

      <!-- 运维面板 -->
      <el-tab-pane name="ops">
        <template #label><span class="tab-l"><Wrench :size="20" :weight="tab === 'ops' ? 'fill' : 'regular'" /> {{ $t('运维面板') }} </span></template>
        <el-card>
          <template #header><b> {{ $t('运维操作') }} </b>
            <span class="muted"> {{ $t('首次部署/迁移后按顺序执行；每步幂等，可重复点') }} </span>
            <el-button size="small" style="float:right" @click="loadOps"> {{ $t('刷新') }} </el-button>
          </template>
          <div v-for="(a, i) in opsActions" :key="a.action" class="op-row">
            <div class="op-no">{{ i + 1 }}</div>
            <div class="op-main">
              <div class="op-title">
                {{ $t(a.label) }}
                <el-tag v-if="a.danger" size="small" type="danger" effect="plain"> {{ $t('危险') }} </el-tag>
                <el-tag v-if="opsResult[a.action]" size="small" :type="OPS_STATUS_TYPE[opsResult[a.action].status]">
                  <component :is="opsResult[a.action].status === 'success' ? CircleCheck : CircleX" :size="12" style="vertical-align:-2px" />
                  {{ $t(OPS_STATUS_TEXT[opsResult[a.action].status] || opsResult[a.action].status) }}
                </el-tag>
              </div>
              <div class="op-desc">{{ $t(a.desc) }}</div>
              <div v-if="opsResult[a.action]" class="op-result">{{ opsResult[a.action].message }}</div>
            </div>
            <el-button :type="a.danger ? 'danger' : 'default'" :loading="opsRunning === a.action"
              :disabled="opsRunning && opsRunning !== a.action" @click="runOp(a)">
              <Play v-if="opsRunning !== a.action" :size="15" style="margin-right:4px" /> {{ $t('执行') }} </el-button>
          </div>
        </el-card>

        <el-card style="margin-top:16px">
          <template #header><b> {{ $t('最近执行记录') }} </b></template>
          <el-table :data="opsRecent" size="small" stripe>
            <el-table-column :label="$t('动作')" width="150">
              <template #default="{ row }">{{ $t((opsActions.find(a => a.action === row.action) || {}).label || row.action) }}</template>
            </el-table-column>
            <el-table-column :label="$t('结果')" width="90">
              <template #default="{ row }"><el-tag size="small" :type="OPS_STATUS_TYPE[row.status]">{{ $t(OPS_STATUS_TEXT[row.status] || row.status) }}</el-tag></template>
            </el-table-column>
            <el-table-column :label="$t('触发')" width="80">
              <template #default="{ row }">{{ row.trigger === 'cron' ? $t('自动') : $t('手动') }}</template>
            </el-table-column>
            <el-table-column prop="operator" :label="$t('操作人')" width="110" />
            <el-table-column prop="result" :label="$t('详情')" min-width="220" show-overflow-tooltip />
            <el-table-column :label="$t('时间')" width="170">
              <template #default="{ row }">{{ row.created_at ? row.created_at.slice(0, 19).replace('T', ' ') : '—' }}</template>
            </el-table-column>
            <template #empty> {{ $t('暂无执行记录') }} </template>
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- 用户管理 -->
      <el-tab-pane name="users">
        <template #label><span class="tab-l"><UsersIcon :size="20" :weight="tab === 'users' ? 'fill' : 'regular'" /> {{ $t('用户管理') }} </span></template>
        <el-card>
          <template #header><b> {{ $t('用户') }} </b>
            <span class="muted" style="margin-left:8px"> {{ $t('共') }} {{ usersTotal }} {{ $t('人') }} </span>
            <el-button size="small" style="float:right" @click="loadUsers"> {{ $t('刷新') }} </el-button>
            <el-button size="small" style="float:right; margin-right:8px" @click="openLogs(null)"> {{ $t('锁定日志') }} </el-button>
          </template>

          <!-- 筛选：用户名 / 身份 / 注册时间区间。回车即搜，改条件自动回第 1 页。 -->
          <div class="u-filter">
            <el-input v-model="uq.q" size="small" clearable :placeholder="$t('用户名（模糊）')"
              style="width:180px" @keyup.enter="searchUsers" @clear="searchUsers" />
            <el-select v-model="uq.level" size="small" style="width:120px" @change="searchUsers">
              <el-option v-for="o in LEVEL_OPTIONS" :key="o.value" :label="$t(o.label)" :value="o.value" />
            </el-select>
            <el-date-picker v-model="uq.start" type="date" size="small" :placeholder="$t('注册开始')"
              value-format="YYYY-MM-DD" style="width:150px" @change="searchUsers" />
            <span class="u-sep"> {{ $t('至') }} </span>
            <el-date-picker v-model="uq.end" type="date" size="small" :placeholder="$t('注册结束')"
              value-format="YYYY-MM-DD" style="width:150px" @change="searchUsers" />
            <el-button size="small" type="primary" @click="searchUsers"> {{ $t('搜索') }} </el-button>
            <el-button size="small" @click="resetUsers"> {{ $t('重置') }} </el-button>
          </div>

          <el-table v-loading="usersLoading" :data="users" stripe>
            <el-table-column prop="id" label="ID" width="60" />
            <el-table-column prop="username" :label="$t('用户名')" />
            <el-table-column :label="$t('真实余额')" width="110" align="right">
              <template #default="{ row }">¥{{ money(row.balance) }}</template>
            </el-table-column>
            <el-table-column :label="$t('分销余额')" width="110" align="right">
              <template #default="{ row }">¥{{ money(row.commission_balance) }}</template>
            </el-table-column>
            <el-table-column :label="$t('管理员')" width="80">
              <template #default="{ row }"><el-tag v-if="row.is_admin" size="small"> {{ $t('是') }} </el-tag></template>
            </el-table-column>
            <el-table-column :label="$t('身份')" width="130" align="center">
              <template #default="{ row }">
                <el-tooltip v-if="!row.is_admin && row.is_svip && row.level === 'guest'"
                            :content="$t('已开启 SVIP，但会员无效/已过期——当前等同游客，无下载/开放平台权限')" placement="top">
                  <el-tag size="small" :type="levelTag(row).type" effect="plain">
                    {{ levelTag(row).text }} ⚠</el-tag>
                </el-tooltip>
                <el-tag v-else size="small" :type="levelTag(row).type" effect="plain">
                  {{ levelTag(row).text }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column :label="$t('SVIP（下载+开放平台）')" width="170" align="center">
              <template #default="{ row }">
                <el-switch v-if="!row.is_admin" v-model="row.is_svip"
                           @change="(v) => toggleSvip(row, v)" />
                <el-tag v-else size="small" type="info" effect="plain"> {{ $t('恒开') }} </el-tag>
              </template>
            </el-table-column>
            <el-table-column :label="$t('状态')" width="90" align="center">
              <template #default="{ row }">
                <el-tooltip v-if="row.is_locked" placement="top"
                            :content="$t('{p0} 由 {p1} 锁定：{p2}', { p0: row.lock_at ? row.lock_at.slice(0, 19) : '', p1: row.lock_by || '—', p2: row.lock_reason || $t('未填原因') })">
                  <el-tag size="small" type="danger" effect="plain"> {{ $t('已锁定') }} </el-tag>
                </el-tooltip>
                <el-tag v-else size="small" type="success" effect="plain"> {{ $t('正常') }} </el-tag>
              </template>
            </el-table-column>
            <el-table-column :label="$t('注册时间')" width="160">
              <template #default="{ row }">
                {{ row.created_at ? row.created_at.slice(0, 19).replace('T', ' ') : '—' }}
              </template>
            </el-table-column>
            <el-table-column :label="$t('操作')" width="260">
              <template #default="{ row }">
                <el-button size="small" type="primary" @click="recharge(row)"> {{ $t('充值') }} </el-button>
                <el-button size="small" @click="changePwd(row)"> {{ $t('改密码') }} </el-button>
                <el-button v-if="row.is_locked" size="small" @click="unlockUser(row)"> {{ $t('解锁') }} </el-button>
                <!-- 管理员不给锁：一次误操作就能把后台自己关在门外 -->
                <el-button v-else-if="!row.is_admin" size="small" type="danger" plain
                           @click="lockUser(row)"> {{ $t('锁定') }} </el-button>
              </template>
            </el-table-column>
            <template #empty> {{ $t('没有符合条件的用户') }} </template>
          </el-table>

          <el-pagination class="u-page" background layout="total, sizes, prev, pager, next, jumper"
            :total="usersTotal" :page-sizes="[10, 20, 50]"
            v-model:current-page="uq.page" v-model:page-size="uq.page_size"
            @current-change="loadUsers" @size-change="searchUsers" />
        </el-card>

        <!-- 锁定日志：只读审计流水。用户来申诉时按用户名一搜，谁在什么时候因为什么锁的、
             当时账上多少钱、有没有退还，都在这张表里。 -->
        <el-dialog v-model="logsOpen" :title="$t('账号锁定日志')" width="900px" top="6vh">
          <div class="u-filter">
            <el-input v-model="lq.q" size="small" clearable :placeholder="$t('用户名（模糊）')"
              style="width:180px" @keyup.enter="searchLogs" @clear="searchLogs" />
            <el-select v-model="lq.action" size="small" style="width:120px" @change="searchLogs">
              <el-option v-for="o in ACTION_OPTIONS" :key="o.value" :label="$t(o.label)" :value="o.value" />
            </el-select>
            <el-button size="small" type="primary" @click="searchLogs"> {{ $t('搜索') }} </el-button>
            <span class="muted"> {{ $t('共') }} {{ logsTotal }} {{ $t('条 · 该表只追加，不可修改或删除') }} </span>
          </div>
          <el-table v-loading="logsLoading" :data="logs" stripe size="small" max-height="52vh">
            <el-table-column :label="$t('时间')" width="150">
              <template #default="{ row }">
                {{ row.created_at ? row.created_at.slice(0, 19).replace('T', ' ') : '—' }}
              </template>
            </el-table-column>
            <el-table-column :label="$t('操作')" width="80" align="center">
              <template #default="{ row }">
                <el-tag size="small" effect="plain" :type="row.action === 'lock' ? 'danger' : 'success'">
                  {{ row.action === 'lock' ? $t('锁定') : $t('解锁') }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column :label="$t('用户')" width="140">
              <template #default="{ row }">{{ row.username }}<span class="muted"> #{{ row.user_id }}</span></template>
            </el-table-column>
            <el-table-column :label="$t('金额变化')" width="190" align="right">
              <template #default="{ row }">
                <span>¥{{ money(row.balance_before + row.commission_before) }}</span>
                <span class="muted"> → </span>
                <span>¥{{ money(row.balance_after + row.commission_after) }}</span>
                <el-tag v-if="row.restored" size="small" type="success" effect="plain"
                        style="margin-left:6px"> {{ $t('已退还') }} </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="operator_name" :label="$t('操作人')" width="110" />
            <el-table-column prop="reason" :label="$t('原因')" show-overflow-tooltip />
            <template #empty> {{ $t('暂无锁定记录') }} </template>
          </el-table>
          <el-pagination class="u-page" background small layout="total, prev, pager, next"
            :total="logsTotal" v-model:current-page="lq.page" :page-size="lq.page_size"
            @current-change="loadLogs" />
        </el-dialog>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<style scoped>
.page-title { margin: 0 0 8px; }
.muted { color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-weight: 400; }

/* 用户管理：筛选栏 + 分页条 */
.u-filter { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.u-sep { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.u-page { margin-top: 12px; justify-content: flex-end; }
@media (max-width: 768px) {
  .u-filter :deep(.el-input), .u-filter :deep(.el-select), .u-filter :deep(.el-date-editor) { width: 100% !important; }
  .u-page { justify-content: flex-start; }
}
.metrics { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 16px; }
.metric { background: #fff; border-radius: var(--radius-lg); padding: 20px; box-shadow: var(--shadow-bottom);
  display: flex; align-items: center; gap: 14px; }
.metric .ic { width: 40px; height: 40px; border-radius: var(--radius-m); display: flex; align-items: center;
  justify-content: center; background: var(--color-fill-primary); color: var(--color-text-secondary); }
.metric.success .ic { background: var(--color-success-bg); color: var(--color-success-normal); }
.metric.info .ic { background: var(--color-info-bg); color: var(--color-info-normal); }
.metric.brand .ic { background: #f1edea; color: var(--color-text-brand); }
.metric .val { font-size: var(--font-size-section-title); font-weight: 600; color: var(--color-text-primary); line-height: 1.2; font-variant-numeric: tabular-nums; }
.metric .lab { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.chart { display: flex; align-items: flex-end; gap: 6px; height: 160px; padding-top: 8px; }
.bar-wrap { flex: 1; display: flex; flex-direction: column; align-items: center; height: 100%; justify-content: flex-end; }
.bar { width: 60%; min-height: 2px; background: var(--primitive-gray-10); border-radius: 4px 4px 0 0; transition: height .3s; }
.bar-wrap:hover .bar { background: var(--color-text-brand); }
.d { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-top: 4px; transform: scale(.85); white-space: nowrap; }

/* 移动端：同 Dashboard 的收入趋势图——日期标签 nowrap，每根柱子最小约 34px，
   运营报表跨度更长，真实数据实测溢出 715px。改成横向滚动、柱宽固定。 */
@media (max-width: 768px) {
  .chart { overflow-x: auto; -webkit-overflow-scrolling: touch; }
  .bar-wrap { flex: 0 0 34px; }
}
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 16px; }
@media (max-width: 768px) { .two { grid-template-columns: 1fr; } }
.ck { padding: 14px 0; border-bottom: 1px solid var(--color-border-primary); }
.ck:last-child { border-bottom: none; }
.ck-head { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }
@media (max-width: 768px) { .ck-head { flex-wrap: wrap; gap: 8px; } .ck-time { margin-left: 0; } }
.ck-name { font-weight: 600; color: var(--color-text-primary); }
.ck-name code { background: var(--color-fill-primary); padding: 1px 6px; border-radius: 4px; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.ck-time { color: var(--color-text-tertiary); font-size: var(--font-size-meta); margin-left: auto; }
.ck-note { color: var(--color-text-tertiary); font-size: var(--font-size-meta); margin: 6px 0 0; }
/* 系统设置：左侧分组导航 + 右侧当前组表单（表单区按规范用灰阶，不上渐变） */
.set-layout { display: grid; grid-template-columns: 232px minmax(0,1fr); gap: 16px; align-items: start; }
/* 栅格项默认 min-width:auto，会把「横向滚动的分组条」撑成内容宽度，
   在 el-tabs__content(overflow:hidden) 里就变成内容被裁掉且滚不到。必须显式归零。 */
.set-layout > * { min-width: 0; }
.set-nav { position: sticky; top: 16px; display: flex; flex-direction: column; gap: 8px; }
.set-nav-list { display: flex; flex-direction: column; gap: 2px; }
.set-nav-item { display: flex; align-items: center; gap: 10px; width: 100%; padding: 10px 12px; min-height: 48px;
  border: none; background: transparent; border-radius: var(--radius-m); cursor: pointer;
  color: var(--color-text-primary); font-size: var(--font-size-menu); font-weight: 500; text-align: left; }
.set-nav-item:hover { background: var(--color-fill-primary); }
.set-nav-item.on { background: var(--color-selected-bg); color: var(--color-selected-text); font-weight: 600; }
.set-nav-item.dim { opacity: .45; }
.set-nav-item .ic { flex: 0 0 24px; color: var(--color-icon-muted); }
.set-nav-item.on .ic { color: var(--color-selected-text); }
.set-nav-item .t { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.set-nav-item .badge { font-size: var(--font-size-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.set-nav-item .badge.warn { color: var(--color-warning-normal); font-weight: 600; }
.set-row { display: flex; align-items: flex-start; gap: 16px; padding: 12px 0; border-bottom: 1px solid var(--color-border-primary); }
.set-row:last-child { border-bottom: none; }
.set-label { flex: 0 0 240px; font-weight: 600; color: var(--color-text-primary); font-size: var(--font-size-label); padding-top: 4px; }
.set-note { color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-weight: 400; margin-top: 4px; }
.set-key { display: block; margin-top: 4px; font-size: var(--font-size-meta); font-weight: 400; color: var(--color-text-tertiary); }
.set-ctrl { flex: 1; max-width: 460px; display: flex; align-items: center; }
.adv-toggle { display: flex; align-items: center; gap: 6px; width: 100%; padding: 10px 0; border: none;
  background: transparent; cursor: pointer; font-size: var(--font-size-meta); font-weight: 600;
  color: var(--color-text-secondary); border-top: 1px solid var(--color-border-primary); }
.adv-toggle .ic { transition: transform .2s; }
.adv-toggle .ic.open { transform: rotate(90deg); }
.set-bar { position: sticky; bottom: 0; display: flex; align-items: center; justify-content: flex-end; gap: 12px;
  margin-top: 8px; padding: 12px 0; background: var(--color-bg-primary, #fff); }
@media (max-width: 768px) {
  .set-layout { grid-template-columns: 1fr; }
  .set-nav { position: static; }
  .set-nav-list { flex-direction: row; overflow-x: auto; padding-bottom: 4px; }
  .set-nav-item { width: auto; flex: 0 0 auto; }
  .set-nav-item .badge { display: none; }
  .set-row { flex-direction: column; gap: 6px; }
  .set-label { flex-basis: auto; }
}
/* 运维面板 */
.op-row { display: flex; align-items: center; gap: 14px; padding: 14px 0; border-bottom: 1px solid var(--color-border-primary); }
.op-row:last-child { border-bottom: none; }
.op-no { flex: 0 0 28px; width: 28px; height: 28px; border-radius: 50%; background: var(--color-fill-primary);
  color: var(--color-text-secondary); display: flex; align-items: center; justify-content: center;
  font-weight: 600; font-size: var(--font-size-meta); font-variant-numeric: tabular-nums; }
.op-main { flex: 1; }
.op-title { font-weight: 600; color: var(--color-text-primary); display: flex; align-items: center; gap: 8px; }
.op-desc { color: var(--color-text-tertiary); font-size: var(--font-size-meta); margin-top: 3px; }
.op-result { font-size: var(--font-size-meta); margin-top: 6px; color: var(--color-text-secondary);
  background: var(--color-fill-primary); border-radius: var(--radius-m); padding: 6px 10px; }
</style>
