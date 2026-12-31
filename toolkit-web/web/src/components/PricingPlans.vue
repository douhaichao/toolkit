<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { Check, Crown, MonitorSmartphone, Infinity as InfinityIcon, FileText } from '../icons/index.js'
import api from '../api'
import { money } from '../money'

const router = useRouter()
const period = ref('monthly')                    // monthly | yearly
const plans = ref([])
const loggedIn = ref(typeof localStorage !== 'undefined' && !!localStorage.getItem('tk'))

// 拉不到接口时的兜底（与后端 DEFAULT_PLANS 一致：仅 免费版 + 全平台VIP 两档）
const FALLBACK_PLANS = [
  { code: 'free', name: '免费版', scope: 'free', monthly_price: 0, yearly_price: 0, monthly_quota: 0, is_unlimited: false },
  { code: 'all', name: '全平台VIP', scope: 'all', monthly_price: 39.9, yearly_price: 399, original_monthly: 59.9, original_yearly: 599, is_unlimited: true },
]

const freePlan = computed(() => plans.value.find((p) => p.scope === 'free') || FALLBACK_PLANS[0])
const allPlan = computed(() => plans.value.find((p) => p.scope === 'all') || FALLBACK_PLANS.find((p) => p.scope === 'all'))

const unit = computed(() => (period.value === 'yearly' ? '/年' : '/月'))
function priceOf(p) { return Number((period.value === 'yearly' ? p.yearly_price : p.monthly_price) || 0) }
function originOf(p) { return Number((period.value === 'yearly' ? p.original_yearly : p.original_monthly) || 0) }
// 年付相较月付 ×12 的省额（营销展示）
const yearSave = computed(() => {
  const p = allPlan.value
  const saved = Number(p.monthly_price || 0) * 12 - Number(p.yearly_price || 0)
  return saved > 0 ? Math.round(saved) : 0
})

const FREE_FEATS = [
  '小红书 / 抖音 / B站 / 快手',
  '按视频地址一键提取口播文案',
  '抖音 / B站 短链自动展开',
  '批量提取任务与历史记录',
  '文案一键复制，随取随用',
  '网页端免安装，手机浏览器也能用',
]
const ALL_FEATS = [
  '已开放平台文案提取（不限次数）',
  '文本解析：上传视频提取文案',
  'web 端 AI 短视频创作：文生视频 / 图生视频 / 文生图 / 图像编辑 / 视频延长',
  '数字人合成 · 视频超清',
  '视频理解 · 标题选题 · 音色库',
  '桌面客户端 · 全流程软件（解析 / 改写 / 合成 / 超清）',
  '优先提取队列',
  '专属技术支持',
]

const ctaTarget = computed(() => (loggedIn.value ? '/console' : '/login'))
function goCTA() { router.push(ctaTarget.value) }
// 开通全平台VIP：已登录→会员页并自动弹开通框；未登录→登录页
function goVip() { router.push(loggedIn.value ? '/console/membership?buy=all' : '/login') }

onMounted(async () => {
  try {
    const rows = (await api.get('/api/plans')).data.rows
    plans.value = Array.isArray(rows) && rows.length ? rows : FALLBACK_PLANS
  } catch (e) { plans.value = FALLBACK_PLANS }
})
</script>

