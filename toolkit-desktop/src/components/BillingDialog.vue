<template>
  <!-- 余额与账单：凸显当前余额 + 代理模式逐笔扣费明细（什么项目、扣多少、剩多少）。 -->
  <el-dialog v-model="visible" :title="$t(&quot;余额与账单&quot;)" width="720px" :close-on-click-modal="false" @open="reload">
    <div class="bd">
      <!-- 余额凸显区 -->
      <div class="bal-card">
        <div class="bal-main">
          <div class="bal-label"><Wallet :size="20" /> {{ $t("当前余额（代理模式实时扣费从这里扣）") }}</div>
          <div class="bal-num">¥{{ fmt(total) }}</div>
          <div class="bal-sub">{{ $t("充值余额 ¥") }}{{ fmt(balance) }} {{ $t("· 分销余额 ¥") }}{{ fmt(commission) }}</div>
        </div>
        <div class="bal-actions">
          <el-button type="primary" @click="goRecharge">
            <template #icon><ExternalLink :size="20" /></template>{{ $t("去网页端充值") }}
          </el-button>
          <el-button :loading="loading" @click="reload">
            <template #icon><RefreshCw :size="20" /></template>{{ $t("刷新") }}
          </el-button>
        </div>
      </div>

      <el-alert v-if="!official" type="info" :closable="false" show-icon class="bd-tip"
        :title="$t(&quot;当前为「自己的Key · CYOK模式」，AI 生成不扣平台余额&quot;)"
        :description="$t(&quot;切到「设置 · 模型设置 → 官方Key（代理模式）」后，AI 生成按价目实时从上方余额扣费，逐笔记录在下方账单。&quot;)" />

      <!-- 逐笔账单 -->
      <el-table :data="rows" v-loading="loading" size="default" class="bd-table" :empty-text="$t(&quot;暂无扣费记录&quot;)">
        <el-table-column :label="$t(&quot;时间&quot;)" width="150">
          <template #default="{ row }">{{ fmtTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column :label="$t(&quot;项目&quot;)" min-width="170">
          <template #default="{ row }">
            <div class="cell-title">{{ $t(row.title || row.biz) }}</div>
            <div class="cell-sub">{{ row.model }}<template v-if="row.note"> · {{ $t(row.note) }}</template></div>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;金额&quot;)" width="90" align="right">
          <template #default="{ row }">
            <span class="amt" :class="{ back: row.status === 'refunded' }">
              {{ row.status === 'refunded' ? '+' : '-' }}¥{{ fmt(row.status === 'settled' ? row.final_cost : row.amount) }}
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
        <el-table-column :label="$t(&quot;扣后余额&quot;)" width="100" align="right">
          <template #default="{ row }"><span class="num">¥{{ fmt(row.balance_after) }}</span></template>
        </el-table-column>
      </el-table>

      <div class="bd-foot">
        <span class="bd-total">{{ $t("共") }} {{ total_rows }} {{ $t("笔") }}</span>
        <el-pagination layout="prev, pager, next" :total="total_rows" :page-size="pageSize"
          :current-page="page" @current-change="onPage" small background hide-on-single-page />
      </div>
    </div>
  </el-dialog>
</template>

<script setup>
import { t as uiText } from '../i18n/index.js'

import { ref, computed } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { Wallet, RefreshCw, ExternalLink } from '../icons/index.js'
import { api, openExternal } from '../api'
import { isOfficialMode } from '../keyMode'

const props = defineProps({ modelValue: Boolean })
const emit = defineEmits(['update:modelValue'])
const visible = computed({ get: () => props.modelValue, set: (v) => emit('update:modelValue', v) })

const RECHARGE_URL = 'https://site.example.invalid/console'

const STATUS = {
  pending:  { label: '预扣中',  tone: 'warning' },
  settled:  { label: '已结算',  tone: 'success' },
  refunded: { label: '已退款',  tone: 'info' },
}

const loading = ref(false)
const rows = ref([])
const total_rows = ref(0)
const balance = ref(0)
const commission = ref(0)
const total = ref(0)
const page = ref(1)
const pageSize = 10
const official = ref(isOfficialMode())

function fmt(v) { return Number(v || 0).toFixed(2) }
function fmtTime(s) { return String(s || '').replace('T', ' ').slice(0, 16) }

async function reload() {
  official.value = isOfficialMode()
  loading.value = true
  try {
    const d = await api.get('/api/wallet/transactions', { limit: pageSize, offset: (page.value - 1) * pageSize })
    rows.value = d.rows || []
    total_rows.value = d.total || 0
    balance.value = d.balance || 0
    commission.value = d.commission_balance || 0
    total.value = d.total_balance || 0
  } catch (e) {
    ElMessage.error(e.message || uiText("账单加载失败"))
  } finally {
    loading.value = false
  }
}
function onPage(p) { page.value = p; reload() }
function goRecharge() { openExternal(RECHARGE_URL).catch(() => window.open(RECHARGE_URL, '_blank')) }
</script>

<style scoped>
.bal-card {
  display: flex; align-items: center; justify-content: space-between; gap: var(--space-lg);
  padding: var(--space-lg); margin-bottom: var(--space-md);
  border-radius: var(--radius-lg); border: 1px solid var(--color-border-primary);
  background: linear-gradient(135deg, #eff4ff 0%, #f5f0ff 100%);
}
.bal-label { display: flex; align-items: center; gap: 6px; font-size: var(--font-label); color: var(--color-text-secondary); }
.bal-label :deep(svg) { color: #5645a1; }
.bal-num { font-size: 32px; font-weight: 700; color: var(--color-text-primary);
  font-variant-numeric: tabular-nums; margin: 4px 0 2px; }
.bal-sub { font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.bal-actions { display: flex; flex-direction: column; gap: 8px; flex-shrink: 0; }
.bd-tip { margin-bottom: var(--space-md); }
.bd-table { width: 100%; }
.cell-title { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); }
.cell-sub { font-size: var(--font-meta); color: var(--color-text-tertiary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.amt { font-weight: 600; color: var(--color-error-normal, #b53333); font-variant-numeric: tabular-nums; }
.amt.back { color: var(--color-success-normal, #2f7613); }
.num { font-variant-numeric: tabular-nums; }
.bd-foot { display: flex; align-items: center; justify-content: space-between; margin-top: var(--space-md); }
.bd-total { font-size: var(--font-meta); color: var(--color-text-tertiary); }
</style>
