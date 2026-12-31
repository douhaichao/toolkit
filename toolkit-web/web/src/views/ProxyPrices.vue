<script setup>
// 代理模式费用配置表：按功能分组直观调价。售价不得低于成本底线（前端 min 限制 + 后端整单校验双保险）。
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { RefreshCw, Save, Undo2 } from '../icons/index.js'
import api, { apiErr } from '../api'

const loading = ref(false)
const saving = ref(false)
const rows = ref([])          // [{model, group, label, unit, price, cost, default_price}]
const enabled = ref(false)

// 按功能分组展示（后端已带 group 字段）
const groups = computed(() => {
  const m = new Map()
  for (const r of rows.value) {
    if (!m.has(r.group)) m.set(r.group, [])
    m.get(r.group).push(r)
  }
  return Array.from(m.entries()).map(([name, items]) => ({ name, items }))
})

// 单次典型用量的直观预览：视频按 5 秒、图按 1 张、chat 按 8 千 tokens 预扣上限
function preview(r) {
  const ceil = (v) => Math.ceil(v * 100 - 1e-9) / 100
  if (r.unit === '秒') return `5秒 ≈ ¥${ceil(r.price * 5).toFixed(2)}`
  if (r.unit === '张') return `1张 = ¥${ceil(r.price).toFixed(2)}`
  return `预扣上限 ¥${Math.max(ceil(r.price * 8), 0.05).toFixed(2)}/次`
}
function margin(r) {
  if (!r.cost) return '—'
  return Math.round(((r.price - r.cost) / r.cost) * 100) + '%'
}

async function load() {
  loading.value = true
  enabled.value = false
  try {
    const { data } = await api.get('/api/admin/proxy-prices')
    rows.value = data.rows || []
    enabled.value = data.enabled === true
  } catch (e) {
    ElMessage.error(apiErr(e, '价格表加载失败'))
  } finally {
    loading.value = false
  }
}

async function save() {
  const low = rows.value.filter((r) => r.price < r.cost)
  if (low.length) {
    ElMessage.error(`有 ${low.length} 项低于成本底线（红色行），请调高后再保存`)
    return
  }
  saving.value = true
  try {
    const prices = Object.fromEntries(rows.value.map((r) => [r.model, r.price]))
    await api.put('/api/admin/proxy-prices', { prices })
    ElMessage.success('已保存，新价格即时生效（无需发版）')
    load()
  } catch (e) {
    ElMessage.error(apiErr(e, '保存失败'))
  } finally {
    saving.value = false
  }
}

function resetDefaults() {
  rows.value = rows.value.map((r) => ({ ...r, price: r.default_price }))
  ElMessage.info('已回填预设价（尚未保存，点「保存全部」生效）')
}

onMounted(load)
</script>

<template>
  <el-card shadow="never">
    <template #header>
      <div class="head">
        <b>{{ $t("代理价格（官方Key 实时扣费的售价表）") }}</b>
        <div class="head-acts">
          <el-button size="small" @click="resetDefaults"><template #icon><Undo2 :size="14" /></template>{{ $t("回填预设价") }}</el-button>
          <el-button size="small" :loading="loading" @click="load"><template #icon><RefreshCw :size="14" /></template>{{ $t("刷新") }}</el-button>
          <el-button size="small" type="primary" :loading="saving" @click="save"><template #icon><Save :size="14" /></template>{{ $t("保存全部") }}</el-button>
        </div>
      </div>
    </template>

    <el-alert type="info" :closable="false" show-icon class="tip"
      :title="$t(&quot;改价即时生效；CYOK（用户自己的 Key）不收费，本表只作用于代理模式&quot;)"
      :description="$t(&quot;成本底线为阿里云刊例价的保守估计，售价不能低于它（前端限制 + 后端整单拒绝双保险），保证平台中转不搭钱。底线需调整时改代码 pricing.py 的 cost 并核对官网价。&quot;)" />
    <el-alert v-if="!enabled" type="warning" :closable="false" show-icon class="tip"
      :title="$t(&quot;代理模式当前是关闭状态（系统设置 → AI 能力 → 启用代理模式），本表配置将在开启后生效&quot;)" />

    <div v-for="g in groups" :key="g.name" class="grp" v-loading="loading">
      <div class="grp-name">{{ $t(g.name) }}</div>
      <el-table :data="g.items" size="default">
        <el-table-column :label="$t(&quot;档位&quot;)" min-width="180">
          <template #default="{ row }">
            <div class="cell-label">{{ $t(row.label) }}</div>
            <div class="cell-model">{{ $t(row.model) }}</div>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;计费单位&quot;)" width="100">
          <template #default="{ row }">{{ $t("元/") }}{{ $t(row.unit) }}</template>
        </el-table-column>
        <el-table-column :label="$t(&quot;成本底线&quot;)" width="110" align="right">
          <template #default="{ row }"><span class="num muted">¥{{ $t(row.cost.toFixed(3)) }}</span></template>
        </el-table-column>
        <el-table-column :label="$t(&quot;售价（可改）&quot;)" width="180">
          <template #default="{ row }">
            <el-input-number v-model="row.price" :min="row.cost" :step="0.01" :precision="3"
              size="small" controls-position="right" :class="{ low: row.price < row.cost }" />
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;毛利率&quot;)" width="90" align="right">
          <template #default="{ row }">
            <span class="num" :class="{ warn: row.price < row.cost * 1.2 }">{{ $t(margin(row)) }}</span>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;单次预览&quot;)" min-width="140">
          <template #default="{ row }"><span class="num muted">{{ $t(preview(row)) }}</span></template>
        </el-table-column>
      </el-table>
    </div>
  </el-card>
</template>

<style scoped>
.head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.head-acts { display: flex; gap: 8px; }
.tip { margin-bottom: 14px; }
.grp { margin-bottom: 20px; }
.grp-name { font-size: var(--font-size-section-title); font-weight: 700; color: var(--color-text-primary); margin: 0 0 8px; }
.cell-label { font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-primary); }
.cell-model { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.num { font-variant-numeric: tabular-nums; }
.muted { color: var(--color-text-tertiary); }
.warn { color: var(--color-warning-normal, #af7b0b); font-weight: 600; }
</style>
