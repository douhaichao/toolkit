<template>
  <el-card v-if="rows.length" class="gh-card" shadow="never">
    <div class="gh-head">
      <span class="gh-title"><History :size="20" /> {{ $t("最近生成") }}</span>
      <span class="gh-hint">{{ $t("成片链接约 24 小时有效，请及时保存到本地") }}</span>
    </div>
    <div v-for="r in rows" :key="r.id" class="gh-row">
      <div class="gh-main">
        <span class="gh-summary" :title="r.summary">{{ r.summary || $t("（无描述）") }}</span>
        <span class="gh-time">{{ fmtTime(r.at) }}</span>
        <el-tag v-if="isExpired(r)" size="small" type="info" effect="light">{{ $t("链接已过期") }}</el-tag>
      </div>
      <div class="gh-actions">
        <el-button v-if="!isExpired(r)" size="small" text type="primary" @click="save(r)">
          <Download :size="13" style="vertical-align:-2px" /> {{ $t("保存") }}
        </el-button>
        <el-button size="small" text @click="$emit('reuse', r)">
          <RotateCcw :size="13" style="vertical-align:-2px" /> {{ $t("复用") }}
        </el-button>
        <el-button size="small" text class="gh-del" @click="del(r)">
          <Trash2 :size="13" style="vertical-align:-2px" />
        </el-button>
      </div>
    </div>
  </el-card>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

// 各生成页底部的「最近生成」列表：本机历史（见 genHistory.js）。
//   保存 = 限期内把云端直链下载到本地；复用 = 把该条参数回填到表单（由父页处理 reuse 事件）。
import { ref, onMounted } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { History, Download, RotateCcw, Trash2 } from '../icons/index.js'
import { listHistory, removeHistory, isExpired, fmtTime } from '../genHistory'
import { downloadAbsoluteToFile } from '../api'

const props = defineProps({ page: { type: String, required: true } })
defineEmits(['reuse'])

const rows = ref([])

function refresh() { rows.value = listHistory(props.page) }

async function save(r) {
  const urls = r.kind === 'images' ? (r.urls || []) : [r.url].filter(Boolean)
  if (!urls.length) return
  try {
    let last = ''
    const base = (r.summary || r.page).slice(0, 12).replace(/[\\/:*?"<>|\s]+/g, '-')
    for (let i = 0; i < urls.length; i++) {
      const ext = r.kind === 'images' ? 'png' : 'mp4'
      last = await downloadAbsoluteToFile(urls[i], `${base}-${r.id}-${i + 1}.${ext}`, 'output')
      if (!last) return   // 用户取消
    }
    ElMessage.success(translate("已保存到：") + last)
  } catch (e) {
    ElMessage.error(translate("保存失败：") + (e.message || translate("链接可能已过期，请点「复用」重新生成")))
  }
}

function del(r) {
  removeHistory(r.id)
  refresh()
}

defineExpose({ refresh })
onMounted(refresh)
</script>

<style scoped>
.gh-card { margin-bottom: var(--space-lg); }
.gh-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
.gh-title { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size:var(--font-card-title); color: var(--color-text-primary); }
.gh-title :deep(svg) { color: var(--color-text-secondary); }
.gh-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.gh-row {
  display: flex; align-items: center; justify-content: space-between; gap: var(--space-md);
  padding: 8px 0; border-bottom: 1px solid var(--color-border-primary);
}
.gh-row:last-child { border-bottom: none; padding-bottom: 0; }
.gh-main { display: flex; align-items: center; gap: 10px; flex: 1; min-width: 0; }
.gh-summary { flex: 1; min-width: 0; font-size: var(--font-body); color: var(--color-text-primary);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;  font-weight: 400;}
.gh-time { flex: none; font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.gh-actions { flex: none; display: flex; align-items: center; }
.gh-del { color: var(--color-text-tertiary); }
.gh-del:hover { color: var(--color-error-normal); }
</style>
