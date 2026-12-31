<template>
  <div class="shell">
    <aside class="sider">
      <div class="logo">
        <BrandLogo :size="28" text :brand="brand" /><span class="brand-purpose">{{ $t("自媒体内容创作与运营工具") }}</span>
      </div>

      <nav class="nav">
        <section v-for="g in navGroups" :key="g.title || 'top'" class="nav-sec">
          <div v-if="g.title" class="sec-head">{{ $t(g.title) }}</div>
          <router-link v-for="it in g.items" :key="it.to" :to="it.to" :title="$t(it.label)" :aria-label="$t(it.label)"
            class="nav-item" :class="[`c-${it.color}`, { active: isNavActive(it), 'is-hero': it.hero }]">
            <span class="ni-tile"><ToolkitIcon :name="navIcon(it.id)" :size="24" :weight="isNavActive(it) ? 'fill' : 'regular'" /></span>
            <span class="ni-copy"><span class="ni-label">{{ $t(it.label) }}</span><small class="ni-summary">{{ $t(it.summary) }}</small></span>
          </router-link>
        </section>
      </nav>

      <div class="sider-foot">
        <!-- 账户速览（常驻左下角）：余额 + 用户等级 + 当前 Key 模式，点击分别进账单 / 模式设置 -->
        <div class="acct-brief">
          <div class="ab-row" @click="onCommand('billing')" :title="$t(&quot;点击查看余额与账单&quot;)">
            <Wallet :size="20" class="ab-ic" />
            <span class="ab-balance">{{ $t("余额 ¥") }}{{ balanceText }}</span>
            <span class="ab-level" :class="user.userLevel">{{ $t(user.userLevelLabel) }}</span>
          </div>
          <div class="ab-row ab-mode" @click="openKeyModeSettings" :title="$t(&quot;点击切换 Key 模式&quot;)">
            <component :is="keyMode === 'official' ? ShieldCheck : KeyRound" :size="20" class="ab-ic" />
            <span>{{ $t(keyModeLabel) }}</span>
          </div>
        </div>

        <!-- 会员临期提醒 + 续费入口：剩余 ≤7 天时高亮引导续费，避免功能中断 -->
        <div v-if="nearExpiry" class="renew-tip" @click="onCommand('subscribe')">
          <div class="renew-ic"><CalendarClock :size="20" /></div>
          <div class="renew-meta">
            <div class="renew-title">{{ $t(membership.daysLeft === 0 ? '会员今天到期' : `会员还有 ${membership.daysLeft} 天到期`) }}</div>
            <div class="renew-sub">{{ membership.expireAt }}{{ $t(" 到期 · 点击续费") }}</div>
          </div>
        </div>

        <div v-if="update.hasUpdate && !update.force" class="update-tip"
          :class="{ ready: update.readyToInstall }" @click="onTipClick">
          <div class="update-ic">
            <ArrowUpCircle :size="20" :class="{ spin: update.downloading }" />
          </div>
          <div class="update-meta">
            <template v-if="update.readyToInstall">
              <div class="update-title">{{ $t("新版本 ") }}{{ update.versionLabel }}{{ $t(" 已就绪") }}</div>
              <div class="update-sub">{{ $t("已下载 · 点击免流量安装") }}</div>
            </template>
            <template v-else-if="update.downloading">
              <div class="update-title">{{ $t("正在下载新版本 ") }}{{ update.versionLabel }}</div>
              <div class="update-sub">{{ $t("完成后可免流量安装") }}</div>
            </template>
            <template v-else>
              <div class="update-title">{{ $t("发现新版本 ") }}{{ update.versionLabel }}</div>
              <div class="update-sub">{{ $t("下载失败 · 点击重试") }}</div>
            </template>
          </div>
        </div>

        <el-popover v-model:visible="popOpen" placement="top-start" trigger="click"
          :width="248" :offset="8" :show-arrow="false" popper-class="user-pop" transition="el-zoom-in-bottom">
          <template #reference>
            <button type="button" class="user" :class="{ open: popOpen }" :aria-label="$t(&quot;账户与设置&quot;)">
              <div class="avatar">{{ initial }}</div>
              <div class="user-meta">
                <div class="user-name">{{ user.me?.username || $t('未登录') }}</div>
                <div class="user-status">
                  <span class="dot" :class="{ vip: membership.isVip }"></span>
                  <span>{{ $t(user.userLevelLabel) }}</span>
                  <span v-if="membership.daysLeft != null" class="muted">{{ $t(" · 剩余") }}{{ membership.daysLeft }}{{ $t("天") }}</span>
                </div>
              </div>
              <ChevronsUpDown :size="20" class="user-caret" />
            </button>
          </template>

          <div class="pop">
            <div class="pop-head">
              <div class="avatar lg">{{ initial }}</div>
              <div class="head-meta">
                <div class="head-name">{{ user.me?.username || $t('未登录') }}</div>
                <div class="head-sub">{{ $t(membership.isVip ? '会员用户' : '普通用户') }}</div>
              </div>
            </div>

            <div class="pop-plan" :class="{ vip: membership.isVip }">
              <div class="plan-badge"><Crown :size="20" /></div>
              <div class="plan-info">
                <div class="plan-name">{{ $t(user.userLevelLabel) }}</div>
                <div class="plan-sub">
                  {{ $t(membership.daysLeft != null ? `剩余 ${membership.daysLeft} 天` : '开通享不限次数') }}
                </div>
              </div>
              <button class="plan-upgrade" @click="onCommand('subscribe')">
                {{ $t(membership.isVip ? '续费' : '升级') }}
              </button>
            </div>

            <!-- 余额与账单：代理模式实时扣费的钱包入口，余额凸显 + 当前 Key 模式一目了然 -->
            <div class="pop-wallet" @click="onCommand('billing')">
              <div class="wallet-ic"><Wallet :size="20" /></div>
              <div class="wallet-info">
                <div class="wallet-name">{{ $t("余额 ¥") }}{{ balanceText }}</div>
                <div class="wallet-sub">{{ $t(keyModeLabel) }}</div>
              </div>
              <span class="wallet-link">{{ $t("账单") }}</span>
            </div>

            <div class="pop-menu">
              <button class="menu-item" @click="onCommand('account')">
                <User :size="20" /><span>{{ $t("个人中心") }}</span>
              </button>
              <button class="menu-item" @click="onCommand('refresh')" :disabled="refreshing">
                <RefreshCw :size="20" :class="{ spin: refreshing }" /><span>{{ $t("刷新账户") }}</span>
              </button>
              <button class="menu-item" @click="onCommand('billing')">
                <Wallet :size="20" /><span>{{ $t("余额与账单") }}</span>
              </button>
              <button class="menu-item" @click="onCommand('redeem')">
                <Ticket :size="20" /><span>{{ $t("兑换码") }}</span>
              </button>
              <button class="menu-item" @click="onCommand('feedback')">
                <MessageSquare :size="20" /><span>{{ $t("用户反馈") }}</span>
              </button>
              <button class="menu-item" @click="onCommand('settings')">
                <Settings :size="20" /><span>{{ $t("设置") }}</span>
              </button>
            </div>

            <div class="pop-divider"></div>

            <button class="menu-item danger" @click="onCommand('logout')">
              <LogOut :size="20" /><span>{{ $t("退出登录") }}</span>
            </button>
          </div>
        </el-popover>
      </div>
    </aside>

    <main class="work">
      <div class="shell-language"><LanguageSwitcher /></div>
      <div v-if="gatedRoute && !user.membershipLoaded" class="gate-loading" v-loading="true" :element-loading-text="$t(&quot;正在校验会员状态…&quot;)" />
      <template v-else>
        <!-- 免费用户：可浏览但只读 —— 顶部横幅说明 + 下方按钮全部锁死（capture 拦截） -->
        <div v-if="freeLocked" class="free-banner">
          <Lock :size="20" />
          <span>{{ $t("当前为") }}<b>{{ $t("免费用户") }}</b>{{ $t("，仅可浏览页面。开通 ") }}<b>VIP</b>{{ $t(" 解锁文本解析、开放平台接口等全部操作；") }}<b>SVIP</b>{{ $t("（管理员后台开通）可下载视频。") }}</span>
          <el-button size="small" type="primary" @click="user.openSubscribe('plans')">
            <template #icon><Crown :size="20" /></template>{{ $t("开通 VIP ") }}</el-button>
          <el-button size="small" :loading="refreshing" @click="onCommand('refresh')">{{ $t("已开通？刷新") }}</el-button>
        </div>
        <div class="route-content" :class="{ 'free-lock': freeLocked }" @click.capture="onFreeClick" @mouseover.capture="onFreeHover">
          <router-view />
        </div>
      </template>
    </main>

    <SubscribeDialog />
    <SettingsDialog v-model="settingsOpen" :section="settingsSection" />
    <FeedbackDialog v-model="feedbackOpen" />
    <BillingDialog v-model="billingOpen" />

    <!-- 强制更新：阻断式弹窗，不可关闭，必须更新才能继续使用 -->
    <el-dialog :model-value="forceShow" :show-close="false" :close-on-click-modal="false"
      :close-on-press-escape="false" width="440px" align-center class="force-update-dialog">
      <div class="fu">
        <div class="fu-ic"><ArrowUpCircle :size="28" /></div>
        <h3 class="fu-title">{{ $t("发现新版本 ") }}{{ update.versionLabel }}</h3>
        <p class="fu-sub">{{ $t("为保证功能正常，请更新到最新版本后继续使用。") }}</p>
        <div v-if="update.notes" class="fu-notes">{{ update.notes }}</div>
        <el-button type="primary" size="large" class="fu-btn"
          :loading="update.downloading || update.installing" @click="installUpdate(true)">
          {{ $t(update.installing ? '正在启动安装…' : (update.downloading ? '正在下载…' : '立即更新')) }}
        </el-button>
        <div v-if="update.error && !update.downloading && !update.installing" class="fu-err">{{ $t(" 下载失败，请检查网络后点「立即更新」重试 ") }}</div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import LanguageSwitcher from '../components/LanguageSwitcher.vue'
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { t } from '../i18n/index.js'
// 功能项的图标随目录一起定义在 navCatalog.js；这里只留 Shell 自身（用户区/弹窗/更新提示）用到的
import { Settings, ChevronsUpDown, MessageSquare, Crown, RefreshCw, Ticket, LogOut, Lock,
  ArrowUpCircle, CalendarClock, Wallet, ShieldCheck, KeyRound, User } from '../icons/index.js'
