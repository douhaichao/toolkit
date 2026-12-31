<script setup>
import { ref, computed, onMounted } from 'vue'
import { TrendingUp, UserPlus, Download, Users, Wallet, Film } from '../icons/index.js'
import api from '../api'
import { money, yuan } from '../money'

const ov = ref({})
const rows = ref([])
const days = ref(14)

async function load() {
  try {
    ov.value = (await api.get('/api/admin/stats/overview')).data
    rows.value = (await api.get('/api/admin/stats/daily', { params: { days: days.value } })).data.rows || []
  } catch (e) {}
}
onMounted(load)

const cards = computed(() => [
  { label: '今日收入', value: yuan(ov.value.today_income), icon: TrendingUp, tone: 'success' },
  { label: '今日注册', value: ov.value.today_users ?? 0, icon: UserPlus, tone: 'info' },
  { label: '今日导出', value: ov.value.today_exports ?? 0, icon: Download, tone: 'brand' },
  { label: '累计收入', value: yuan(ov.value.total_income), icon: Wallet, tone: 'default' },
  { label: '总用户数', value: ov.value.total_users ?? 0, icon: Users, tone: 'default' },
  { label: '累计导出', value: ov.value.total_exports ?? 0, icon: Film, tone: 'default' },
])
const maxIncome = computed(() => Math.max(1, ...rows.value.map((r) => r.income)))
</script>

<template>
  <div>
    <h2 class="page-title">{{ $t("数据看板") }}</h2>

    <div class="metrics">
      <div v-for="c in cards" :key="c.label" class="metric" :class="c.tone">
        <div class="ic"><component :is="c.icon" :size="20" /></div>
        <div>
          <div class="val">{{ $t(c.value) }}</div>
          <div class="lab">{{ $t(c.label) }}</div>
        </div>
      </div>
    </div>

    <el-card style="margin-top:16px">
      <template #header>
        <span>{{ $t("运营趋势") }}</span>
        <el-radio-group v-model="days" size="small" style="float:right" @change="load">
          <el-radio-button :value="7">{{ $t("近7天") }}</el-radio-button>
          <el-radio-button :value="14">{{ $t("近14天") }}</el-radio-button>
          <el-radio-button :value="30">{{ $t("近30天") }}</el-radio-button>
        </el-radio-group>
      </template>

      <!-- 收入趋势（轻量柱状） -->
      <div class="chart">
        <div v-for="r in rows" :key="r.date" class="bar-wrap" :title="$t(r.date + ' ' + yuan(r.income))">
          <div class="bar" :style="{ height: (r.income / maxIncome * 100) + '%' }" />
          <div class="d">{{ $t(r.date.slice(5)) }}</div>
        </div>
      </div>

      <el-table :data="[...rows].reverse()" stripe style="margin-top:12px">
        <el-table-column :formatter="(_row, _column, value) => $t(value)" prop="date" :label="$t(&quot;日期&quot;)" width="140" />
        <el-table-column :label="$t(&quot;收入(元)&quot;)" align="right">
          <template #default="{ row }">¥{{ $t(money(row.income)) }}</template>
        </el-table-column>
        <el-table-column :formatter="(_row, _column, value) => $t(value)" prop="new_users" :label="$t(&quot;新增注册&quot;)" align="right" />
        <el-table-column :formatter="(_row, _column, value) => $t(value)" prop="exports" :label="$t(&quot;导出次数&quot;)" align="right" />
      </el-table>
    </el-card>
  </div>
</template>

<style scoped>
.page-title { margin: 0 0 16px; }
.metrics { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 16px; }
.metric { background: #fff; border-radius: var(--radius-lg); padding: 20px; box-shadow: var(--shadow-bottom);
  display: flex; align-items: center; gap: 14px; }
.metric .ic { width: 40px; height: 40px; border-radius: var(--radius-m); display: flex; align-items: center;
  justify-content: center; background: var(--color-fill-primary); color: var(--color-text-secondary); }
.metric.success .ic { background: var(--color-success-bg); color: var(--color-success-normal); }
.metric.info .ic { background: var(--color-info-bg); color: var(--color-info-normal); }
.metric.brand .ic { background: #f1edea; color: var(--color-text-brand); }
.metric .val { font-size: var(--font-size-section-title); font-weight: 600; color: var(--color-text-primary); line-height: 1.2; }
.metric .lab { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.chart { display: flex; align-items: flex-end; gap: 6px; height: 160px; padding-top: 8px; }
.bar-wrap { flex: 1; display: flex; flex-direction: column; align-items: center; height: 100%; justify-content: flex-end; }
.bar { width: 60%; min-height: 2px; background: var(--primitive-gray-10); border-radius: 4px 4px 0 0; transition: height .3s; }
.bar-wrap:hover .bar { background: var(--color-text-brand); }
.d { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-top: 4px; transform: scale(.85); white-space: nowrap; }

/* 移动端：柱子底下的日期标签是 nowrap，每根最小约 34px，一个月的数据在窄屏放不下
   （真实数据实测溢出 169px）。压扁到看不清不如让它横滑，柱宽固定、标签保持可读。 */
@media (max-width: 768px) {
  .chart { overflow-x: auto; -webkit-overflow-scrolling: touch; }
  .bar-wrap { flex: 0 0 34px; }
}
</style>
