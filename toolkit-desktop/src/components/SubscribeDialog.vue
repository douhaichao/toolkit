<template>
  <el-dialog v-model="visible" :title="$t(&quot;会员开通&quot;)" width="520px" @open="onOpen">
    <el-tabs v-model="tab">
      <!-- ============ 开通套餐（只读展示，支付跳网页完成） ============ -->
      <el-tab-pane :label="$t(&quot;开通套餐&quot;)" name="plans">
        <template #label><span class="tab-label"><Crown :size="20" :weight="tab === 'plans' ? 'fill' : 'regular'" />{{ $t("开通套餐") }}</span></template>
        <div class="period">
          <button class="seg" :class="{ active: period === 'monthly' }" @click="period = 'monthly'">{{ $t("按月") }}</button>
          <button class="seg" :class="{ active: period === 'yearly' }" @click="period = 'yearly'">{{ $t("按年 · 更划算") }}</button>
        </div>

        <div v-loading="loadingPlans" class="plans">
          <div v-for="p in plans" :key="p.code" class="plan">
            <div class="plan-main">
              <div class="plan-name">
                {{ $t(p.name) }}
                <span class="unlimited"><InfinityIcon :size="20" /> {{ $t("无限次") }}</span>
                <el-tag v-if="activeCodes[p.code]" size="small" type="success" effect="light">{{ $t("已开通") }}</el-tag>
                <el-tag v-else-if="p.scope === 'all'" size="small" type="warning" effect="light">{{ $t("含全部平台") }}</el-tag>
              </div>
              <div class="plan-sub">{{ p.scope === 'all' ? $t("所有平台解析 · 不限次数") : $t("该平台不限次数") }}</div>
              <div v-if="activeCodes[p.code]?.expire_at" class="plan-expire">
                {{ $t("当前有效期至") }} {{ fmtDate(activeCodes[p.code].expire_at) }}
              </div>
            </div>
            <div class="plan-price">
              <span class="cur">¥{{ price(p) }}</span>
              <span class="unit">/{{ period === 'yearly' ? $t("年") : $t("月") }}</span>
              <span v-if="origPrice(p)" class="orig">¥{{ origPrice(p) }}</span>
            </div>
          </div>
          <el-empty v-if="!loadingPlans && !plans.length" :description="$t(&quot;暂无可开通套餐&quot;)" :image-size="60" />
        </div>

        <div class="web-note">
          <ShieldCheck :size="20" />
          <span>{{ $t("为保障支付安全，套餐开通 / 续费统一在网页完成；在软件里开通的套餐，网页端同样生效。") }}</span>
        </div>
      </el-tab-pane>

      <!-- ============ 兑换码（服务端校验，无本地逻辑） ============ -->
      <el-tab-pane :label="$t(&quot;兑换码&quot;)" name="redeem">
        <template #label><span class="tab-label"><Ticket :size="20" :weight="tab === 'redeem' ? 'fill' : 'regular'" />{{ $t("兑换码") }}</span></template>
        <div class="redeem">
          <p class="redeem-tip">{{ $t("输入兑换码即可开通对应套餐（囤货 / 企业批量采购分发）。") }}</p>
          <el-input v-model="code" size="large" :placeholder="$t(&quot;请输入兑换码&quot;)" class="selectable"
            maxlength="32" @keyup.enter="doRedeem">
            <template #prefix><Ticket :size="20" /></template>
          </el-input>
          <div v-if="redeemResult" class="redeem-ok">
            <CircleCheck :size="20" /> {{ $t("已开通「") }}{{ $t(redeemResult) }}」
          </div>
        </div>
      </el-tab-pane>
    </el-tabs>

    <template #footer>
      <template v-if="tab === 'plans'">
        <el-button @click="visible = false">{{ $t("关闭") }}</el-button>
        <el-button type="primary" :loading="opening" @click="openWeb">
          <template #icon><ExternalLink :size="20" /></template>
          {{ $t("前往网页开通") }}
        </el-button>
      </template>
      <template v-else>
        <el-button @click="visible = false">{{ $t("取消") }}</el-button>
        <el-button type="primary" :loading="loading === 'redeem'" :disabled="!code.trim()"
          @click="doRedeem">{{ $t("立即兑换") }}</el-button>
      </template>
    </template>
  </el-dialog>
</template>

<script setup>
import { locale as displayLocale } from '../i18n/index.js'
import { createLocaleRequestGuard } from '../i18n/metadata-request.mjs'
import { watch as watchDisplayLocale, onBeforeUnmount as disposeDisplayMetadata } from 'vue'
const displayMetadata = createLocaleRequestGuard(() => displayLocale.value)
disposeDisplayMetadata(() => displayMetadata.dispose())

import { t as uiText } from '../i18n/index.js'

import { ref, computed } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { Ticket, CircleCheck, ExternalLink, ShieldCheck, Crown, Infinity as InfinityIcon } from '../icons/index.js'
import { api, openExternal } from '../api'
import { getBaseUrl } from '../config'
import { useUser } from '../store'

const user = useUser()

const tab = ref('plans')
const period = ref('monthly')
const plans = ref([])
const loadingPlans = ref(false)
const activeCodes = ref({})       // { plan_code: { expire_at } } 当前已开通档位
const loading = ref('')           // '' | 'redeem'
const opening = ref(false)
const code = ref('')
const redeemResult = ref('')

const visible = computed({
  get: () => user.subscribeOpen,
  set: (v) => { user.subscribeOpen = v },
})