import { sideMenu } from '../navCatalog'
import { activeModule } from '../../../shared/navigation.mjs'
import { useUser, useUpdate } from '../store'
import { MODE_LABEL, getKeyMode, onKeyModeChanged } from '../keyMode'
import { openModelSettings } from '../uiBus'
import SubscribeDialog from '../components/SubscribeDialog.vue'
import SettingsDialog from '../components/SettingsDialog.vue'
import FeedbackDialog from '../components/FeedbackDialog.vue'
import BillingDialog from '../components/BillingDialog.vue'
import BrandLogo from '../components/BrandLogo.vue'
import ToolkitIcon from '../components/ToolkitIcon.vue'
const navIcon = id => ({ home: 'home', projects: 'Folders', materials: 'download', insights: 'video-insights', human: 'digital-human', ai: 'image', publish: 'publish', engagement: 'engagement' }[id] || 'home')

const route = useRoute()
const router = useRouter()
const user = useUser()
const update = useUpdate()

// 强制更新：有更新且被标记强更 → 弹出阻断式弹窗，必须更新才能继续。
const forceShow = computed(() => update.hasUpdate && update.force)

const popOpen = ref(false)
const refreshing = ref(false)
const settingsOpen = ref(false)
const settingsSection = ref('general')   // 打开设置弹窗时定位到的分区（general | model | about）
const feedbackOpen = ref(false)
const billingOpen = ref(false)
const membership = computed(() => user.membership)
// 余额（/api/me 的合计）与当前 Key 模式：个人中心浮层凸显展示
const balanceText = computed(() => Number(user.me?.total_balance || 0).toFixed(2))
const keyMode = ref(getKeyMode())
const keyModeLabel = computed(() => MODE_LABEL[keyMode.value] || '')
let offKeyMode = null
// 临期（剩余 ≤7 天）：底部展示续费提醒条，引导续费
const nearExpiry = computed(() => membership.value.isVip
  && membership.value.daysLeft != null && membership.value.daysLeft <= 7)