<template>
  <div class="pp">
    <div class="toggle">
      <button :class="{ on: period === 'monthly' }" @click="period = 'monthly'">{{ $t("按月") }}</button>
      <button :class="{ on: period === 'yearly' }" @click="period = 'yearly'">{{ $t("按年 ") }}<em v-if="yearSave">{{ $t("省 ¥") }}{{ yearSave }}</em></button>
    </div>

    <div class="cards">
      <!-- 免费版 -->
      <div class="plan">
        <div class="ic"><FileText :size="22" /></div>
        <div class="plan-name">{{ $t(freePlan.name) }}</div>
        <div class="plan-price"><span class="cur">¥</span><span class="num">0.00</span><span class="unit">{{ $t("/永久") }}</span></div>
        <div class="plan-desc">{{ $t("注册即用，按视频地址提取文案") }}</div>
        <a class="cta cta-outline" @click="goCTA">{{ $t("免费开始") }}</a>
        <ul class="feat">
          <li v-for="f in FREE_FEATS" :key="f"><Check :size="15" /> <span>{{ $t(f) }}</span></li>
        </ul>
        <div class="plan-foot">{{ $t("AI 创作按用量计费；桌面客户端权益以当前会员规则为准。") }}</div>
      </div>

      <!-- 全平台VIP -->
      <div class="plan hot">
        <div class="badge"><Crown :size="12" />{{ $t(" 推荐") }}</div>
        <!-- 顶部两栏：左边价格，右边两块说明。原本说明是横铺在价格下面的，
             卡片变宽后右上角会空一大片，挪过来正好填上，卡片也矮了一截。 -->
        <div class="hot-head">
          <div class="hot-main">
            <div class="ic ic-hot"><Crown :size="22" /></div>
            <div class="plan-name">{{ $t(allPlan.name) }}</div>
            <div class="plan-price">
              <span class="cur">¥</span><span class="num">{{ $t(money(priceOf(allPlan))) }}</span><span class="unit">{{ $t(unit) }}</span>
              <s v-if="originOf(allPlan) > priceOf(allPlan)">¥{{ $t(money(originOf(allPlan))) }}</s>
            </div>
            <div class="unlimited"><InfinityIcon :size="14" />{{ $t(" 已开放平台文案提取不限次") }}</div>
          </div>
          <div class="hot-side">
            <div class="side-block">
              <b>{{ $t("会员权益") }}</b>
              <span>{{ $t("已开放平台文案提取不限次数，并提供相应桌面客户端权益。") }}</span>
            </div>
            <div class="side-block side-desk">
              <b><MonitorSmartphone :size="14" />{{ $t(" 含桌面客户端") }}</b>
              <span>{{ $t("全流程软件使用权：解析 / 改写 / 合成 / 超清。") }}</span>
            </div>
          </div>
        </div>
        <a class="cta cta-dark" @click="goVip">{{ $t("立即开通") }}</a>
        <ul class="feat">
          <li v-for="f in ALL_FEATS" :key="f"><Check :size="15" /> <span>{{ $t(f) }}</span></li>
        </ul>
        <div class="plan-foot">{{ $t("微信支付，付款后自动开通，无需等待人工确认。") }}</div>
      </div>
    </div>

    <p class="note">{{ $t("全平台VIP 提供已开放平台文案提取不限次与相应桌面客户端权益。可按月 ¥") }}{{ $t(money(allPlan.monthly_price)) }}{{ $t(" 或按年 ¥") }}{{ $t(money(allPlan.yearly_price)) }}{{ $t(" 开通，支付方式为微信支付。") }}</p>
    <p class="note note-ai">{{ $t("AI 创作单独计费：文生视频 / 图生视频 / 数字人合成 / 视频超清等按量从钱包余额实时扣、每次生成前明示金额、失败自动退回，需单独充值，与会员订阅相互独立。") }}</p>
  </div>
</template>

<style scoped>
.pp { width: 100%; }
.toggle { display: flex; width: max-content; margin: 0 auto 32px; gap: 4px; padding: 4px;
  background: var(--color-fill-white); border: 1px solid var(--color-border-secondary); border-radius: var(--radius-pill); }
.toggle button { border: none; background: transparent; height: 34px; padding: 0 18px; border-radius: var(--radius-pill);
  font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-secondary); cursor: pointer; }
