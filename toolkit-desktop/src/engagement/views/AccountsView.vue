<script setup>
import { t as uiText } from '../../i18n/index.js'

import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import {
  BadgeCheck,
  CircleAlert,
  CircleHelp,
  KeyRound,
  PauseCircle,
  PlayCircle,
  Plus,
  RotateCcw,
  ShieldAlert,
  ScanLine,
  Trash2,
  Users,
  WalletCards,
} from '../../icons/index.js'

import { LOGIN_STATE_LABELS, useLoginStore } from '../stores/login.js'
import { useEntitlementsStore } from '../stores/entitlements.js'
import LoginQrPanel from '../components/LoginQrPanel.vue'
import ContactCard from '../../components/ContactCard.vue'
import { openExternal } from '../../api.js'
import { useUser } from '../../store.js'
import { openAccountPage as requestAccountPage } from '../api/account-pages.js'
import {
  PLATFORM_LABELS,
  SESSION_STATE_LABELS,
  TRACKED_ACTIONS,
  useAccountsStore,
} from '../stores/accounts.js'

const store = useAccountsStore()
const login = useLoginStore()
const entitlements = useEntitlementsStore()
const user = useUser()
const openingAccountId = ref(null)
const expansionDialogOpen = ref(false)
const RECHARGE_URL = 'https://site.example.invalid/console'

async function openAccountPage(account) {
  openingAccountId.value = account.id
  await guard(() => requestAccountPage(account), uiText("{p0} 的账号页面已打开", { p0: account.displayName }))
  openingAccountId.value = null
}

const loginDialog = reactive({ open: false, platform: 'toutiao', manualName: '', account: null })

function openLoginDialog() {
  loginDialog.open = true
  loginDialog.platform = store.filters.platform || 'toutiao'
  loginDialog.manualName = ''
  loginDialog.account = null
  login.reset()
}

async function startLogin(refreshAccountId = null, loginMode = 'browser') {
  if (refreshAccountId === null && !entitlements.canAdd(loginDialog.platform)) {
    say(uiText("{p0}账号名额已满，请先扩容", { p0: platformLabel(loginDialog.platform) }), 'warning')
    return null
  }
  const session = await login.start({ platform: loginDialog.platform, refreshAccountId, loginMode })
  if (session === null) say(login.error ?? uiText("登录未能启动"), 'error')
}

async function refreshEntitlements() {
  try { await entitlements.load() } catch (_) { /* store displays the error */ }
}

async function confirmExpansion() {
  try {
    await entitlements.purchaseExpansion()
    await user.loadMe().catch(() => {})
    expansionDialogOpen.value = false
    say(uiText("扩容成功，所有平台已各增加 1 个账号名额"), 'success')
  } catch (error) {
    say(error?.status === 0 ? uiText("支付结果暂未确认，请重试查询，同一订单不会重复扣费") : (error?.message ?? uiText("扩容失败")), error?.status === 0 ? 'warning' : 'error')
  }
}

function openRecharge() {
  openExternal(RECHARGE_URL).catch(() => window.open(RECHARGE_URL, '_blank'))
}

function reScan(account) {
  loginDialog.account = account
  loginDialog.open = true
  loginDialog.platform = account.platform
  loginDialog.manualName = account.displayName
  login.reset()
  return startLogin(account.id)
}

async function checkAccount(account) {
  login.reset()
  const result = await login.start({ platform: account.platform, refreshAccountId: account.id, checkOnly: true })
  if (!result) say(login.error ?? uiText("检测无法启动"), 'error')
  else if (result.state === 'waiting_for_user') say(uiText("正在检测 {p0} 的登录状态", { p0: account.displayName }))
}

watch(() => login.session, async (session) => {
  if (!session || !session.refreshAccountId) return
  if (session.checkOnly && ['completed', 'failed'].includes(session.state)) {
    const account = store.accounts.find((row) => row.id === session.refreshAccountId)
    login.reset()
    const generation = login.generation
    await store.load()
    await refreshEntitlements()
    if (login.generation !== generation) return
    if (session.sessionHealth === 'valid') {
      say(session.identityNeedsReview ? session.detail : uiText("检测通过，登录正常"), session.identityNeedsReview ? 'warning' : 'success')
    }
    else {
      say(session.detail || uiText("账号登录异常，请重新登录"), 'warning')
      if (account && ['invalid', 'verification_required'].includes(session.sessionHealth)) await reScan(account)
    }
  } else if (session.state === 'completed') {
    login.reset()
    loginDialog.open = false
    await store.load()
    await refreshEntitlements()
    say(uiText("重新登录成功，原账号已自动更新"), 'success')
  } else if (session.state === 'failed') await store.load()
})