// ── 侧边导航 ─────────────────────────────────────────────────────────────────
// 只放**一级入口**，不再把十几个 AI 工具平铺进来（那样一屏放不下、还得靠折叠救场）。
// 具体功能收进「AI 创作」一个入口，点进去在 Hub 页按素材类型平铺成卡片再选 ——
// 与网页端同一套信息架构。目录定义在 navCatalog.js，侧栏与 Hub 页共用一份。
// 分组标题只做视觉分区、不可折叠：项数已压到个位数，再加折叠只是徒增操作。
// 聚合入口始终可见，素材内部仍按现有下载与平台权益控制。
const navGroups = computed(() => sideMenu())

// 选中判定：一级入口可带 match（如「AI 创作」要认它下面所有工具子路由），
// 否则用户点进「文生视频」后左边没有任何一项高亮，等于不知道自己在哪。
function isNavActive(it) {
  return activeModule('desktop', route.path) === it.id
}

const brand = computed(() => user.config?.brand === 'Toolkit工具平台' ? 'Toolkit' : (user.config?.brand || 'Toolkit'))
const initial = computed(() => (user.me?.username || '?').slice(0, 1).toUpperCase())

// 需要「全平台流程VIP」才能访问的功能路由；设置/反馈为弹窗（不受门禁，便于开通/改密/反馈）。
const GATED = ['home', 'download', 'videototext', 'videotoprompt', 'voicelibrary', 'rewrite', 'upscale',
  'autoproduce', 'texttovideo', 'imagetovideo', 'texttoimage', 'videoextend', 'imageeditor',
  'productimage', 'workbench', 'videowatermark', 'mediatools', 'titletopics']
