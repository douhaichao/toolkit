<script setup>
// 我的创作：任务列表（最新版本摘要 / 体裁 / 版本数 / 累计花费），点击进详情。
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from '../../i18n/messages.js'
import { FileText, ArrowLeft, Trash2, Loader } from '../../icons/index.js'
import api, { apiErr } from '../../api'

const router = useRouter()
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)

const MODE_NAME = { single: '单条改写', fusion: '融合创作', imitate: '一键仿写' }
const TPL_NAME = ref({})

async function load() {
  loading.value = true
  try {
    const r = (await api.get('/api/wb/creations', { params: { page: page.value, page_size: pageSize } })).data
    rows.value = r.creations
    total.value = r.total
  } catch (e) { ElMessage.error(apiErr(e, '加载失败')) } finally { loading.value = false }
}

async function remove(c) {
  try {
    await ElMessageBox.confirm('删除该创作及其全部版本？此操作不可恢复。', '删除创作',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch (_) { return }
  try { await api.delete(`/api/wb/creations/${c.id}`); load() }
  catch (e) { ElMessage.error(apiErr(e, '删除失败')) }
}

onMounted(async () => {
  load()
  try {
    const t = (await api.get('/api/wb/templates')).data.templates
    TPL_NAME.value = Object.fromEntries(t.map(x => [x.key, x.name]))
  } catch (_) { /* ignore */ }
})
</script>

<template>
  <div class="wcs">
    <div class="head">
      <el-button text @click="router.push('/console/wb')"><ArrowLeft :size="16" /></el-button>
      <h2 class="h-title"><FileText :size="18" style="vertical-align:-3px" />{{ $t(" 我的创作") }}</h2>
    </div>

    <div v-if="loading && !rows.length" class="empty"><Loader :size="16" class="spin" />{{ $t(" 加载中…") }}</div>
    <div v-else-if="!rows.length" class="empty">{{ $t("还没有创作记录——去内容池选素材开始第一篇吧。") }}</div>

    <el-table v-else :data="rows" style="width:100%" @row-click="(r) => router.push(`/console/wb/creations/${r.id}`)"
      :row-style="{ cursor: 'pointer' }">
      <el-table-column :label="$t(&quot;最新版本&quot;)" min-width="260">
        <template #default="{ row }">
          <div class="c-title">{{ row.latest ? row.latest.title || $t("（无标题）") : '—' }}</div>
          <div class="c-sub">{{ (row.items_snapshot[0] || {}).title || '' }}</div>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;体裁&quot;)" width="120">
        <template #default="{ row }">{{ $t(row.latest ? (TPL_NAME[row.latest.template_key] || row.latest.template_key) : '—') }}</template>
      </el-table-column>
      <el-table-column :label="$t(&quot;模式&quot;)" width="100">
        <template #default="{ row }">{{ $t(MODE_NAME[row.mode] || row.mode) }}</template>
      </el-table-column>
      <el-table-column :label="$t(&quot;版本&quot;)" width="70" align="right">
        <template #default="{ row }"><span class="num">{{ $t(row.version_count) }}</span></template>
      </el-table-column>
      <el-table-column :label="$t(&quot;累计花费&quot;)" width="100" align="right">
        <template #default="{ row }"><span class="num">¥{{ $t(Number(row.total_cost || 0).toFixed(2)) }}</span></template>
      </el-table-column>
      <el-table-column :label="$t(&quot;创建时间&quot;)" width="150">
        <template #default="{ row }">{{ $t((row.created_at || '').slice(0, 16).replace('T', ' ')) }}</template>
      </el-table-column>
      <el-table-column width="60" align="center">
        <template #default="{ row }">
          <el-button text type="danger" size="small" @click.stop="remove(row)"><Trash2 :size="14" /></el-button>
        </template>
      </el-table-column>
    </el-table>

    <div v-if="total > pageSize" class="pager">
      <el-pagination layout="prev, pager, next" :total="total" :page-size="pageSize"
        v-model:current-page="page" @current-change="load" />
    </div>
  </div>
</template>

<style scoped>
.wcs { padding: var(--space-xl, 24px) var(--space-2xl, 32px); max-width: 1100px; }
.head { display: flex; align-items: center; gap: 8px; margin-bottom: 16px; }
.h-title { font-size: var(--font-size-page-title); font-weight: 700; margin: 0; }
.c-title { font-size: var(--font-size-meta); font-weight: 600; }
.c-sub { font-size: var(--font-size-meta); color: var(--color-text-tertiary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 320px; }
.num { font-variant-numeric: tabular-nums; }
.empty { padding: 60px 0; text-align: center; color: var(--color-text-tertiary); font-size: var(--font-size-meta);
  display: flex; align-items: center; justify-content: center; gap: 6px; }
.pager { display: flex; justify-content: center; margin-top: 16px; }
.spin { animation: s .9s linear infinite; }
@keyframes s { to { transform: rotate(360deg); } }
</style>