async function finishLogin() {
  const session = await login.complete(loginDialog.manualName)
  if (session === null) {
    say(login.error ?? uiText("账号保存失败"), 'error')
    return
  }
  loginDialog.open = false
  login.reset()
  await store.load()
  await refreshEntitlements()
  say(uiText("账号已保存"), 'success')
}

async function cancelLogin() {
  await login.abort()
  loginDialog.open = false
  login.reset()
}

const dateRange = ref([])
const feedback = reactive({ text: '', tone: 'info' })

const credentialDialog = reactive({
  open: false,
  accountId: null,
  accountName: '',
  value: '',
  saving: false,
})

const deleteDialog = reactive({
  open: false,
  accountId: null,
  accountName: '',
  purgeCredentials: true,
  purgeProfile: false,
})

const SESSION_STATE_META = {
  valid: { type: 'success', icon: BadgeCheck },
  invalid: { type: 'danger', icon: CircleAlert },
  verification_required: { type: 'warning', icon: ShieldAlert },
  unknown: { type: 'info', icon: CircleHelp },
}

const platformOptions = computed(() =>
  Object.entries(PLATFORM_LABELS).map(([value, label]) => ({ value, label })),
)

const hasSelection = computed(() => store.selectedIds.length > 0)

function platformLabel(platform) {
  return uiText(PLATFORM_LABELS[platform] ?? platform)
}

function sessionMeta(state) {
  return SESSION_STATE_META[state] ?? SESSION_STATE_META.unknown
}

