<script setup>
import { t as uiText } from '../../i18n/index.js'

import { computed, onMounted, reactive, ref } from 'vue'
import { Download, RotateCcw } from '../../icons/index.js'

import { PLATFORM_LABELS, TRACKED_ACTIONS, useAccountsStore } from '../stores/accounts.js'
import { RESULT_LABELS, RESULT_TONE, useAuditStore } from '../stores/audit.js'
import { useRouter } from 'vue-router'
import { stageExistingEngagementContext } from '../context.js'
import { creationEnabled } from '../../../../toolkit-web/web/src/creation/features.mjs'

const store = useAuditStore()
const router=useRouter()
function openContext(context){stageExistingEngagementContext(context.contextId);router.push('/engagement/interaction')}
function openProject(context){if(creationEnabled&&context.projectId)router.push(`/projects/${context.projectId}`)}
const accounts = useAccountsStore()

const dateRange = ref([])
const feedback = reactive({ text: '', tone: 'info' })

const RESULT_ORDER = ['succeeded', 'failed', 'skipped', 'cancelled', 'unknown']

function platformLabel(platform) {
  return uiText(PLATFORM_LABELS[platform] ?? platform)
}

function actionLabel(action) {
  return uiText(TRACKED_ACTIONS.find((item) => item.key === action)?.label ?? action)
}

/** 日志时间戳是 UTC，界面按本机时区显示到秒。 */
function formatTimestamp(value) {
  if (!value) return '—'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  const pad = (part) => String(part).padStart(2, '0')
  return (
    `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}` +
    ` ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}:${pad(parsed.getSeconds())}`
  )
}

