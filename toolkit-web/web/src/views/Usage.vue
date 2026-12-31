<script setup>
import { ref, onMounted } from 'vue'
import api from '../api'
import { useIsMobile } from '../useMobile'

const rows = ref([])
const isMobile = useIsMobile()
const toolName = { douyin: '抖音下载', kuaishou: '快手下载', xhs: '小红书下载', bilibili: 'B站下载' }
onMounted(async () => {
  try { rows.value = ((await api.get('/api/usage')).data.rows || []).filter(row => row.tool !== 'video-download') } catch (e) {}
})
function fmtSize(v) { return v ? (v / 1048576).toFixed(2) + 'MB' : '' }
</script>

<template>
  <el-card>
    <template #header><b>{{ $t("使用记录") }}</b></template>

    <el-table v-if="!isMobile" :data="rows" stripe>
      <el-table-column :formatter="(_row, _column, value) => $t(value)" prop="created_at" :label="$t(&quot;时间&quot;)" width="170" />
      <el-table-column :label="$t(&quot;工具&quot;)" width="110">
        <template #default="{ row }">{{ $t(toolName[row.tool] || row.tool) }}</template>
      </el-table-column>
      <el-table-column prop="title" :label="$t(&quot;标题&quot;)" show-overflow-tooltip />
      <el-table-column :formatter="(_row, _column, value) => $t(value)" prop="cost" :label="$t(&quot;扣费&quot;)" width="70" />
      <el-table-column :label="$t(&quot;大小&quot;)" width="90">
        <template #default="{ row }">{{ $t(fmtSize(row.size)) }}</template>
      </el-table-column>
      <el-table-column :label="$t(&quot;状态&quot;)" width="80">
        <template #default="{ row }">
          <el-tag :type="row.status === 'success' ? 'success' : 'danger'" size="small">{{ $t(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <template #empty><div class="empty">{{ $t("暂无使用记录") }}</div></template>
    </el-table>

    <!-- 移动端卡片列表 -->
    <div v-else class="cards">
      <div v-if="!rows.length" class="empty">{{ $t("暂无使用记录") }}</div>
      <div v-for="(row, i) in rows" :key="i" class="ucard">
        <div class="uc-top">
          <span class="uc-title">{{ row.title || '—' }}</span>
          <el-tag :type="row.status === 'success' ? 'success' : 'danger'" size="small">{{ $t(row.status) }}</el-tag>
        </div>
        <div class="uc-meta">
          <span>{{ $t(toolName[row.tool] || row.tool) }}</span>
          <span v-if="row.cost">{{ $t("扣费 ") }}{{ $t(row.cost) }}</span>
          <span v-if="fmtSize(row.size)">{{ $t(fmtSize(row.size)) }}</span>
        </div>
        <div class="uc-time">{{ $t(row.created_at) }}</div>
      </div>
    </div>
  </el-card>
</template>

<style scoped>
.empty { text-align: center; color: var(--color-text-tertiary); padding: 20px 0; }
.cards { display: flex; flex-direction: column; }
.ucard { padding: 14px 0; border-bottom: 1px solid var(--color-border-primary); }
.ucard:last-child { border-bottom: none; }
.uc-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.uc-title { font-weight: 600; color: var(--color-text-primary); font-size: var(--font-size-body); word-break: break-word; }
.uc-meta { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 6px; color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.uc-time { margin-top: 6px; color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-variant-numeric: tabular-nums; }
</style>