/** 日志时间戳是 UTC，界面按本机时区显示到分钟。 */
function formatTimestamp(value) {
  if (!value) return uiText("尚未使用")
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  const pad = (part) => String(part).padStart(2, '0')
  return (
    `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}` +
    ` ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
  )
}

function say(text, tone = 'info') {
  feedback.text = text
  feedback.tone = tone
}

async function guard(action, successText) {
  try {
    const result = await action()
    if (successText) say(successText, 'success')
    return result
  } catch (error) {
    say(error.message ?? uiText("操作失败"), 'error')
    return null
  }
}

function onDateRangeChange(value) {
  dateRange.value = value ?? []
  const [startDate = '', endDate = ''] = value ?? []
  store.setFilter({ startDate, endDate })
}

function onSelectionChange(rows) {
  store.selectedIds = rows.map((row) => row.id)
  store.blocked = []
}

function toggleUsageState(account) {
  const next = account.usageState === 'paused' ? 'enabled' : 'paused'
  const label = next === 'paused' ? uiText("已暂停") : uiText("已恢复")
  return guard(
    () => store.setUsageState(account.id, next),
    `${account.displayName} ${label}`,
  )
}

function openCredentialDialog(account) {
  credentialDialog.open = true
  credentialDialog.accountId = account.id
  credentialDialog.accountName = account.displayName
  credentialDialog.value = ''
}

async function saveCredential() {
  credentialDialog.saving = true
  const result = await guard(async () => {
    const verifyResult = await store.saveCredential(
      credentialDialog.accountId,
      'cookie',
      credentialDialog.value,
    )
    return verifyResult
  })
  credentialDialog.saving = false
  if (result === null) return
  credentialDialog.open = false
  credentialDialog.value = ''
  say(
    result === 'valid'
      ? uiText("凭据已更新并校验通过")
      : uiText("凭据已更新；平台校验尚未接入，登录状态保持未检测"),
    result === 'valid' ? 'success' : 'warning',
  )
}

function clearCredential(account) {
  return guard(
    () => store.clearCredential(account.id, 'cookie'),
    uiText("{p0} 的 Cookie 已清除", { p0: account.displayName }),
  )
}

function openDeleteDialog(account) {
  deleteDialog.open = true
  deleteDialog.accountId = account.id
  deleteDialog.accountName = account.displayName
  deleteDialog.purgeCredentials = true
  deleteDialog.purgeProfile = false
}

async function confirmDelete() {
  const outcome = await guard(() =>
    store.deleteAccount(deleteDialog.accountId, {
      purgeCredentials: deleteDialog.purgeCredentials,
      purgeProfile: deleteDialog.purgeProfile,
    }),
  )
  if (outcome === null) return
  await refreshEntitlements()
  deleteDialog.open = false
  say(
    outcome.purgeProfile
      ? uiText("{p0} 已删除，浏览器 profile {p1} 待清理", { p0: deleteDialog.accountName, p1: outcome.profileRef })
      : uiText("{p0} 已删除，浏览器 profile 保留", { p0: deleteDialog.accountName }),
    'success',
  )
}

async function checkSelection() {
  const result = await guard(() => store.validateSelection())
  if (result === null) return
  if (result.blocked.length === 0) {
    say(uiText("{p0} 个账号可用于本次任务", { p0: result.eligible.length }), 'success')
  } else {
    say(uiText("{p0} 个账号不可用，请先处理", { p0: result.blocked.length }), 'warning')
  }
}

onMounted(async () => {
  login.startPolling()
  await store.load()
  entitlements.setLocalAccounts(store.accounts, store.capacityGroups)
  await refreshEntitlements()
  if (login.active) {
    if (!login.session.checkOnly) {
      loginDialog.account = store.accounts.find((row) => row.id === login.session.refreshAccountId) ?? null
      loginDialog.platform = login.session.platform
      loginDialog.manualName = login.session.displayName || ''
      loginDialog.open = true
    }
    login.syncPolling()
    await login.refreshStatus()
  }
})
watch(
  () => [store.accounts, store.capacityGroups],
  ([accounts, capacityGroups]) => entitlements.setLocalAccounts(accounts, capacityGroups),
  { deep: true },
)
onBeforeUnmount(() => login.stopPolling())
</script>

<template>
  <section class="accounts-view">
    <header class="accounts-view__header">
      <div>
        <h1>{{ $t("账号管理") }}</h1>
        <p>{{ $t("本机账号池共") }} {{ store.accounts.length }} {{ $t("个账号，其中") }} {{ store.pausedCount }} {{ $t("个已暂停。") }}</p>
        <p>{{ $t("互动账号独立于素材采集与发布账号，按当前 Toolkit 账户保存在本机。") }}</p>
      </div>
      <el-button type="primary" size="large" :disabled="login.active || login.busy" @click="openLoginDialog">
        <Plus :size="20" :stroke-width="1.33" aria-hidden="true" />
        <span>{{ $t("新增账号") }}</span>
      </el-button>
    </header>

    <section class="accounts-view__capacity" :aria-label="$t(&quot;账号容量&quot;)">
      <div class="accounts-view__capacity-head">
        <div><h2>{{ $t("账号容量") }}</h2><p>{{ $t("永久额度需在 VIP 有效期内使用；本机旧账号首次使用时会自动认领名额。") }}</p></div>
        <div class="accounts-view__capacity-actions">
          <span>{{ $t("余额 ¥") }}{{ entitlements.balance.toFixed(2) }}</span>
          <el-button v-if="entitlements.lowBalance" @click="openRecharge">{{ $t("去充值") }}</el-button>
          <el-button :disabled="!entitlements.vipActive" @click="expansionDialogOpen = true"><WalletCards :size="20" :stroke-width="1.33" />{{ $t("扩容") }}</el-button>
        </div>
      </div>
      <p v-if="entitlements.error" class="accounts-view__feedback is-error" role="alert">{{ $t(entitlements.error) }}</p>
      <div class="accounts-view__capacity-grid">
        <div v-for="item in entitlements.platforms" :key="item.platform" class="accounts-view__capacity-item">
          <span>{{ $t(platformLabel(item.platform)) }}</span><b>{{ entitlements.platformCapacity(item.platform).used }} / {{ entitlements.platformCapacity(item.platform).limit }}</b>
        </div>
      </div>
      <p class="accounts-view__capacity-price">{{ $t("每组 ¥") }}{{ entitlements.expansionPrice.toFixed(0) }}{{ $t("，为所有平台各增加 1 个账号名额。") }}</p>
    </section>

    <p v-if="store.groups.length" class="accounts-view__groups">
      <span v-for="group in store.groups" :key="group.platform" class="accounts-view__group">
        {{ $t(platformLabel(group.platform)) }} {{ group.total }}
        <template v-if="group.paused">{{ $t("（暂停") }} {{ group.paused }}）</template>
      </span>
    </p>

    <div class="accounts-view__filters">
      <el-select
        :model-value="store.filters.platform"
        :placeholder="$t(&quot;全部平台&quot;)"
        clearable
        :aria-label="$t(&quot;按平台筛选&quot;)"
        @change="store.setFilter({ platform: $event ?? '' })"
      >
        <el-option v-for="item in platformOptions" :key="item.value" :label="$t(item.label)" :value="item.value" />
      </el-select>

      <el-select
        :model-value="store.filters.usageState"
        :placeholder="$t(&quot;全部启停状态&quot;)"
        clearable
        :aria-label="$t(&quot;按启停状态筛选&quot;)"
        @change="store.setFilter({ usageState: $event ?? '' })"
      >
        <el-option :label="$t(&quot;启用中&quot;)" value="enabled" />
        <el-option :label="$t(&quot;已暂停&quot;)" value="paused" />
      </el-select>

      <el-select
        :model-value="store.filters.sessionState"
        :placeholder="$t(&quot;全部登录状态&quot;)"
        clearable
        :aria-label="$t(&quot;按登录状态筛选&quot;)"
        @change="store.setFilter({ sessionState: $event ?? '' })"
      >
        <el-option
          v-for="(label, value) in SESSION_STATE_LABELS"
          :key="value"
          :label="$t(label)"
          :value="value"
        />
      </el-select>

      <el-select
        :model-value="store.filters.tags"
        multiple
        collapse-tags
        :placeholder="$t(&quot;全部标签&quot;)"
        :aria-label="$t(&quot;按标签筛选&quot;)"
        @change="store.setFilter({ tags: $event ?? [] })"
      >
        <el-option v-for="tag in store.knownTags" :key="tag" :label="tag" :value="tag" />
      </el-select>

      <el-date-picker
        :model-value="dateRange"
        type="daterange"
        value-format="YYYY-MM-DD"
        :start-placeholder="$t(&quot;统计开始日期&quot;)"
        :end-placeholder="$t(&quot;统计结束日期&quot;)"
        :aria-label="$t(&quot;统计日期区间&quot;)"
        class="accounts-view__filter-dates"
        @update:model-value="onDateRangeChange"
      />

      <el-input
        :model-value="store.filters.search"
        :placeholder="$t(&quot;搜索昵称、账号 ID 或标签&quot;)"
        clearable
        :aria-label="$t(&quot;搜索账号&quot;)"
        class="accounts-view__filter-search"
        @change="store.setFilter({ search: $event ?? '' })"
      />

      <el-button class="accounts-view__filter-reset" @click="store.resetFilters()">
        <RotateCcw :size="20" :stroke-width="1.33" aria-hidden="true" />
        <span>{{ $t("重置") }}</span>
      </el-button>
    </div>

    <p v-if="feedback.text" class="accounts-view__feedback" :class="`is-${feedback.tone}`" role="status">
      {{ $t(feedback.text) }}
    </p>

    <p v-if="store.error" class="accounts-view__feedback is-error" role="alert">
      {{ $t(store.error) }}
    </p>

    <el-table
      v-loading="store.loading"
      :data="store.accounts"
      row-key="id"
      class="accounts-view__table"
      @selection-change="onSelectionChange"
    >
      <el-table-column type="selection" width="48" fixed="left" />
      <el-table-column :label="$t(&quot;平台&quot;)" width="92">
        <template #default="{ row }">{{ $t(platformLabel(row.platform)) }}</template>
      </el-table-column>
      <el-table-column :label="$t(&quot;账号&quot;)" min-width="180">
        <template #default="{ row }">
          <div class="accounts-view__identity">
            <span class="accounts-view__name">{{ row.displayName }}</span>
            <span class="accounts-view__id">{{ row.platformAccountId ?? $t("未读取到平台标识") }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;标签&quot;)" min-width="140">
        <template #default="{ row }">
          <span v-if="!row.tags.length" class="accounts-view__muted">—</span>
          <el-tag v-for="tag in row.tags" :key="tag" size="small" type="info" class="accounts-view__tag">
            {{ tag }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;启停&quot;)" width="92">
        <template #default="{ row }">
          <el-tag :type="row.usageState === 'paused' ? 'warning' : 'success'" size="small">
            {{ row.usageState === 'paused' ? $t("已暂停") : $t("启用中") }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;登录状态&quot;)" width="118">
        <template #default="{ row }">
          <el-tag :type="sessionMeta(row.sessionState).type" size="small">
            <component
              :is="sessionMeta(row.sessionState).icon"
              :size="20"
              :stroke-width="1.33"
              aria-hidden="true"
            />
            {{ login.session?.checkOnly && login.active && login.session.refreshAccountId === row.id ? $t("检测中…") : $t(SESSION_STATE_LABELS[row.sessionState]) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column v-for="action in TRACKED_ACTIONS" :key="action.key" :label="$t(action.label)" width="76" align="right">
        <template #default="{ row }">
          <span class="accounts-view__metric" :title="$t(&quot;成功 {p0} / 失败 {p1} / 结果未知 {p2}&quot;, { p0: row.stats[action.key]?.succeeded ?? 0, p1: row.stats[action.key]?.failed ?? 0, p2: row.stats[action.key]?.unknown ?? 0 })">
            {{ row.totals[action.key] ?? 0 }}
          </span>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;最近使用&quot;)" width="164">
        <template #default="{ row }">
          <span :class="{ 'accounts-view__muted': !row.lastUsedAt }" :title="row.lastUsedAt ?? ''">
            {{ formatTimestamp(row.lastUsedAt) }}
          </span>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;操作&quot;)" width="520" fixed="right">
        <template #default="{ row }">
          <el-button size="small" :aria-label="`${row.usageState === 'paused' ? $t(&quot;恢复&quot;) : $t(&quot;暂停&quot;)} ${row.displayName}`" @click="toggleUsageState(row)">
            <component
              :is="row.usageState === 'paused' ? PlayCircle : PauseCircle"
              :size="20"
              :stroke-width="1.33"
              aria-hidden="true"
            />
            <span>{{ row.usageState === 'paused' ? $t("恢复") : $t("暂停") }}</span>
          </el-button>
          <el-button size="small" :disabled="login.active || login.busy" :aria-label="$t(&quot;检测 {p0} 登录状态&quot;, { p0: row.displayName })" @click="checkAccount(row)">{{ $t("检测") }}</el-button>
          <el-button size="small" :loading="openingAccountId === row.id" :disabled="login.active || login.busy || openingAccountId !== null" :aria-label="$t(&quot;打开 {p0} 的页面&quot;, { p0: row.displayName })" @click="openAccountPage(row)">{{ $t("打开页面") }}</el-button>
          <el-button size="small" :disabled="login.active || login.busy" :aria-label="$t(&quot;为 {p0} 重新扫码&quot;, { p0: row.displayName })" @click="reScan(row)">
            <ScanLine :size="20" :stroke-width="1.33" aria-hidden="true" />
            <span>{{ $t("重新登录") }}</span>
          </el-button>
          <el-button size="small" :aria-label="$t(&quot;维护 {p0} 的凭据&quot;, { p0: row.displayName })" @click="openCredentialDialog(row)">
            <KeyRound :size="20" :stroke-width="1.33" aria-hidden="true" />
            <span>{{ $t("凭据") }}</span>
          </el-button>
          <el-button size="small" text :disabled="login.active || login.busy" :aria-label="$t(&quot;删除 {p0}&quot;, { p0: row.displayName })" class="accounts-view__danger" @click="openDeleteDialog(row)">
            <Trash2 :size="20" :stroke-width="1.33" aria-hidden="true" />
            <span>{{ $t("删除") }}</span>
          </el-button>
        </template>
      </el-table-column>

      <template #empty>
        <div class="accounts-view__empty">
          <Users :size="20" :stroke-width="1.33" aria-hidden="true" />
          <p>{{ $t("还没有账号。新增账号后，在平台完成扫码登录即可加入账号池。") }}</p>
        </div>
      </template>
    </el-table>

    <footer v-if="hasSelection" class="accounts-view__selection">
      <span>{{ $t("本次使用已选") }} {{ store.selectedIds.length }} {{ $t("个账号（不改变账号的长期启停状态）") }}</span>
      <el-button size="small" @click="checkSelection">{{ $t("校验可用性") }}</el-button>
    </footer>

    <ul v-if="store.blocked.length" class="accounts-view__blocked" :aria-label="$t(&quot;不可用账号&quot;)">
      <li v-for="item in store.blocked" :key="item.accountId">
        <CircleAlert :size="20" :stroke-width="1.33" aria-hidden="true" />
        {{ item.displayName }}：{{ $t(item.message) }}
      </li>
    </ul>

    <section class="accounts-view__business"><h2>{{ $t("大客户与商务合作") }}</h2><p>{{ $t("需要更多账号或定制服务，可通过微信直接沟通。") }}</p><ContactCard compact /></section>

    <el-dialog v-model="expansionDialogOpen" :title="$t(&quot;确认账号扩容&quot;)" width="520px" :close-on-click-modal="false">
      <p class="accounts-view__dialog-note">{{ $t("本次从账户余额支付 ¥") }}{{ entitlements.expansionPrice.toFixed(0) }}{{ $t("，所有平台各增加 1 个账号名额。扩容额度永久保留，但需有效 VIP 才能使用评论工作台。") }}</p>
      <p class="accounts-view__dialog-note">{{ $t("当前余额 ¥") }}{{ entitlements.balance.toFixed(2) }}</p>
      <p v-if="entitlements.error" class="accounts-view__feedback is-error" role="alert">{{ $t(entitlements.error) }}</p>
      <template #footer>
        <el-button @click="expansionDialogOpen = false">{{ $t("取消") }}</el-button>
        <el-button v-if="entitlements.lowBalance" @click="openRecharge">{{ $t("去充值") }}</el-button>
        <el-button type="primary" :loading="entitlements.purchasing" :disabled="entitlements.lowBalance" @click="confirmExpansion">{{ $t("确认支付 ¥") }}{{ entitlements.expansionPrice.toFixed(0) }}</el-button>
      </template>
    </el-dialog>


    <el-dialog
      v-model="loginDialog.open"
      :title="loginDialog.account ? $t(&quot;重新登录 · {p0}&quot;, { p0: loginDialog.account.displayName }) : $t(&quot;新增账号&quot;)"
      width="640px"
      :close-on-click-modal="false"
      @close="cancelLogin"
    >
      <p class="accounts-view__dialog-note">
        {{ $t("系统会打开一个可见的浏览器窗口。请在那个窗口里自己完成扫码或手动登录， 遇到验证码也请自行处理——系统不会代填账号密码，也不会绕过验证。") }}
      </p>

      <el-select
        v-if="login.session === null && !loginDialog.account"
        v-model="loginDialog.platform"
        :aria-label="$t(&quot;选择平台&quot;)"
        class="accounts-view__login-platform"
      >
        <el-option v-for="item in platformOptions" :key="item.value" :label="$t(item.label)" :value="item.value" />
      </el-select>

      <p v-if="login.session" class="accounts-view__login-state" role="status">
        {{ $t(LOGIN_STATE_LABELS[login.session.state] ?? login.session.state) }}
        <template v-if="login.session.detail">（{{ $t(login.session.detail) }}）</template>
      </p>

      <LoginQrPanel
        v-if="login.awaitingUser && !login.session.checkOnly"
        :qr="login.session.qrCode"
        :busy="login.busy"
        :saved-path="login.qrSavedPath"
        @refresh="login.refreshQr()"
        @save="login.exportQr()"
      />

      <p v-if="loginDialog.account" class="accounts-view__dialog-note">{{ $t("请登录原平台账号。确认成功后自动更新，无需再次保存；取消后也可在列表删除账号。") }}</p>
      <template v-if="login.readyToSave && !loginDialog.account">
        <p class="accounts-view__login-identity">
          {{ $t("平台标识：") }}{{ login.session.platformAccountId ?? $t("未读取到") }}
        </p>
        <el-input
          v-model="loginDialog.manualName"
          :placeholder="login.needsManualName ? $t(&quot;未读取到平台标识，请为该账号命名&quot;) : $t(&quot;账号名称&quot;)"
          :aria-label="$t(&quot;账号名称&quot;)"
        />
        <p v-if="login.needsManualName" class="accounts-view__note is-warning">
          {{ $t("没读到稳定的平台标识，必须手动命名，避免和其他账号混在一起。") }}
        </p>
      </template>

      <p v-if="login.error" class="accounts-view__note is-error" role="alert">
        {{ $t(login.error) }}
      </p>

      <template #footer>
        <el-button size="small" @click="cancelLogin">{{ $t("取消") }}</el-button>
        <el-button v-if="login.awaitingUser" size="small" :loading="login.busy" @click="login.recheck()">
          {{ $t("我已登录，立即检测") }}
        </el-button>
        <el-button
          v-if="login.session === null || ['failed', 'aborted'].includes(login.session.state)"
          size="small"
          :loading="login.busy"
          @click="startLogin(loginDialog.account?.id ?? null)"
        >
          {{ $t("打开浏览器登录") }}
        </el-button>
        <el-button
          v-if="login.session === null || ['failed', 'aborted'].includes(login.session.state)"
          size="small"
          type="primary"
          :loading="login.busy"
          @click="startLogin(loginDialog.account?.id ?? null, 'qr')"
        >{{ $t("获取登录二维码") }}</el-button>
        <el-button
          v-else-if="!loginDialog.account"
          size="small"
          type="primary"
          :disabled="!login.readyToSave || (login.needsManualName && !loginDialog.manualName.trim())"
          :loading="login.busy"
          @click="finishLogin"
        >
          {{ $t("保存账号") }}
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="credentialDialog.open" :title="$t(&quot;维护凭据&quot;)" width="520px">
      <p class="accounts-view__dialog-note">
        {{ $t("为") }} {{ credentialDialog.accountName }} {{ $t("更新 Cookie。打开账号页面时会带入保存的 Cookie， 校验通过前旧凭据保持可用。") }}
      </p>
      <el-input
        v-model="credentialDialog.value"
        type="textarea"
        :rows="5"
        :placeholder="$t(&quot;粘贴 Cookie，例如 sessionid=…; key=value&quot;)"
        :aria-label="$t(&quot;凭据内容&quot;)"
      />
      <template #footer>
        <el-button size="small" @click="credentialDialog.open = false">{{ $t("取消") }}</el-button>
        <el-button
          size="small"
          class="accounts-view__danger"
          text
          @click="clearCredential({ id: credentialDialog.accountId, displayName: credentialDialog.accountName })"
        >
          {{ $t("清除现有凭据") }}
        </el-button>
        <el-button
          size="small"
          type="primary"
          :loading="credentialDialog.saving"
          :disabled="!credentialDialog.value.trim()"
          @click="saveCredential"
        >
          {{ $t("保存并校验") }}
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deleteDialog.open" :title="$t(&quot;删除账号&quot;)" width="520px">
      <p class="accounts-view__dialog-note">
        {{ $t("将删除") }} {{ deleteDialog.accountName }}{{ $t("。历史操作日志和统计会保留，用于审计追溯。") }}
      </p>
      <el-checkbox v-model="deleteDialog.purgeCredentials">{{ $t("同时清除该账号的加密凭据") }}</el-checkbox>
      <el-checkbox v-model="deleteDialog.purgeProfile">{{ $t("同时删除该账号的浏览器 profile") }}</el-checkbox>
      <template #footer>
        <el-button size="small" @click="deleteDialog.open = false">{{ $t("取消") }}</el-button>
        <el-button size="small" type="danger" @click="confirmDelete">{{ $t("确认删除") }}</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.accounts-view { display: grid; gap: var(--space-lg); }
.accounts-view__header { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-lg); }
.accounts-view__header h1 { margin: 0 0 var(--space-xs); color: var(--color-text-primary); font-size: var(--font-page-title); font-weight: 700; }
.accounts-view__header p { margin: 0; color: var(--color-text-tertiary); }
.accounts-view__groups { display: flex; flex-wrap: wrap; gap: var(--space-sm); margin: 0; }
.accounts-view__capacity { display: grid; gap: var(--space-md); padding: var(--space-xl); border: 1px solid var(--color-border-secondary); border-radius: var(--radius-lg); background: linear-gradient(135deg, #eff6ff, #f3e8ff); }
.accounts-view__capacity-head { display: flex; justify-content: space-between; align-items: flex-start; gap: var(--space-lg); }
.accounts-view__capacity h2, .accounts-view__business h2 { margin: 0 0 var(--space-xs); font-size:var(--font-card-title); color: var(--color-text-primary); font-weight:600; }
.accounts-view__capacity p, .accounts-view__business > p { margin: 0; color: var(--color-text-tertiary); }
.accounts-view__capacity-actions { display: flex; align-items: center; gap: var(--space-sm); font-variant-numeric: tabular-nums; }
.accounts-view__capacity-grid { display: grid; grid-template-columns: repeat(5, minmax(112px, 1fr)); gap: var(--space-sm); }
.accounts-view__capacity-item { display: flex; justify-content: space-between; gap: var(--space-sm); padding: var(--space-md); border-radius: var(--radius-m); background: rgba(255,255,255,.82); color: var(--color-text-secondary); }
.accounts-view__capacity-item b { color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.accounts-view__capacity-price { font-size: var(--font-meta); }
.accounts-view__business { display: grid; gap: var(--space-sm); }
.accounts-view__group { padding: 2px var(--space-md); border-radius: var(--radius-pill); background: var(--primitive-gray-2); color: var(--color-text-secondary); font-size: var(--font-meta); }
.accounts-view__filters { display: flex; flex-wrap: wrap; gap: var(--space-sm); align-items: center; }
.accounts-view__filters > * { flex: 0 0 auto; width: 168px; }
.accounts-view__filters > .accounts-view__filter-dates { width: 268px; }
.accounts-view__filters > .accounts-view__filter-search { flex: 1 1 220px; width: auto; min-width: 200px; }
.accounts-view__filters > .accounts-view__filter-reset { width: auto; }
.accounts-view__table { border-radius: var(--radius-lg); background: var(--color-fill-white); }
.accounts-view__identity { display: grid; gap: 2px; }
.accounts-view__name { color: var(--color-text-primary); font-weight: 600; }
.accounts-view__id { color: var(--color-text-tertiary); font-size: var(--font-meta); }
.accounts-view__tag { margin-right: var(--space-xs); }
.accounts-view__metric { font-variant-numeric: tabular-nums; font-weight: 600; }
.accounts-view__muted { color: var(--color-text-tertiary); }
.accounts-view__danger { color: var(--color-error-normal); }
.accounts-view__table :deep(.el-table__row .cell) { white-space: nowrap; }
.accounts-view__empty { display: grid; justify-items: center; gap: var(--space-sm); padding: var(--space-2xl); color: var(--color-text-tertiary); }
.accounts-view__selection { display: flex; align-items: center; justify-content: space-between; gap: var(--space-lg); padding: var(--space-md) var(--space-lg); border-radius: var(--radius-m); background: var(--color-info-bg); color: var(--color-text-secondary); }
.accounts-view__blocked { display: grid; gap: var(--space-xs); margin: 0; padding: var(--space-md) var(--space-lg); list-style: none; border-radius: var(--radius-m); background: var(--color-warning-bg); color: var(--color-text-secondary); }
.accounts-view__blocked li { display: flex; align-items: center; gap: var(--space-sm); }
.accounts-view__feedback { margin: 0; padding: var(--space-sm) var(--space-md); border-radius: var(--radius-m); }
.accounts-view__feedback.is-success { background: var(--color-success-bg); color: var(--color-success-normal); }
.accounts-view__feedback.is-error { background: var(--color-error-bg); color: var(--color-error-normal); }
.accounts-view__feedback.is-warning { background: var(--color-warning-bg); color: var(--color-warning-normal); }
.accounts-view__feedback.is-info { background: var(--color-info-bg); color: var(--color-info-normal); }
.accounts-view__login-platform { width: 100%; }
.accounts-view__login-state { margin: 0 0 var(--space-sm); color: var(--color-text-secondary); }
.accounts-view__login-identity { margin: 0 0 var(--space-sm); color: var(--color-text-tertiary); font-size: var(--font-meta); }
.accounts-view__dialog-note { margin: 0 0 var(--space-md); color: var(--color-text-tertiary); }
@media (max-width: 767px) { .accounts-view__header, .accounts-view__capacity-head { flex-direction: column; } .accounts-view__filters > * { min-width: 100%; } .accounts-view__capacity-grid { grid-template-columns: 1fr 1fr; } }
</style>