const gatedRoute = computed(() => GATED.includes(route.name))

// 免费只读锁：免费用户可浏览功能页，但工作区内所有按钮不可点（capture 阶段统一拦截）。
// 侧边栏 / 设置 / 订阅弹窗不在 .work 内，不受影响——保证免费用户能开通、能改密、能反馈。
const freeLocked = computed(() => gatedRoute.value && user.membershipLoaded && user.userLevel === 'free')
function onFreeClick(e) {
  if (!freeLocked.value) return
  const el = e.target instanceof Element ? e.target.closest('button, .el-button') : null
  if (!el) return
  e.preventDefault()
  e.stopPropagation()
  ElMessage.warning('免费用户不可以做任何操作，请先开通 VIP')
}
function onFreeHover(e) {
  if (!freeLocked.value) return
  const el = e.target instanceof Element ? e.target.closest('button, .el-button') : null
  if (el && !el.title) el.title = t('免费用户不可以做任何操作')
}

// 左下角「Key 模式」点击 → 直达「设置 · 模型设置」切换 CYOK / 代理模式
function openKeyModeSettings() { openModelSettings() }

function isActive(to) {
  return route.path === to || route.path.startsWith(to + '/')
}

async function onCommand(cmd) {
  if (cmd === 'refresh') {
    if (refreshing.value) return
    refreshing.value = true
    try {
      await Promise.all([user.loadMe(), user.loadMembership()])
    } catch (_) { /* 忽略：网络异常保持原状 */ }
    refreshing.value = false
    return
  }
  popOpen.value = false
  if (cmd === 'subscribe') user.openSubscribe('plans')
  else if (cmd === 'account') router.push('/account')
  else if (cmd === 'billing') { user.loadMe().catch(() => {}); billingOpen.value = true }
  else if (cmd === 'redeem') user.openSubscribe('redeem')
  else if (cmd === 'settings') { settingsSection.value = 'general'; settingsOpen.value = true }
  else if (cmd === 'feedback') feedbackOpen.value = true
  else if (cmd === 'logout') {
    user.logout()
    router.replace('/login')
  }
}

// 打开设置弹窗：托盘「快捷操作 › 设置」及各功能页「去配置 Key」都经 tk-open-settings 事件到这里，
// detail.section 决定定位到的分区（如功能页传 'model' 直达「模型设置」）。
function openSettingsFromTray(e) {
  settingsSection.value = e?.detail?.section || 'general'
  settingsOpen.value = true
}

// 「余额与账单」全局入口：设置面板（代理模式零配置区）等处经 tk-open-billing 事件打开。
function openBillingFromBus() {
  user.loadMe().catch(() => {})
  billingOpen.value = true
}

// 安装更新：非强制先二次确认；强制直接装。成功后应用会退出并拉起安装程序。
async function installUpdate(force) {
  if (!force) {
    try {
      await ElMessageBox.confirm(
        `新版本 ${update.versionLabel} 已下载完成，立即安装？安装时软件会退出并自动更新。`,
        '安装更新', { confirmButtonText: '立即安装', cancelButtonText: '稍后', type: 'info' })
    } catch (_) { return }
  }
  try {
    await update.install()   // 成功即退出应用
  } catch (e) {
    ElMessage.error('更新失败：' + (e.message || e))
  }
}

