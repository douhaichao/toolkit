<script setup>
// 余额与账单：凸显当前余额 + 代理模式（官方Key）逐笔扣费明细。
// 数据源 /api/wallet/transactions（读取时服务端会对滞留预扣做惰性对账）。
import { ref, onMounted } from 'vue'
import { Wallet, RefreshCw } from '../icons/index.js'
import { ElMessage } from '../i18n/messages.js'
import api, { apiErr } from '../api'
import { useIsMobile } from '../useMobile'
import RechargeDialog from '../components/RechargeDialog.vue'

const isMobile = useIsMobile()
const loading = ref(false)
const rechargeVisible = ref(false)
const emit = defineEmits(['paid'])
const rows = ref([])
const total = ref(0)
const balance = ref(0)
const commission = ref(0)
const totalBalance = ref(0)
const page = ref(1)
const pageSize = 20

const STATUS = {
  pending:  { label: '预扣中', tone: 'warning' },
  settled:  { label: '已结算', tone: 'success' },
  refunded: { label: '已退款', tone: 'info' },
}

function fmt(v) { return Number(v || 0).toFixed(2) }
function amountOf(row) { return row.status === 'settled' ? row.final_cost : row.amount }

async function load() {
  loading.value = true
  try {
    const { data } = await api.get('/api/wallet/transactions',
      { params: { limit: pageSize, offset: (page.value - 1) * pageSize } })
    rows.value = data.rows || []
    total.value = data.total || 0
    balance.value = data.balance || 0
    commission.value = data.commission_balance || 0
    totalBalance.value = data.total_balance || 0
  } catch (e) {
    ElMessage.error(apiErr(e, '账单加载失败'))
  } finally {
    loading.value = false
  }
}
function onPage(p) { page.value = p; load() }
function onPaid() { load(); emit('paid') }
onMounted(load)
</script>

<template>
  <div>
    <!-- 余额凸显卡 -->
    <el-card class="bal-card" shadow="never">
      <div class="bal-wrap">
        <div class="bal-main">
          <div class="bal-label"><Wallet :size="15" />{{ $t(" 当前余额") }}</div>
          <div class="bal-num">¥{{ $t(fmt(totalBalance)) }}</div>
          <div class="bal-sub">{{ $t("充值余额 ¥") }}{{ $t(fmt(balance)) }}{{ $t(" · 分销余额 ¥") }}{{ $t(fmt(commission)) }}</div>
        </div>
        <div class="bal-actions">
          <el-button type="primary" @click="rechargeVisible = true">{{ $t("去充值") }}</el-button>
          <el-button :loading="loading" @click="load">
            <template #icon><RefreshCw :size="14" /></template>{{ $t("刷新 ") }}</el-button>
        </div>
      </div>
      <div class="bal-note">{{ $t("桌面端「官方Key · 代理模式」的 AI 调用按价目实时从此余额扣费；任务失败会自动原路退回。") }}</div>
    </el-card>

    <el-card shadow="never">
      <template #header><b>{{ $t("消费账单") }}</b></template>

      <el-table v-if="!isMobile" :data="rows" v-loading="loading" stripe>
        <el-table-column :formatter="(_row, _column, value) => $t(value)" prop="created_at" :label="$t(&quot;时间&quot;)" width="170" />
        <el-table-column :label="$t(&quot;项目&quot;)" min-width="200">
          <template #default="{ row }">
            <div class="cell-title">{{ $t(row.title || row.biz) }}</div>
            <div class="cell-sub">{{ row.model }}<template v-if="row.note"> · {{ $t(row.note) }}</template></div>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;金额&quot;)" width="100" align="right">
          <template #default="{ row }">
            <span class="amt" :class="{ back: row.status === 'refunded' }">
              {{ $t(row.status === 'refunded' ? '+' : '-') }}¥{{ $t(fmt(amountOf(row))) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;状态&quot;)" width="96">
          <template #default="{ row }">
            <el-tag size="small" effect="light" :type="STATUS[row.status]?.tone || 'info'">
              {{ $t(STATUS[row.status]?.label || row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;扣后余额&quot;)" width="110" align="right">
          <template #default="{ row }"><span class="num">¥{{ $t(fmt(row.balance_after)) }}</span></template>
        </el-table-column>
        <template #empty><div class="empty">{{ $t("暂无扣费记录（仅代理模式的调用会产生账单）") }}</div></template>
      </el-table>

      <!-- 移动端卡片列表 -->
      <div v-else class="cards" v-loading="loading">
        <div v-if="!rows.length" class="empty">{{ $t("暂无扣费记录") }}</div>
        <div v-for="row in rows" :key="row.id" class="ucard">
          <div class="uc-top">
            <span class="uc-title">{{ $t(row.title || row.biz) }}</span>
            <span class="amt" :class="{ back: row.status === 'refunded' }">
              {{ $t(row.status === 'refunded' ? '+' : '-') }}¥{{ $t(fmt(amountOf(row))) }}
            </span>
          </div>
          <div class="uc-meta">
            <el-tag size="small" effect="light" :type="STATUS[row.status]?.tone || 'info'">
              {{ $t(STATUS[row.status]?.label || row.status) }}
            </el-tag>
            <span>{{ row.model }}</span>
            <span>{{ $t("余额 ¥") }}{{ $t(fmt(row.balance_after)) }}</span>
          </div>
          <div class="uc-time">{{ $t(row.created_at) }}</div>
        </div>
      </div>

      <div class="foot">
        <span class="foot-total">{{ $t("共 ") }}{{ $t(total) }}{{ $t(" 笔") }}</span>
        <el-pagination layout="prev, pager, next" :total="total" :page-size="pageSize"
          :current-page="page" @current-change="onPage" background hide-on-single-page />
      </div>
    </el-card>
    <RechargeDialog v-model="rechargeVisible" @paid="onPaid" />
  </div>
</template>

<style scoped>
.bal-card { margin-bottom: 16px; }
.bal-wrap { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.bal-label { display: flex; align-items: center; gap: 6px; font-size: var(--font-size-label); color: var(--color-text-secondary); }
.bal-label :deep(svg) { color: var(--color-text-brand); }
.bal-num { font-size: var(--font-size-display); font-weight: 600; color: var(--color-text-primary); font-variant-numeric: tabular-nums; margin: 4px 0 2px; }
.bal-sub { font-size: var(--font-size-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.bal-actions { display: flex; gap: 8px; }
.bal-note { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--color-border-primary);
  font-size: var(--font-size-meta); color: var(--color-text-tertiary); line-height: 1.6; }

.cell-title { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-primary); }
.cell-sub { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.amt { font-weight: 600; color: var(--color-error-normal, #b53333); font-variant-numeric: tabular-nums; }
.amt.back { color: var(--color-success-normal, #2f7613); }
.num { font-variant-numeric: tabular-nums; }
.empty { text-align: center; color: var(--color-text-tertiary); padding: 20px 0; }
/* 合计文字 + 分页器一行放不下时换行（窄屏实测溢出 29px），不要硬挤在一行 */
.foot { display: flex; align-items: center; justify-content: space-between;
  flex-wrap: wrap; gap: 10px; margin-top: 14px; }
.foot-total { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }

.cards { display: flex; flex-direction: column; }
.ucard { padding: 14px 0; border-bottom: 1px solid var(--color-border-primary); }
.ucard:last-child { border-bottom: none; }
.uc-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.uc-title { font-weight: 600; color: var(--color-text-primary); font-size: var(--font-size-body); word-break: break-word; }
.uc-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-top: 6px; color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.uc-time { margin-top: 6px; color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-variant-numeric: tabular-nums; }
</style>
