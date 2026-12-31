<script setup>
import { t, locale } from '../i18n/index.js'

import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import api, { apiErr } from '../api'

const rows = ref([])
const openCount = ref(0)
const filter = ref('')
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const params = filter.value ? { status: filter.value } : {}
    const d = (await api.get('/api/admin/feedbacks', { params })).data
    rows.value = d.rows || []
    openCount.value = d.open_count || 0
  } catch (e) {
    ElMessage.error(apiErr(e))
  } finally {
    loading.value = false
  }
}

async function toggle(row) {
  const next = row.status === 'open' ? 'resolved' : 'open'
  try {
    await api.put('/api/admin/feedbacks/' + row.id, { status: next })
    row.status = next
    load()
  } catch (e) {
    ElMessage.error(apiErr(e))
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="head">
      <h2> {{ $t('问题反馈') }} </h2>
      <div class="sub"> {{ $t('共') }} {{ rows.length }} {{ $t('条，待处理') }} <b>{{ openCount }}</b></div>
    </div>

    <div class="bar">
      <el-radio-group v-model="filter" @change="load">
        <el-radio-button label=""> {{ $t('全部') }} </el-radio-button>
        <el-radio-button label="open"> {{ $t('待处理') }} </el-radio-button>
        <el-radio-button label="resolved"> {{ $t('已处理') }} </el-radio-button>
      </el-radio-group>
      <el-button @click="load"> {{ $t('刷新') }} </el-button>
    </div>

    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="username" :label="$t('用户')" width="120" show-overflow-tooltip />
      <el-table-column prop="content" :label="$t('反馈内容')" min-width="300" show-overflow-tooltip />
      <el-table-column prop="contact" :label="$t('联系方式')" width="150" show-overflow-tooltip />
      <el-table-column :label="$t('来源')" width="170" show-overflow-tooltip>
        <template #default="{ row }">
          {{ row.source }}<span v-if="row.platform"> · {{ row.platform }}</span><span v-if="row.app_version"> · v{{ row.app_version }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="$t('状态')" width="90">
        <template #default="{ row }">
          <el-tag :type="row.status === 'open' ? 'warning' : 'success'" effect="light" size="small">
            {{ row.status === 'open' ? $t('待处理') : $t('已处理') }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t('时间')" width="160">
        <template #default="{ row }">{{ (row.created_at || '').slice(0, 19) }}</template>
      </el-table-column>
      <el-table-column :label="$t('操作')" width="120" fixed="right">
        <template #default="{ row }">
          <el-button size="small" :type="row.status === 'open' ? 'primary' : ''" @click="toggle(row)">
            {{ row.status === 'open' ? $t('标记已处理') : $t('重开') }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-empty v-if="!loading && !rows.length" :description="$t('暂无反馈')" />
  </div>
</template>

<style scoped>
.head { display: flex; align-items: baseline; gap: 12px; margin-bottom: 16px; }
.head h2 { margin: 0; font-size: var(--font-size-page-title); color: var(--color-text-primary); }
.head .sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); }
.head .sub b { color: var(--color-warning-normal); }
.bar { display: flex; gap: 12px; align-items: center; margin-bottom: 16px; }
</style>
