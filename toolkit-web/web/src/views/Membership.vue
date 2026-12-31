<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from '../i18n/messages.js'
import { Crown, Infinity as InfinityIcon, CalendarClock, Ticket } from '../icons/index.js'
import api, { apiErr } from '../api'
import { useUser } from '../store'
import { useIsMobile } from '../useMobile'

const rows = ref([])
const isMobile = useIsMobile()
const store = useUser()
const route = useRoute()

// —— 兑换码 ——
const redeemCode = ref('')
const redeeming = ref(false)
async function loadRecords() {
  try { rows.value = (await api.get('/api/membership-records')).data.rows || [] } catch (e) {}
}
async function doRedeem() {
  const c = redeemCode.value.trim().toUpperCase()
  if (!c) return
  redeeming.value = true
  try {
    const d = (await api.post('/api/redeem', { code: c })).data
    ElMessage.success(d.message || '兑换成功')
    redeemCode.value = ''
    loadRecords()
  } catch (e) { ElMessage.error(apiErr(e, '兑换失败')) } finally { redeeming.value = false }
}
const TOOL_NAME = {
  'video-download': '历史专属权益', xhs: '小红书下载', douyin: '抖音下载',
  bilibili: 'B站下载', kuaishou: '快手下载', tiktok: 'TikTok 下载', all: '全平台VIP',
}
const toolName = (t) => TOOL_NAME[t] || t
const planName = (row) => row.tool === 'video-download' ? '历史专属权益' : row.plan_name
const fmt = (s) => (s ? s.slice(0, 16).replace('T', ' ') : '—')

// 距到期天数（null=无到期/永久，负=已过期）
function daysLeft(expire) {
  if (!expire) return null
  return Math.ceil((new Date(expire.replace(' ', 'T')) - new Date()) / 86400000)
}
function tagType(d) { if (d === null) return 'success'; if (d < 0) return 'info'; if (d <= 3) return 'danger'; if (d <= 7) return 'warning'; return 'success' }
function leftText(d) { if (d === null) return '永久'; if (d < 0) return '已过期'; if (d === 0) return '今天到期'; return `剩 ${d} 天` }

// 汇总：按产品取「最新一条」记录 = 该产品当前状态（含到期）。rows 已按 id 倒序。
const latestByTool = computed(() => {
  const m = {}
  for (const r of rows.value) if (!m[r.tool]) m[r.tool] = r
  return m
})
const allPass = computed(() => latestByTool.value['all'] || null)                     // 全平台通票（总）
const productPasses = computed(() =>                                                   // 各单产品
  Object.values(latestByTool.value).filter((r) => r.tool !== 'all')
    .sort((a, b) => (daysLeft(b.expire_at) ?? 1e9) - (daysLeft(a.expire_at) ?? 1e9)))

onMounted(() => {
  loadRecords()
  // 从落地页/首页「开通全平台VIP」带 ?buy=all 进入时，自动弹出开通框
  if (route.query.buy === 'all') store.openPlan()
})
</script>