// 个人信息区提醒条点击：已就绪→安装；下载中→忽略；失败→重试下载。
function onTipClick() {
  if (update.readyToInstall) installUpdate(false)
  else if (!update.downloading) update.autoDownload()
}

onMounted(() => {
  user.loadConfig()
  user.loadMe().catch(() => {})
  user.loadMembership().catch(() => {})
  update.check()   // 登录后检查更新：非强制后台下载，强制弹阻断窗
  window.addEventListener('tk-open-settings', openSettingsFromTray)
  window.addEventListener('tk-open-billing', openBillingFromBus)
  offKeyMode = onKeyModeChanged(() => { keyMode.value = getKeyMode() })
})

onBeforeUnmount(() => {
  window.removeEventListener('tk-open-settings', openSettingsFromTray)
  window.removeEventListener('tk-open-billing', openBillingFromBus)
  offKeyMode?.()
})
</script>



<style>
/* 用户浮层（teleport 到 body，需非 scoped 才能命中 popper） */
.user-pop.el-popover.el-popper {
  padding: 6px; border-radius: var(--radius-lg);
  border: 1px solid var(--color-border-primary);
  box-shadow: 0 8px 24px rgba(16, 24, 40, .12);
}
.user-pop .pop-head {
  display: flex; align-items: center; gap: var(--space-sm);
  padding: 8px 8px 10px;
}
.user-pop .avatar {
  width: 40px; height: 40px; border-radius: var(--radius-pill);
  background: var(--grad-primary); color: #fff; font-size: 16px;
  display: flex; align-items: center; justify-content: center; font-weight: 600; flex-shrink: 0;
}
.user-pop .head-meta { min-width: 0; }
.user-pop .head-name { font-size: var(--font-menu); font-weight: 500; color: var(--color-text-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.user-pop .head-sub { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 1px; }

.user-pop .pop-plan {
  display: flex; align-items: center; gap: 10px;
  padding: 10px; margin: 2px 2px 6px;
  border-radius: var(--radius-m);
  background: linear-gradient(135deg, #eff4ff 0%, #f5f0ff 100%);
  border: 1px solid var(--color-border-primary);
}
.user-pop .plan-badge {
  width: 30px; height: 30px; border-radius: var(--radius-m);
  display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  background: #eceef2; color: var(--color-text-tertiary);
}
.user-pop .pop-plan.vip .plan-badge { background: var(--grad-primary); color: #fff; box-shadow: var(--grad-shadow); }
.user-pop .plan-info { flex: 1; min-width: 0; }
.user-pop .plan-name { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); }
.user-pop .plan-sub { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 1px; font-variant-numeric: tabular-nums; }
.user-pop .plan-upgrade {
  flex-shrink: 0; border: none; cursor: pointer;
  padding: 6px 14px; border-radius: var(--radius-pill);
  background: var(--grad-primary); color: #fff; font-size: var(--font-label); font-weight: 600;
  box-shadow: var(--grad-shadow); transition: filter .15s ease;
}
.user-pop .plan-upgrade:hover { filter: brightness(1.06); }

/* 余额与账单入口：紧贴套餐卡下方，余额大字凸显，点击进账单 */
.user-pop .pop-wallet {
  display: flex; align-items: center; gap: 10px;
  padding: 10px; margin: 0 2px 6px; cursor: pointer;
  border-radius: var(--radius-m);
  background: var(--color-fill-white, #fff);
  border: 1px solid var(--color-border-primary);
  transition: border-color .15s ease;
}
.user-pop .pop-wallet:hover { border-color: #c7d2fe; }
.user-pop .wallet-ic {
  width: 30px; height: 30px; border-radius: var(--radius-m);
  display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  background: #f1edfb; color: #5645a1;
}
.user-pop .wallet-info { flex: 1; min-width: 0; }
.user-pop .wallet-name { font-size: var(--font-meta); font-weight: 700; color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.user-pop .wallet-sub { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 1px; }
.user-pop .wallet-link { flex-shrink: 0; font-size: var(--font-label); font-weight: 600; color: var(--color-text-brand); }

.user-pop .pop-menu { display: flex; flex-direction: column; gap: 1px; }
.user-pop .menu-item {
  display: flex; align-items: center; gap: 10px; width: 100%;
  padding: 8px 10px; border: none; background: transparent; cursor: pointer;
  border-radius: var(--radius-m); font-size: var(--font-menu); color: var(--color-text-secondary);
  text-align: left; transition: background .15s ease, color .15s ease;
 font-weight: 500;}
.user-pop .menu-item svg { color:var(--color-nav-icon); flex:none; }
.user-pop .menu-item.danger svg { color:var(--color-error-normal); }
.user-pop .menu-item:hover { background: var(--color-list-hover); color: var(--color-text-primary); }
.user-pop .menu-item:disabled { cursor: default; opacity: .7; }
.user-pop .menu-item:disabled:hover { background: transparent; }
.user-pop .menu-item.danger { color: var(--color-error-normal); }
.user-pop .menu-item.danger:hover { background: var(--color-error-bg); color: var(--color-error-normal); }
.user-pop .pop-divider { height: 1px; background: var(--color-border-primary); margin: 5px 6px; }
.user-pop .spin { animation: user-pop-spin .8s linear infinite; }
@keyframes user-pop-spin { to { transform: rotate(360deg); } }

/* 强制更新弹窗（阻断式，无标题栏 / 无关闭） */
.force-update-dialog.el-dialog { border-radius: var(--radius-lg); }
.force-update-dialog .el-dialog__header { display: none; }
.force-update-dialog .el-dialog__body { padding: 24px 24px 22px; }
.force-update-dialog .fu { text-align: center; }
.force-update-dialog .fu-ic {
  width: 60px; height: 60px; border-radius: var(--radius-lg); margin: 0 auto 14px;
  display: flex; align-items: center; justify-content: center;
  background: var(--grad-primary); color: #fff; box-shadow: var(--grad-shadow);
}
.force-update-dialog .fu-title { font-size: var(--font-section-title); line-height: var(--line-section-title); font-weight: 700; color: var(--color-text-primary); margin: 0 0 8px; }
.force-update-dialog .fu-sub { font-size: var(--font-body); font-weight:400; line-height: 1.6; color: var(--color-text-secondary); margin: 0 0 14px; }
.force-update-dialog .fu-notes {
  text-align: left; font-size: var(--font-body); font-weight:400; line-height: 1.7; color: var(--color-text-secondary);
  background: #f6f7f9; border: 1px solid var(--color-border-primary); border-radius: var(--radius-m);
  padding: 10px 12px; margin: 0 0 18px; max-height: 168px; overflow-y: auto; white-space: pre-wrap;
}
.force-update-dialog .fu-btn { width: 100%; }
.force-update-dialog .fu-err { font-size: var(--font-meta); color: var(--color-error-normal); margin-top: 10px; }
</style>



<style scoped>
.shell-language { display: flex; justify-content: flex-end; padding: 8px 24px; background: var(--color-bg-primary, #f8f9fc); }
.shell { display:flex; height:100vh; overflow:hidden; }
.sider { width:var(--sidebar-width); flex-shrink:0; background:var(--color-nav-bg); border-right:1px solid var(--color-border-primary); display:flex; flex-direction:column; padding:24px 12px 12px; }
.logo { display:flex; flex-direction:column; align-items:flex-start; gap:8px; padding:0 8px 24px; }
.brand-purpose { font-size: var(--font-meta); line-height: var(--line-meta); color:var(--color-text-tertiary); }
.nav { display:flex; flex-direction:column; flex:1; overflow-y:auto; min-height:0; padding:2px; gap:8px; }
.nav-sec { display:flex; flex-direction:column; gap:4px; }
.sec-head { padding:12px 10px 4px; font-size: var(--font-meta); color:var(--color-text-tertiary); font-weight:400; }
.nav-item { position:relative; display:flex; align-items:center; min-height:48px; gap:12px; padding:10px 12px; border-radius:12px; color:var(--color-text-primary); text-decoration:none; font-weight:500; transition:background .15s; }
.nav-item:hover { background:#f2eefb; }
.nav-item.active { background:var(--color-selected-bg); color:var(--color-selected-text); font-weight:600; }
.nav-item.active::before { content:''; position:absolute; left:0; top:16px; bottom:16px; width:3px; border-radius:3px; background:#6941c6; }
.ni-tile { width:24px; height:24px; flex:none; display:inline-flex; align-items:center; justify-content:center; color:var(--color-nav-icon); }
.nav-item.active .ni-tile { color:var(--color-selected-text); }
.ni-copy { min-width:0; }
.ni-label { font-size:var(--font-menu); line-height:var(--line-menu); display:block; font-weight:inherit; }
.ni-summary { display:none; }
.sider-foot { border-top:1px solid var(--color-border-primary); padding-top:12px; max-height:45vh; overflow-y:auto; flex-shrink:0; }
.acct-brief { padding:8px; display:flex; flex-direction:column; gap:8px; margin-bottom:8px; }
.ab-row { display:flex; align-items:center; gap:6px; cursor:pointer; font-size: var(--font-meta); line-height: var(--line-meta); }
.ab-row:hover { color:var(--color-selected-text); }
.ab-ic { color:var(--color-nav-icon); flex-shrink:0; }
.ab-balance { color:var(--color-text-primary); font-weight:600; font-variant-numeric:tabular-nums; }
.ab-level { margin-left:auto; font-size: var(--font-meta); border-radius:6px; padding:0 5px; background:#f0ebff; color:#6941c6; }
.ab-mode { color:var(--color-text-tertiary); }
.renew-tip,.update-tip { display:flex; align-items:center; gap:8px; padding:10px 8px; margin-bottom:8px; border-radius:10px; cursor:pointer; background:#eef4ff; }
.renew-tip { background:var(--color-warning-bg); }
.renew-ic,.update-ic { flex:none; color:#6941c6; display:flex; }
.renew-ic { color:var(--color-warning-normal); }
.renew-meta,.update-meta { min-width:0; }
.renew-title,.update-title { font-size: var(--font-meta); font-weight:600; line-height: var(--line-meta); color:var(--color-text-primary); }
.renew-sub,.update-sub { font-size: var(--font-meta); line-height: var(--line-meta); color:var(--color-text-tertiary); }
.user { display:flex; align-items:center; gap:8px; width:100%; padding:8px; border:0; text-align:left; background:transparent; color:inherit; border-radius:12px; cursor:pointer; }
.user:hover,.user.open { background:#f0ebff; }
.avatar { width:36px; height:36px; border-radius:50%; display:flex; align-items:center; justify-content:center; background:#e9dfff; color:#6941c6; font-weight:600; flex:none; }
.user-meta { min-width:0; flex:1; }
.user-name { font-size: var(--font-menu); font-weight: 500; color:var(--color-text-primary); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.user-status { font-size: var(--font-meta); line-height: var(--line-meta); color:var(--color-text-tertiary); display:flex; align-items:center; gap:4px; flex-wrap:wrap; }
.dot { width:6px; height:6px; border-radius:50%; background:#98a2b3; }.dot.vip { background:#6941c6; }
.user-caret { flex:none; color:var(--color-nav-icon); }
.work { flex:1; min-width:0; overflow:auto; background:#fff; }
.route-content { height:100%; min-width:0; }
.gate-loading { height:100%; min-height:320px; }
.free-banner { position:sticky; top:0; z-index:10; display:flex; align-items:center; flex-wrap:wrap; gap:8px; padding:12px 24px; font-size: var(--font-meta); color:var(--color-warning-normal); background:var(--color-warning-bg); border-bottom:1px solid #f5dfae; }
.free-banner span { flex:1; min-width:200px; line-height:22px; }.free-banner :deep(svg) { flex:none; }
.free-lock :deep(.el-button),.free-lock :deep(button) { opacity:.55; cursor:not-allowed !important; }
.spin { animation:tip-spin .8s linear infinite; } @keyframes tip-spin { to { transform:rotate(360deg); } }
@media(max-width:1180px) {
 .sider { width:var(--sidebar-collapsed); padding:24px 12px 12px; }
 .logo { align-items:center; padding:0 0 24px; }.logo :deep(.brand-name),.brand-purpose,.ni-copy,.sec-head,.acct-brief,.user-meta,.user-caret,.renew-meta,.update-meta { display:none; }
 .nav { gap:8px; }.nav-item { justify-content:center; padding:12px; }.nav-sec { gap:8px; }
 .user { justify-content:center; padding:8px 0; }.renew-tip,.update-tip { justify-content:center; min-height:44px; }
}
</style>
