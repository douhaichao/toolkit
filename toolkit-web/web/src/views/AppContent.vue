<script setup>
import { t, locale } from '../i18n/index.js'

import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Info, HelpCircle } from '../icons/index.js'
import api, { apiErr } from '../api'

const rows = ref([])
const activeSlug = ref('about')
const form = ref({ title: '', content: '', title_en: '', content_en: '', updated_at: '' })
const saving = ref(false)

const SLUG_LABEL = { about: '关于', help: '帮助中心' }

function syncForm() {
  const r = rows.value.find((x) => x.slug === activeSlug.value)
  form.value = { title: r?.title || '', content: r?.content || '', title_en: r?.title_en || '', content_en: r?.content_en || '', updated_at: r?.updated_at || '' }
}

async function load() {
  try {
    rows.value = (await api.get('/api/admin/contents')).data.rows || []
    if (rows.value.length && !rows.value.some((r) => r.slug === activeSlug.value)) {
      activeSlug.value = rows.value[0].slug
    }
    syncForm()
  } catch (e) {
    ElMessage.error(apiErr(e))
  }
}

function onTab(name) {
  activeSlug.value = name
  syncForm()
}

async function save() {
  saving.value = true
  try {
    await api.put('/api/admin/content/' + activeSlug.value, {
      title: form.value.title,
      content: form.value.content,
      title_en: form.value.title_en,
      content_en: form.value.content_en,
    })
    ElMessage.success(t("已保存"))
    await load()
  } catch (e) {
    ElMessage.error(apiErr(e))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="head">
      <h2> {{ $t('关于 / 帮助') }} </h2>
      <div class="sub"> {{ $t('桌面端「关于」页展示的内容，可在此维护（正文支持 Markdown）') }} </div>
    </div>

    <el-tabs v-model="activeSlug" @tab-change="onTab">
      <el-tab-pane v-for="r in rows" :key="r.slug" :name="r.slug"><template #label><span class="tab-l"><component :is="r.slug === 'help' ? HelpCircle : Info" :size="20" :weight="activeSlug === r.slug ? 'fill' : 'regular'" />{{ $t(SLUG_LABEL[r.slug] || r.slug) }}</span></template></el-tab-pane>
    </el-tabs>

    <div class="editor">
      <p>{{ $t('英文内容用于英文界面，请单独维护，不会自动翻译。') }}</p>
      <el-input v-model="form.title" :aria-label="$t('中文标题')" :placeholder="$t('中文标题')" class="title-input" maxlength="200" />
      <el-input v-model="form.content" type="textarea" :rows="18" resize="vertical"
        :aria-label="$t('中文正文')" :placeholder="$t('中文正文')" />
      <el-input v-model="form.title_en" :aria-label="$t('英文标题')" :placeholder="$t('英文标题')" class="title-input english-title" maxlength="200" />
      <el-input v-model="form.content_en" type="textarea" :rows="18" resize="vertical"
        :aria-label="$t('英文正文')" :placeholder="$t('英文正文')" />
      <div class="actions">
        <el-button type="primary" :loading="saving" @click="save"> {{ $t('保存') }} </el-button>
        <span class="hint" v-if="form.updated_at"> {{ $t('更新时间：') }} {{ form.updated_at.slice(0, 19) }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.head { margin-bottom: 8px; }
.head h2 { margin: 0; font-size: var(--font-size-page-title); color: var(--color-text-primary); }
.head .sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin-top: 4px; }
.editor { margin-top: 8px; }
.title-input { margin-bottom: 12px; max-width: 480px; }
.english-title { margin-top: 20px; }
.actions { display: flex; align-items: center; gap: 14px; margin-top: 14px; }
.actions .hint { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
</style>
