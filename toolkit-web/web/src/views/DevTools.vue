<script setup>
import { t, locale } from '../i18n/index.js'

import { ref, onMounted, onUnmounted, watch } from 'vue'
import { createLocaleRequestGuard } from '../i18n/metadata-request.mjs'
import { ElMessage } from 'element-plus'
import { Code2, Play, Copy } from '../icons/index.js'
import api, { apiErr } from '../api'

const tools = ref([])
const running = ref('')
const results = ref({})   // key -> { ddl, dml, note }
const toolMetadata = createLocaleRequestGuard(() => locale.value)
onUnmounted(() => toolMetadata.dispose())

async function loadTools() {
  const request = toolMetadata.begin()
  try {
    const { data } = await api.get('/api/admin/devtools')
    if (request.isCurrent()) tools.value = data.tools || []
  } catch (e) {}
}

async function run(tool) {
  running.value = tool.key
  try {
    const r = (await api.post('/api/admin/devtools/' + tool.key)).data
    results.value = { ...results.value, [tool.key]: r.result }
    ElMessage.success(t("已生成，可复制到 MySQL 执行"))
  } catch (e) { ElMessage.error(apiErr(e, t("生成失败"))) }
  finally { running.value = '' }
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text || '')
    ElMessage.success(t("已复制到剪贴板"))
  } catch (e) { ElMessage.error(t("复制失败，请手动选择复制")) }
}

onMounted(loadTools)
watch(locale, loadTools)
</script>

<template>
  <div>
    <h2 class="page-title"> {{ $t('开发工具') }} </h2>
    <p class="sub"> {{ $t('开发/运维阶段的辅助工具。此处仅生成脚本供你复制执行，不会直接改动数据库。') }} </p>

    <el-card v-for="tool in tools" :key="tool.key" class="tool">
      <div class="tool-head">
        <div class="ic"><Code2 :size="18" /></div>
        <div class="meta">
          <div class="name">{{ $t(tool.label) }}</div>
          <div class="desc">{{ $t(tool.desc) }}</div>
        </div>
        <el-button type="primary" :loading="running === tool.key" @click="run(tool)">
          <Play :size="14" style="margin-right:4px" /> {{ $t('生成 SQL') }} </el-button>
      </div>

      <div v-if="results[tool.key]" class="out">
        <el-alert v-if="results[tool.key].note" :title="results[tool.key].note" type="info" :closable="false" show-icon />

        <div v-if="results[tool.key].ddl" class="sql-block">
          <div class="sql-head">
            <span class="tag"> {{ $t('DDL · 建表（幂等 IF NOT EXISTS）') }} </span>
            <el-button size="small" @click="copy(results[tool.key].ddl)"><Copy :size="13" style="margin-right:4px" /> {{ $t('复制') }} </el-button>
          </div>
          <pre>{{ results[tool.key].ddl }}</pre>
        </div>

        <div v-if="results[tool.key].dml" class="sql-block">
          <div class="sql-head">
            <span class="tag"> {{ $t('DML · 数据回填（幂等）') }} </span>
            <el-button size="small" @click="copy(results[tool.key].dml)"><Copy :size="13" style="margin-right:4px" /> {{ $t('复制') }} </el-button>
          </div>
          <pre>{{ results[tool.key].dml }}</pre>
        </div>
      </div>
    </el-card>

    <el-empty v-if="!tools.length" :description="$t('暂无可用开发工具')" />
  </div>
</template>

<style scoped>
.page-title { margin: 0 0 4px; }
.sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin: 0 0 16px; }
.tool { margin-bottom: 16px; }
.tool-head { display: flex; align-items: center; gap: 14px; }
.tool-head .ic { width: 40px; height: 40px; flex-shrink: 0; border-radius: var(--radius-m); display: flex;
  align-items: center; justify-content: center; background: var(--color-fill-primary); color: var(--color-text-secondary); }
.tool-head .meta { flex: 1; min-width: 0; }
.tool-head .name { font-weight: 600; color: var(--color-text-primary); font-size: var(--font-size-body); }
.tool-head .desc { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin-top: 4px; line-height: 1.5; }
.out { margin-top: 16px; display: flex; flex-direction: column; gap: 14px; }
.sql-block { border: 1px solid var(--color-border-primary); border-radius: var(--radius-m); overflow: hidden; }
.sql-head { display: flex; align-items: center; justify-content: space-between; padding: 8px 12px;
  background: var(--color-fill-primary); border-bottom: 1px solid var(--color-border-primary); }
.sql-head .tag { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-secondary); }
.sql-block pre { margin: 0; padding: 14px 16px; overflow-x: auto; font-size: var(--font-size-meta); line-height: 1.6;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; color: var(--color-text-primary);
  white-space: pre; background: #fff; }
</style>
