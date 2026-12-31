<script setup>
// 广告成片工坊 · 我的工程作品库。
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from '../../i18n/messages.js'
import { FolderOpen, ArrowLeft, Plus, Loader, Trash2 } from '../../icons/index.js'
import { apiErr } from '../../api'
import { adsProjects, adsProjectDelete } from '../../adsApi'

const router = useRouter()
const projects = ref([])
const loading = ref(false)

const STATUS = {
  draft: { label: '草稿', type: 'info' },
  generating: { label: '生成中', type: 'warning' },
  composing: { label: '合成中', type: 'warning' },
  done: { label: '已完成', type: 'success' },
  failed: { label: '失败', type: 'danger' },
}
const MODE = { ad_workshop: '产品广告', imitate: '风格仿写' }

async function load() {
  loading.value = true
  try { projects.value = await adsProjects() }
  catch (e) { ElMessage.error(apiErr(e, '加载失败')) }
  finally { loading.value = false }
}

async function del(p) {
  try {
    await ElMessageBox.confirm(`确定删除工程「${p.project_name}」？删除后不可恢复。`, '删除确认', { type: 'warning' })
  } catch { return }
  try {
    await adsProjectDelete(p.id)
    ElMessage.success('已删除')
    load()
  } catch (e) { ElMessage.error(apiErr(e, '删除失败')) }
}

onMounted(load)
</script>

<template>
  <div class="ads-projects">
    <div class="head">
      <el-button text @click="router.push('/console/ads')"><ArrowLeft :size="16" /></el-button>
      <div class="h-icon"><FolderOpen :size="32" weight="fill" /></div>
      <h2 class="h-title">{{ $t("我的工程") }}</h2>
      <span class="sp" />
      <el-button type="primary" @click="router.push('/console/ads/create')">
        <Plus :size="15" style="margin-right:4px" />{{ $t("新建 ") }}</el-button>
    </div>

    <div v-if="loading && !projects.length" class="empty"><Loader :size="16" class="spin" />{{ $t(" 加载中…") }}</div>
    <div v-else-if="!projects.length" class="empty">{{ $t(" 还没有工程 —— 回到工坊选一个样板，生成你的第一条广告脚本吧。 ") }}</div>
    <el-table v-else :data="projects" style="width:100%" @row-click="p => router.push(`/console/ads/projects/${p.id}`)">
      <el-table-column prop="project_name" :label="$t(&quot;工程名&quot;)" min-width="220" show-overflow-tooltip />
      <el-table-column :label="$t(&quot;类型&quot;)" width="110">
        <template #default="{ row }">{{ $t(MODE[row.mode] || row.mode) }}</template>
      </el-table-column>
      <el-table-column :label="$t(&quot;状态&quot;)" width="100">
        <template #default="{ row }">
          <el-tag size="small" :type="(STATUS[row.status] || {}).type || 'info'" effect="light">
            {{ $t((STATUS[row.status] || {}).label || row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;时长&quot;)" width="80" align="right">
        <template #default="{ row }">{{ $t(row.duration_seconds ? row.duration_seconds + 's' : '—') }}</template>
      </el-table-column>
      <el-table-column :label="$t(&quot;AI 花费&quot;)" width="100" align="right">
        <template #default="{ row }">¥{{ $t((row.cost || 0).toFixed(2)) }}</template>
      </el-table-column>
      <el-table-column :formatter="(_row, _column, value) => $t(value)" prop="updated_at" :label="$t(&quot;更新时间&quot;)" width="170" />
      <el-table-column label="" width="60" align="center">
        <template #default="{ row }">
          <el-button text size="small" @click.stop="del(row)"><Trash2 :size="14" /></el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<style scoped>
.ads-projects { max-width: 1040px; margin: 0 auto; }
.head { display: flex; align-items: center; gap: 10px; margin-bottom: 18px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  background: var(--color-category-video); color: #fff;  }
.h-title { margin: 0; font-size: var(--font-size-page-title); font-weight: 600; }
.sp { flex: 1; }
.empty { padding: 48px 0; text-align: center; color: var(--el-text-color-secondary); font-size: var(--font-size-meta); }
.spin { animation: spin 1s linear infinite; vertical-align: -3px; }
@keyframes spin { to { transform: rotate(360deg); } }
:deep(.el-table__row) { cursor: pointer; }
</style>