function formatDuration(ms) {
  if (ms === null || ms === undefined) return '—'
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`
}

const platformOptions = computed(() =>
  Object.entries(PLATFORM_LABELS).map(([value, label]) => ({ value, label })),
)

const accountOptions = computed(() =>
  accounts.accounts.map((account) => ({ value: account.id, label: account.displayName })),
)

function onDateRangeChange(value) {
  dateRange.value = value ?? []
  const [startDate = '', endDate = ''] = value ?? []
  store.setFilter({ startDate, endDate })
}

function resetAll() {
  dateRange.value = []
  feedback.text = ''
  return store.resetFilters()
}

async function exportCsv() {
  const result = await store.exportCsv()
  if (result === null) {
    feedback.text = store.error ?? uiText("导出失败")
    feedback.tone = 'error'
    return
  }
  feedback.text = uiText("已导出 {p0} 条记录到 {p1}", { p0: result.rows, p1: result.path })
  feedback.tone = 'success'
}

onMounted(async () => {
  await accounts.load()
  await store.load()
})
</script>

<template>
  <section class="audit-view">
    <header class="audit-view__header">
      <div>
        <h1>{{ $t("操作日志") }}</h1>
        <p>{{ $t("每一次真实的平台操作都在这里，记录写入后不可修改，也不会包含任何凭据。") }}</p>
      </div>
      <div class="audit-view__header-actions">
        <el-button :loading="store.loading" @click="store.load()">
          <RotateCcw :size="20" :stroke-width="1.33" aria-hidden="true" />
          <span>{{ $t("刷新") }}</span>
        </el-button>
        <el-button type="primary" :loading="store.exporting" @click="exportCsv">
          <Download :size="20" :stroke-width="1.33" aria-hidden="true" />
          <span>{{ $t("导出当前结果") }}</span>
        </el-button>
      </div>
    </header>

    <p v-if="feedback.text" class="audit-view__feedback" :class="`is-${feedback.tone}`">
      {{ $t(feedback.text) }}
    </p>
    <p v-if="store.error" class="audit-view__feedback is-error">{{ $t(store.error) }}</p>

    <!-- 4.3 总数与结果明细，口径与下面的筛选完全一致 -->
    <section v-if="store.stats" class="audit-view__stats">
      <article v-for="item in TRACKED_ACTIONS" :key="item.key" class="audit-view__stat">
        <h2>{{ $t(item.label) }}</h2>
        <p class="audit-view__stat-total">{{ store.stats.actions[item.key]?.total ?? 0 }}</p>
        <dl class="audit-view__stat-detail">
          <div v-for="result in RESULT_ORDER" :key="result">
            <dt>{{ $t(RESULT_LABELS[result]) }}</dt>
            <dd>{{ store.stats.actions[item.key]?.[result] ?? 0 }}</dd>
          </div>
        </dl>
      </article>
    </section>

    <div class="audit-view__filters">
      <el-select
        :model-value="store.filters.platform"
        :placeholder="$t(&quot;全部平台&quot;)"
        clearable
        :aria-label="$t(&quot;按平台筛选&quot;)"
        @change="store.setFilter({ platform: $event ?? '' })"
      >
        <el-option
          v-for="option in platformOptions"
          :key="option.value"
          :label="$t(option.label)"
          :value="option.value"
        />
      </el-select>
      <el-select
        :model-value="store.filters.accountId"
        :placeholder="$t(&quot;全部账号&quot;)"
        clearable
        filterable
        :aria-label="$t(&quot;按账号筛选&quot;)"
        @change="store.setFilter({ accountId: $event ?? null })"
      >
        <el-option
          v-for="option in accountOptions"
          :key="option.value"
          :label="option.label"
          :value="option.value"
        />
      </el-select>
      <el-select
        :model-value="store.filters.action"
        :placeholder="$t(&quot;全部动作&quot;)"
        clearable
        :aria-label="$t(&quot;按动作筛选&quot;)"
        @change="store.setFilter({ action: $event ?? '' })"
      >
        <el-option
          v-for="item in TRACKED_ACTIONS"
          :key="item.key"
          :label="$t(item.label)"
          :value="item.key"
        />
      </el-select>
      <el-select
        :model-value="store.filters.result"
        :placeholder="$t(&quot;全部状态&quot;)"
        clearable
        :aria-label="$t(&quot;按结果筛选&quot;)"
        @change="store.setFilter({ result: $event ?? '' })"
      >
        <el-option
          v-for="result in RESULT_ORDER"
          :key="result"
          :label="$t(RESULT_LABELS[result])"
          :value="result"
        />
      </el-select>
      <el-date-picker
        class="audit-view__filter-dates"
        :model-value="dateRange"
        type="daterange"
        value-format="YYYY-MM-DD"
        :start-placeholder="$t(&quot;开始日期&quot;)"
        :end-placeholder="$t(&quot;结束日期&quot;)"
        :aria-label="$t(&quot;按日期区间筛选&quot;)"
        @update:model-value="onDateRangeChange"
      />
      <el-button class="audit-view__filter-reset" text @click="resetAll">{{ $t("清空筛选") }}</el-button>
    </div>

    <el-table :data="store.logs" class="audit-view__table" :empty-text="$t(&quot;还没有操作记录&quot;)">
      <el-table-column :label="$t(&quot;时间&quot;)" width="180">
        <template #default="{ row }">
          <span class="audit-view__metric">{{ formatTimestamp(row.occurredAt) }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;平台&quot;)" width="110">
        <template #default="{ row }">{{ $t(platformLabel(row.platform)) }}</template>
      </el-table-column>
      <el-table-column prop="accountLabel" :label="$t(&quot;账号&quot;)" min-width="140" />
      <el-table-column :label="$t(&quot;动作&quot;)" width="90">
        <template #default="{ row }">{{ $t(actionLabel(row.action)) }}</template>
      </el-table-column>
      <el-table-column :label="$t(&quot;结果&quot;)" width="110">
        <template #default="{ row }">
          <el-tag :type="RESULT_TONE[row.result]" size="small">
            {{ $t(RESULT_LABELS[row.result] ?? row.result) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;互动来源&quot;)" min-width="150">
        <template #default="{ row }"><template v-if="row.engagementContext"><el-button text @click="openContext(row.engagementContext)">{{ $t("查看上下文修订") }} {{ row.engagementContext.contextRevision }}</el-button><el-button v-if="creationEnabled && row.engagementContext.projectId" text @click="openProject(row.engagementContext)">{{ $t("作品 #") }}{{ row.engagementContext.projectId }}</el-button></template><span v-else>{{ $t("未关联") }}</span></template>
      </el-table-column>
      <el-table-column :label="$t(&quot;耗时&quot;)" width="90">
        <template #default="{ row }">
          <span class="audit-view__metric">{{ formatDuration(row.durationMs) }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;说明&quot;)" min-width="220">
        <template #default="{ row }">
          <span v-if="row.errorMessage" class="audit-view__detail">{{ $t(row.errorMessage) }}</span>
          <span v-else-if="row.errorCode" class="audit-view__muted">{{ row.errorCode }}</span>
          <span v-else class="audit-view__muted">—</span>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      v-if="store.total > store.filters.limit"
      layout="total, prev, pager, next"
      :total="store.total"
      :page-size="store.filters.limit"
      :current-page="store.page"
      @current-change="store.setPage($event)"
    />
  </section>
</template>

<style scoped>
.audit-view { display: grid; gap: var(--space-lg); }
.audit-view__header { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-lg); }
.audit-view__header h1 { margin: 0 0 var(--space-xs); color: var(--color-text-primary); font-size: var(--font-page-title); font-weight: 700; }
.audit-view__header p { margin: 0; color: var(--color-text-tertiary); }
.audit-view__header-actions { display: flex; gap: var(--space-sm); }
.audit-view__stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-md); }
.audit-view__stat { padding: var(--space-lg); border-radius: var(--radius-lg); background: var(--color-fill-white); box-shadow: var(--shadow-bottom); }
.audit-view__stat h2 { margin: 0; color: var(--color-text-tertiary); font-size: var(--font-meta); font-weight: 600; }
.audit-view__stat-total { margin: var(--space-xs) 0 var(--space-md); color: var(--color-text-primary); font-size: 28px; font-weight: 700; font-variant-numeric: tabular-nums; }
.audit-view__stat-detail { display: flex; flex-wrap: wrap; gap: var(--space-sm) var(--space-md); margin: 0; }
.audit-view__stat-detail div { display: flex; gap: 4px; font-size: var(--font-meta); }
.audit-view__stat-detail dt { color: var(--color-text-tertiary); }
.audit-view__stat-detail dd { margin: 0; color: var(--color-text-secondary); font-variant-numeric: tabular-nums; font-weight: 600; }
.audit-view__filters { display: flex; flex-wrap: wrap; gap: var(--space-sm); align-items: center; }
.audit-view__filters > * { flex: 0 0 auto; width: 160px; }
.audit-view__filters > .audit-view__filter-dates { width: 268px; }
.audit-view__filters > .audit-view__filter-reset { width: auto; }
.audit-view__table { border-radius: var(--radius-lg); background: var(--color-fill-white); }
.audit-view__metric { font-variant-numeric: tabular-nums; }
.audit-view__muted { color: var(--color-text-tertiary); }
.audit-view__detail { color: var(--color-text-secondary); }
.audit-view__feedback { margin: 0; padding: var(--space-sm) var(--space-md); border-radius: var(--radius-m); word-break: break-all; }
.audit-view__feedback.is-success { background: var(--color-success-bg); color: var(--color-success-normal); }
.audit-view__feedback.is-error { background: var(--color-error-bg); color: var(--color-error-normal); }
.audit-view__feedback.is-warning { background: var(--color-warning-bg); color: var(--color-warning-normal); }
.audit-view__feedback.is-info { background: var(--color-info-bg); color: var(--color-info-normal); }
@media (max-width: 1023px) { .audit-view__stats { grid-template-columns: 1fr; } }
@media (max-width: 767px) {
  .audit-view__header { flex-direction: column; }
  .audit-view__filters > * { width: 100%; }
}
</style>