<template>
  <div class="wrap">
    <!-- ===== 兑换码 ===== -->
    <el-card class="redeem-card">
      <template #header><b>{{ $t("兑换码") }}</b><span class="muted">{{ $t("有兑换码？输入即可开通对应套餐") }}</span></template>
      <div class="redeem-row">
        <el-input v-model="redeemCode" :placeholder="$t(&quot;请输入兑换码&quot;)" maxlength="32"
          class="redeem-input" @keyup.enter="doRedeem">
          <template #prefix><Ticket :size="15" /></template>
        </el-input>
        <el-button type="primary" :loading="redeeming" :disabled="!redeemCode.trim()" @click="doRedeem">{{ $t("立即兑换") }}</el-button>
      </div>
    </el-card>

    <!-- ===== 汇总：一眼看懂 ===== -->
    <el-card class="summary">
      <template #header><b>{{ $t("我的会员") }}</b><span class="muted">{{ $t("全平台通票 + 各产品各自到期") }}</span></template>

      <!-- 总：全平台VIP -->
      <div class="all-pass" :class="{ off: !allPass || daysLeft(allPass.expire_at) < 0 }">
        <div class="ap-left">
          <div class="ap-name"><InfinityIcon :size="16" />{{ $t(" 全平台VIP") }}<span class="ap-tip">{{ $t("一张通票覆盖全部产品") }}</span></div>
          <div class="ap-exp" v-if="allPass">{{ $t("到期 ") }}{{ $t(fmt(allPass.expire_at)) }}</div>
          <div class="ap-exp" v-else>{{ $t("未开通") }}</div>
        </div>
        <div class="ap-right">
          <el-tag :type="allPass ? tagType(daysLeft(allPass.expire_at)) : 'info'" effect="dark" round>
            {{ $t(allPass ? leftText(daysLeft(allPass.expire_at)) : '未开通') }}
          </el-tag>
          <el-button type="primary" size="small" @click="store.openPlan()">
            <Crown :size="14" style="margin-right:4px;vertical-align:-2px" />{{ $t(allPass ? '续费全平台VIP' : '开通全平台VIP') }}
          </el-button>
        </div>
      </div>

      <!-- 各产品单独到期 -->
      <div class="ptitle">{{ $t("各产品会员") }}</div>
      <div v-if="productPasses.length" class="grid">
        <div v-for="p in productPasses" :key="p.tool" class="pcard" :class="{ off: daysLeft(p.expire_at) < 0 }">
          <div class="pc-head">
            <span class="pc-name"><Crown :size="13" /> {{ $t(toolName(p.tool)) }}</span>
            <el-tag :type="tagType(daysLeft(p.expire_at))" size="small">{{ $t(leftText(daysLeft(p.expire_at))) }}</el-tag>
          </div>
          <div class="pc-plan">{{ $t(planName(p)) }} · {{ $t(p.period === 'yearly' ? '年付' : '月付') }}</div>
          <div class="pc-exp"><CalendarClock :size="12" />{{ $t(" 到期 ") }}{{ $t(fmt(p.expire_at)) }}</div>
        </div>
      </div>
      <div v-else class="none">{{ $t("暂无单产品会员") }}</div>
    </el-card>

    <!-- ===== 明细流水 ===== -->
    <el-card>
      <template #header><b>{{ $t("开通记录") }}</b><span class="muted">{{ $t("每次开通 / 续费一条") }}</span></template>

      <el-table v-if="!isMobile" :data="rows" stripe>
        <el-table-column :label="$t(&quot;产品&quot;)" width="140">
          <template #default="{ row }"><Crown :size="13" style="vertical-align:-2px;color:var(--color-text-brand)" /> {{ $t(toolName(row.tool)) }}</template>
        </el-table-column>
        <el-table-column :label="$t(&quot;套餐&quot;)" width="120"><template #default="{ row }">{{ $t(planName(row)) }}</template></el-table-column>
        <el-table-column :label="$t(&quot;周期&quot;)" width="80"><template #default="{ row }">{{ $t(row.period === 'yearly' ? '年付' : '月付') }}</template></el-table-column>
        <el-table-column :label="$t(&quot;类型&quot;)" width="80"><template #default="{ row }">{{ $t(row.action === 'renew' ? '续费' : '新开') }}</template></el-table-column>
        <el-table-column :label="$t(&quot;生效时间&quot;)" width="150"><template #default="{ row }">{{ $t(fmt(row.start_at)) }}</template></el-table-column>
        <el-table-column :label="$t(&quot;到期时间&quot;)" width="150"><template #default="{ row }">{{ $t(fmt(row.expire_at)) }}</template></el-table-column>
        <el-table-column :label="$t(&quot;状态&quot;)" width="90">
          <template #default="{ row }">
            <el-tag :type="daysLeft(row.expire_at) >= 0 || daysLeft(row.expire_at) === null ? 'success' : 'info'" size="small">
              {{ $t((daysLeft(row.expire_at) >= 0 || daysLeft(row.expire_at) === null) ? '有效中' : '已过期') }}
            </el-tag>
          </template>
        </el-table-column>
        <template #empty><div class="none">{{ $t("暂无会员记录，开通任意产品套餐后会显示在这里") }}</div></template>
      </el-table>

      <!-- 移动端卡片 -->
      <div v-else class="cards">
        <div v-if="!rows.length" class="none">{{ $t("暂无会员记录") }}</div>
        <div v-for="(row, i) in rows" :key="i" class="mcard">
          <div class="mc-top">
            <span class="mc-title"><Crown :size="13" style="vertical-align:-2px;color:var(--color-text-brand)" /> {{ $t(toolName(row.tool)) }} · {{ $t(planName(row)) }}</span>
            <el-tag :type="tagType(daysLeft(row.expire_at))" size="small">{{ $t(leftText(daysLeft(row.expire_at))) }}</el-tag>
          </div>
          <div class="mc-meta"><span>{{ $t(row.period === 'yearly' ? '年付' : '月付') }}</span><span>{{ $t(row.action === 'renew' ? '续费' : '新开') }}</span></div>
          <div class="mc-time">{{ $t("到期 ") }}{{ $t(fmt(row.expire_at)) }}（{{ $t(fmt(row.start_at)) }}{{ $t(" 起）") }}</div>
        </div>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.wrap { display: flex; flex-direction: column; gap: 16px; }
.muted { color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-weight: 400; margin-left: 8px; }
.redeem-row { display: flex; gap: 10px; align-items: center; }
.redeem-input { max-width: 360px; }
.none { text-align: center; color: var(--color-text-tertiary); padding: 20px 0; }

/* 总：全平台通票 */
.all-pass { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 16px 18px;
  border-radius: var(--radius-lg); background: var(--color-nav-bg); border: 1px solid var(--color-border-secondary); }
.all-pass.off { background: var(--color-fill-primary); }
.ap-name { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-size-body); color: var(--color-text-primary); }
.ap-tip { font-weight: 400; font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-left: 4px; }
.ap-exp { margin-top: 6px; font-size: var(--font-size-meta); color: var(--color-text-secondary); font-variant-numeric: tabular-nums; }
.ap-right { display: flex; flex-direction: column; align-items: flex-end; gap: 8px; flex-shrink: 0; }

/* 各产品 */
.ptitle { margin: 18px 0 10px; font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-secondary); }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.pcard { padding: 14px; border: 1px solid var(--color-border-secondary); border-radius: var(--radius-lg); background: var(--color-fill-white); }
.pcard.off { opacity: .6; }
.pc-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.pc-name { display: flex; align-items: center; gap: 5px; font-weight: 600; font-size: var(--font-size-body); color: var(--color-text-primary); }
.pc-name svg { color: var(--color-text-brand); }
.pc-plan { margin-top: 8px; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.pc-exp { display: flex; align-items: center; gap: 5px; margin-top: 4px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }

/* 移动端明细卡片 */
.cards { display: flex; flex-direction: column; }
.mcard { padding: 14px 0; border-bottom: 1px solid var(--color-border-primary); }
.mcard:last-child { border-bottom: none; }
.mc-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.mc-title { font-weight: 600; color: var(--color-text-primary); font-size: var(--font-size-body); word-break: break-word; }
.mc-meta { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 6px; color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.mc-time { margin-top: 6px; color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-variant-numeric: tabular-nums; }
</style>
