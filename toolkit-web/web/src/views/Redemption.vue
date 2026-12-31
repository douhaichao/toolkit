<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { Ticket, Copy, Download as DownloadIcon, Ban } from '../icons/index.js'
import api, { apiErr } from '../api'

/* ---------- 套餐（仅用于列表里把历史 plan_code 显示成套餐名） ---------- */
const plans = ref([])
async function loadPlans() {
  try { plans.value = (await api.get('/api/admin/plans')).data.rows || [] } catch (e) {}
}
const planNameMap = computed(() => Object.fromEntries(plans.value.map((p) => [p.code, p.name])))

/* 2026-07 起唯一付费档位：全平台VIP（plan_code='all'），生成时写死，不再选择 */
const VIP_PLAN_CODE = 'all'
const VIP_PLAN_NAME = '全平台VIP'

/* ---------- 批量生成 ---------- */
const form = ref({ plan_code: VIP_PLAN_CODE, period: 'monthly', count: 10, redeem_deadline: '', note: '' })
const generating = ref(false)
const generated = ref([])         // 最近一次生成的码
async function generate() {
  const count = Number(form.value.count)
  if (!(count >= 1 && count <= 1000)) { ElMessage.warning('数量需在 1 - 1000'); return }
  generating.value = true
  try {
    const body = {
      plan_code: form.value.plan_code,
      period: form.value.period,
      count,
      redeem_deadline: form.value.redeem_deadline || null,
      note: form.value.note || '',
    }
    const d = (await api.post('/api/admin/redemption/batch', body)).data
    generated.value = d.codes || []
    ElMessage.success(`已生成 ${d.count} 个兑换码`)
    loadList()
  } catch (e) { ElMessage.error(apiErr(e, '生成失败')) } finally { generating.value = false }
}