.toggle button.on { background: var(--color-text-primary); color: #fff; }
.toggle em { font-style: normal; font-size: var(--font-size-meta); opacity: .85; margin-left: 4px; }

/* VIP 那栏条目多、字长，给它更宽的比例，免得每条都折成两行。
   align-items 保持 start：两张卡各自按内容高度收，强行等高会让内容少的那张底部空一块。 */
.cards { display: grid; grid-template-columns: minmax(0, .85fr) minmax(0, 1.15fr); gap: 20px;
  align-items: start; max-width: 980px; margin: 0 auto; }
.plan { position: relative; display: flex; flex-direction: column; background: #fff;
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-lg); padding: 26px 22px; }
.plan.hot { border-color: var(--color-text-primary); box-shadow: var(--shadow-bottom); }
.badge { position: absolute; top: -11px; left: 50%; transform: translateX(-50%);
  display: inline-flex; align-items: center; gap: 4px; background: var(--color-text-primary);
  color: #fff; font-size: var(--font-size-meta); font-weight: 600; padding: 3px 12px; border-radius: var(--radius-pill); white-space: nowrap; }
.ic { width: 44px; height: 44px; display: grid; place-items: center; border-radius: var(--radius-m);
  background: var(--color-fill-primary); color: var(--color-text-secondary); margin-bottom: 14px; }
.ic-hot { background: var(--color-nav-bg); color: var(--color-text-brand); }
.plan-name { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.plan-price { margin: 12px 0 6px; color: var(--color-text-primary); display: flex; align-items: baseline; gap: 2px; }
.plan-price .cur { font-size: var(--font-size-card-title); font-weight: 600; }
.plan-price .num { font-size: var(--font-size-display); font-weight: 600; font-variant-numeric: tabular-nums; line-height: 1; }
.plan-price .unit { font-size: var(--font-size-body); color: var(--color-text-tertiary); }
.plan-price s { margin-left: 8px; font-size: var(--font-size-body); color: var(--color-text-quaternary); font-variant-numeric: tabular-nums; align-self: center; }
.plan-desc { font-size: var(--font-size-meta); color: var(--color-text-secondary); margin-bottom: 12px; min-height: 18px; }
/* 「无限次」卖点强调：渐变小胶囊 + 无穷符号，突出不限次数 */
.unlimited { align-self: flex-start; display: inline-flex; align-items: center; gap: 4px;
  margin: 2px 0 12px; padding: 3px 11px; border-radius: var(--radius-pill);
  font-size: var(--font-size-meta); font-weight: 600; color: #fff; letter-spacing: .3px;
  background: var(--grad-primary); box-shadow: 0 3px 10px rgba(80, 63, 205, .28); }
.unlimited svg { flex-shrink: 0; }
/* VIP 卡顶部两栏：左价格、右两块说明 */
.hot-head { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.12fr);
  gap: 20px; align-items: start; margin-bottom: 16px; }
.hot-main { display: flex; flex-direction: column; min-width: 0; }
.hot-main .unlimited { margin-bottom: 0; }
.hot-side { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.side-block { padding: 10px 12px; border-radius: var(--radius-m);
  background: var(--color-fill-primary); border: 1px solid var(--color-border-primary); }
.side-block b { display: flex; align-items: center; gap: 5px; margin-bottom: 3px;
  font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-primary); }
.side-block span { display: block; font-size: var(--font-size-meta); line-height: 1.55; color: var(--color-text-tertiary); }
.side-block :deep(svg) { flex-shrink: 0; }
.side-desk { background: var(--color-nav-bg); border-color: var(--primitive-light-brown-4); }
.side-desk b { color: var(--color-text-brand); }
.cta { display: inline-flex; align-items: center; justify-content: center; width: 100%; height: 40px;
  border-radius: var(--radius-m); font-size: var(--font-size-body); font-weight: 600; cursor: pointer; border: 1px solid transparent; }
.cta-dark { background: var(--color-text-primary); color: #fff; }
.cta-dark:hover { background: #4b4d52; }
.cta-outline { border-color: var(--color-border-secondary); color: var(--color-text-primary); background: #fff; }
.cta-outline:hover { border-color: var(--color-text-primary); }
.feat { list-style: none; padding: 18px 0 0; margin: 0; display: flex; flex-direction: column; gap: 10px; }
.feat li { display: flex; align-items: flex-start; gap: 8px; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.feat li :deep(svg) { color: var(--color-success-normal); flex-shrink: 0; margin-top: 1px; }
/* margin-top:auto 把这行顶到卡片底部——两卡等高后，短的那张靠它把底部收住 */
.plan-foot { margin-top: auto; padding-top: 18px; font-size: var(--font-size-meta); line-height: 1.6;
  color: var(--color-text-tertiary); }

.note { text-align: center; font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin: 24px auto 0; max-width: 860px; line-height: 1.6; }

@media (max-width: 900px) {
  .cards { grid-template-columns: 1fr; max-width: 420px; margin: 0 auto; }
  .hot-head { grid-template-columns: 1fr; gap: 14px; }
  .hot-main .unlimited { margin-bottom: 2px; }
}

/* 官网蓝白配色：共享会员卡仅在官网主题内覆盖颜色。 */
html.theme-cloud .pp .toggle button.on,
html.theme-cloud .pp .badge,
html.theme-cloud .pp .cta-dark { background: var(--cloud-primary, #2563eb); }
html.theme-cloud .pp .plan.hot { border-color: var(--cloud-primary, #2563eb); }
html.theme-cloud .pp .cta-dark:hover { background: var(--cloud-primary-hover, #1d4ed8); }
html.theme-cloud .pp .cta-outline:hover { border-color: var(--cloud-primary, #2563eb); }
html.theme-cloud .pp .unlimited { box-shadow: 0 3px 10px rgba(37, 99, 235, .28); }
</style>