function price(p) { return period.value === 'yearly' ? p.yearly_price : p.monthly_price }
function origPrice(p) {
  const o = period.value === 'yearly' ? p.original_yearly : p.original_monthly
  return o && Number(o) > Number(price(p)) ? o : 0
}
function fmtDate(s) { return s ? String(s).replace('T', ' ').slice(0, 16) : '' }

async function onOpen() {
  tab.value = user.subscribeTab || 'plans'
  redeemResult.value = ''
  await loadPlans()
  loadActive()
}

async function loadPlans() {
  const request = displayMetadata.begin()
  loadingPlans.value = true
  try {
    const data = await api.get('/api/plans')
    if (!request.isCurrent()) return
    // 桌面端只提供「全平台流程VIP」：过滤掉免费档与单平台档，仅展示 scope==='all'
    plans.value = (data.rows || []).filter((p) => p.scope === 'all')
  } catch (e) {
    if (!request.isCurrent()) return
    plans.value = []
    ElMessage.error(e.message || uiText("套餐加载失败"))
  } finally {
    if (request.isCurrent()) loadingPlans.value = false
  }
}

watchDisplayLocale(displayLocale, () => { if (visible.value) loadPlans() })

async function loadActive() {
  try {
    const data = await api.get('/api/entitlements')
    const map = {}
    for (const r of data.rows || []) {
      if (r.plan_code && r.plan_code !== 'free') {
        map[r.plan_code] = { expire_at: r.expire_at }
      }
    }
    activeCodes.value = map
  } catch (_) { activeCodes.value = {} }
}

// 支付/开通一律在网页完成：用系统浏览器打开会员中心，桌面端不承载任何计费逻辑。
async function openWeb() {
  opening.value = true
  try {
    await openExternal(getBaseUrl() + '/console/membership')
    ElMessage.success(uiText("已在浏览器打开开通页面，支付完成后回到软件点「刷新账户」即可"))
    visible.value = false
  } catch (e) {
    ElMessage.error(uiText("打开网页失败：") + (e.message || e))
  } finally {
    opening.value = false
  }
}

async function doRedeem() {
  const c = code.value.trim().toUpperCase()
  if (!c) return
  loading.value = 'redeem'
  try {
    const data = await api.post('/api/redeem', { code: c })
    const name = data.entitlement?.plan_name || data.plan_code || uiText("套餐")
    redeemResult.value = `${name} · ${data.period === 'yearly' ? uiText("年付") : uiText("月付")}`
    ElMessage.success(data.message || uiText("兑换成功"))
    code.value = ''
    await user.loadMe(); loadActive()
  } catch (e) {
    ElMessage.error(e.message || uiText("兑换失败"))
  } finally {
    loading.value = ''
  }
}
</script>

<style scoped>
.tab-label { display:inline-flex; align-items:center; gap:8px; }
.tab-label svg { color:var(--color-nav-icon); }
:deep(.el-tabs__item.is-active) .tab-label svg { color:var(--color-selected-text); }
.period { display: flex; gap: var(--space-sm); margin-bottom: var(--space-md); }
.seg {
  flex: 1; height: 40px; border-radius: var(--radius-m);
  border: 1px solid var(--color-border-secondary); background: var(--color-fill-white);
  color: var(--color-text-secondary); font-size: var(--font-label); font-weight: 600; cursor: pointer;
}
.seg:hover { border-color: var(--primitive-gray-8); }
.seg.active { background: var(--color-selected-bg); border-color: #d6c8f2; color: var(--color-selected-text); }

.plans { display: flex; flex-direction: column; gap: var(--space-sm); max-height: 320px; overflow-y: auto; }
.plan {
  display: flex; align-items: center; justify-content: space-between; gap: var(--space-md);
  padding: var(--space-md) var(--space-lg); border-radius: var(--radius-m);
  border: 1px solid var(--color-border-secondary); background: var(--color-fill-white);
}
.plan-main { min-width: 0; }
.plan-name { font-size: var(--font-card-title); line-height: var(--line-card-title); font-weight: 600; color: var(--color-text-primary); display: flex; align-items: center; gap: var(--space-sm); flex-wrap: wrap; }
/* 「无限次」卖点强调：实心品牌蓝胶囊（弹窗主按钮已是渐变，避免堆叠渐变故用纯色） */
.unlimited { display: inline-flex; align-items: center; gap: 3px; padding: 2px 8px;
  border-radius: var(--radius-pill); font-size: var(--font-meta); font-weight: 700; color: #fff;
  background: #2563eb; box-shadow: 0 2px 6px rgba(37, 99, 235, .28); }
.unlimited svg { flex-shrink: 0; }
.plan-sub { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 2px; }
.plan-expire { font-size: var(--font-meta); color: var(--color-success-normal); margin-top: 2px; }
.plan-price { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.plan-price .cur { font-size: 20px; font-weight: 700; color: var(--color-text-primary); }
.plan-price .unit { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.plan-price .orig { display: block; font-size: var(--font-meta); color: var(--color-text-quaternary); text-decoration: line-through; }

.web-note {
  display: flex; align-items: flex-start; gap: 8px; margin-top: var(--space-md);
  padding: 10px 12px; border-radius: var(--radius-m); font-size: var(--font-meta); line-height: 1.5;
  color: var(--color-info-normal, #2c84db); background: var(--color-info-bg, #eef5fd);
  border: 1px solid var(--color-info-normal, #2c84db);
}
.web-note svg { flex: none; margin-top: 1px; }

.redeem { padding: var(--space-sm) 0; }
.redeem-tip { font-size: var(--font-meta); color: var(--color-text-tertiary); margin: 0 0 var(--space-md); }
.redeem-ok { display: flex; align-items: center; gap: 6px; margin-top: var(--space-md); font-size: var(--font-meta); color: var(--color-success-normal); }
</style>