const generatedText = computed(() => generated.value.join('\n'))
async function copyCodes() {
  try { await navigator.clipboard.writeText(generatedText.value); ElMessage.success('已复制到剪贴板') }
  catch (_) { ElMessage.warning('复制失败，请手动选择文本') }
}
function exportCodes() {
  const blob = new Blob([generatedText.value], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `兑换码-${VIP_PLAN_NAME}-${PERIOD_LABEL[form.value.period] || form.value.period}-${generated.value.length}个.txt`
  a.click()
  URL.revokeObjectURL(url)
}

/* ---------- 列表与统计 ---------- */
const rows = ref([])
const stats = ref({ unused: 0, used: 0, disabled: 0 })
const filterStatus = ref('')
const STATUS_LABEL = { unused: '未使用', used: '已使用', disabled: '已停用' }
const STATUS_TYPE = { unused: 'success', used: 'info', disabled: 'warning' }
const PERIOD_LABEL = { monthly: '月付', yearly: '年付' }
async function loadList() {
  try {
    const params = {}
    if (filterStatus.value) params.status = filterStatus.value
    const d = (await api.get('/api/admin/redemption', { params })).data
    rows.value = d.rows || []
    stats.value = d.stats || { unused: 0, used: 0, disabled: 0 }
  } catch (e) {}
}
async function disableCode(code) {
  try { await api.post(`/api/admin/redemption/${encodeURIComponent(code)}/disable`); ElMessage.success('已停用'); loadList() }
  catch (e) { ElMessage.error(apiErr(e, '停用失败')) }
}

onMounted(() => { loadPlans(); loadList() })
</script>

<template>
  <div class="page">
    <header class="head">
      <h2 class="title"><Ticket :size="20" />{{ $t(" 兑换码") }}</h2>
      <p class="subtitle">{{ $t("批量生成兑换码，用于囤货 / 企业批量采购分发；兑换即开通对应套餐。") }}</p>
    </header>

    <!-- 批量生成 -->
    <el-card class="card" shadow="never">
      <div class="card-title">{{ $t("批量生成") }}</div>
      <div class="gen-grid">
        <div class="field">
          <label>{{ $t("套餐档位") }}</label>
          <div class="fixed-plan">{{ $t(VIP_PLAN_NAME) }}</div>
        </div>
        <div class="field">
          <label>{{ $t("时长") }}</label>
          <el-select v-model="form.period">
            <el-option :label="$t(&quot;月付&quot;)" value="monthly" />
            <el-option :label="$t(&quot;年付&quot;)" value="yearly" />
          </el-select>
        </div>
        <div class="field">
          <label>{{ $t("数量") }}</label>
          <el-input-number v-model="form.count" :min="1" :max="1000" />
        </div>
        <div class="field">
          <label>{{ $t("兑换截止（选填）") }}</label>
          <el-date-picker v-model="form.redeem_deadline" type="date" :placeholder="$t(&quot;不限&quot;)"
            value-format="YYYY-MM-DD" />
        </div>
        <div class="field grow">
          <label>{{ $t("备注（选填）") }}</label>
          <el-input v-model="form.note" maxlength="64" :placeholder="$t(&quot;如：闲鱼渠道 / 某企业采购&quot;)" />
        </div>
      </div>
      <div class="gen-actions">
        <el-button type="primary" :loading="generating" @click="generate">{{ $t("生成兑换码") }}</el-button>
      </div>

      <div v-if="generated.length" class="generated">
        <div class="generated-head">
          <span>{{ $t("本次生成 ") }}{{ $t(generated.length) }}{{ $t(" 个（请及时复制/导出保存）") }}</span>
          <div class="generated-btns">
            <el-button size="small" @click="copyCodes"><Copy :size="14" />{{ $t(" 复制") }}</el-button>
            <el-button size="small" @click="exportCodes"><DownloadIcon :size="14" />{{ $t(" 导出 txt") }}</el-button>
          </div>
        </div>
        <el-input type="textarea" :rows="6" :model-value="generatedText" readonly class="codes-box" />
      </div>
    </el-card>

    <!-- 列表 -->
    <el-card class="card" shadow="never">
      <div class="list-head">
        <div class="card-title">{{ $t("兑换码列表") }}</div>
        <div class="stats">
          <el-tag type="success" effect="light">{{ $t("未使用 ") }}{{ $t(stats.unused) }}</el-tag>
          <el-tag type="info" effect="light">{{ $t("已使用 ") }}{{ $t(stats.used) }}</el-tag>
          <el-tag type="warning" effect="light">{{ $t("已停用 ") }}{{ $t(stats.disabled) }}</el-tag>
          <el-select v-model="filterStatus" size="small" class="filter" @change="loadList" :placeholder="$t(&quot;全部状态&quot;)" clearable>
            <el-option :label="$t(&quot;未使用&quot;)" value="unused" />
            <el-option :label="$t(&quot;已使用&quot;)" value="used" />
            <el-option :label="$t(&quot;已停用&quot;)" value="disabled" />
          </el-select>
        </div>
      </div>
      <el-table :data="rows" size="small" :empty-text="$t(&quot;暂无兑换码&quot;)">
        <el-table-column :formatter="(_row, _column, value) => $t(value)" prop="code" :label="$t(&quot;兑换码&quot;)" min-width="180" />
        <el-table-column :label="$t(&quot;套餐&quot;)" min-width="120">
          <template #default="{ row }">{{ $t(planNameMap[row.plan_code] || row.plan_code) }}</template>
        </el-table-column>
        <el-table-column :label="$t(&quot;时长&quot;)" width="80">
          <template #default="{ row }">{{ $t(PERIOD_LABEL[row.period] || row.period) }}</template>
        </el-table-column>
        <el-table-column :label="$t(&quot;状态&quot;)" width="90">
          <template #default="{ row }">
            <el-tag :type="STATUS_TYPE[row.status]" effect="light" size="small">{{ $t(STATUS_LABEL[row.status] || row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="redeem_deadline" :label="$t(&quot;兑换截止&quot;)" min-width="150">
          <template #default="{ row }">{{ $t(row.redeem_deadline || '不限') }}</template>
        </el-table-column>
        <el-table-column prop="used_at" :label="$t(&quot;使用时间&quot;)" min-width="150">
          <template #default="{ row }">{{ $t(row.used_at || '—') }}</template>
        </el-table-column>
        <el-table-column :label="$t(&quot;操作&quot;)" width="90" align="right">
          <template #default="{ row }">
            <el-button v-if="row.status === 'unused'" link type="warning" @click="disableCode(row.code)">
              <Ban :size="14" />{{ $t(" 停用 ") }}</el-button>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<style scoped>
.page { max-width: 1000px; }
.head { margin-bottom: 20px; }
.title { display: flex; align-items: center; gap: 8px; font-size: var(--font-size-section-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: 8px 0 0; }
.card { margin-bottom: 20px; }
.card-title { font-size: var(--font-size-card-title); font-weight: 600; color: var(--color-text-primary); margin-bottom: 16px; }
.gen-grid { display: flex; flex-wrap: wrap; gap: 16px; }
.field { display: flex; flex-direction: column; gap: 6px; }
.field label { font-size: var(--font-size-label); color: var(--color-text-tertiary); }
.field.grow { flex: 1; min-width: 200px; }
.fixed-plan {
  display: flex; align-items: center; height: 32px; padding: 0 12px;
  min-width: 120px; border: 1px solid var(--color-border-secondary); border-radius: var(--radius-m);
  background: var(--color-fill-primary);
  font-size: var(--font-size-body); color: var(--color-text-primary);
}
.gen-actions { margin-top: 16px; }
.generated { margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--color-border-primary); }
.generated-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.generated-btns { display: flex; gap: 8px; }
.codes-box :deep(textarea) { font-family: ui-monospace, monospace; font-variant-numeric: tabular-nums; }
.list-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.stats { display: flex; align-items: center; gap: 8px; }
.filter { width: 130px; }
.muted { color: var(--color-text-quaternary); }
</style>
