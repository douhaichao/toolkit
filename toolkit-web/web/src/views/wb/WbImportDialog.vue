<script setup>
// 素材导入弹窗：双 Tab —— 粘贴链接（可勾选同时提取文案）/ 粘贴文本（零成本兜底，永远可用）。
import { ref } from 'vue'
import { ElMessage } from '../../i18n/messages.js'
import { Link2, ClipboardPaste } from '../../icons/index.js'
import api, { apiErr } from '../../api'

const visible = defineModel({ type: Boolean, default: false })
const emit = defineEmits(['imported'])

const tab = ref('url')
const busy = ref(false)

const url = ref('')
const extractText = ref(false)

const title = ref('')
const content = ref('')

async function submitUrl() {
  if (!url.value.trim()) { ElMessage.warning('请粘贴分享链接'); return }
  busy.value = true
  try {
    const r = (await api.post('/api/wb/import/url', { url: url.value, extract_text: extractText.value })).data
    if (r.existed) ElMessage.info('该链接已导入过，已定位到原素材')
    else if (r.extract_note) ElMessage.warning('导入成功；' + r.extract_note)
    else ElMessage.success(extractText.value && r.item.text_status === 'extracting' ? '导入成功，文案提取中…' : '导入成功')
    url.value = ''
    emit('imported', r.item)
    visible.value = false
  } catch (e) {
    ElMessage.error(apiErr(e, '导入失败'))
  } finally { busy.value = false }
}

async function submitText() {
  if (!title.value.trim() || !content.value.trim()) { ElMessage.warning('标题与文案正文均不能为空'); return }
  busy.value = true
  try {
    const r = (await api.post('/api/wb/import/text', { title: title.value, content: content.value })).data
    ElMessage.success('已加入内容池')
    title.value = ''; content.value = ''
    emit('imported', r.item)
    visible.value = false
  } catch (e) {
    ElMessage.error(apiErr(e, '导入失败'))
  } finally { busy.value = false }
}
</script>

<template>
  <el-dialog v-model="visible" :title="$t(&quot;导入素材&quot;)" width="560px" :close-on-click-modal="false">
    <el-tabs v-model="tab">
      <el-tab-pane name="url">
        <template #label><span class="tab-l"><Link2 :size="20" :weight="tab === 'url' ? 'fill' : 'regular'" />{{ $t(" 粘贴链接") }}</span></template>
        <div class="pane">
          <el-input v-model="url" type="textarea" :rows="3" resize="none"
            :placeholder="$t(&quot;粘贴 小红书 / 抖音 / B站 / 快手 的作品分享链接或分享文案&quot;)" />
          <el-checkbox v-model="extractText" style="margin-top:10px">{{ $t(" 同时提取视频文案（会员功能，转写口播为文字） ") }}</el-checkbox>
          <p class="hint">{{ $t("仅登记标题/作者/封面等信息用于创作，不下载、不存储视频文件。解析失败可改用「粘贴文本」。") }}</p>
          <div class="acts">
            <el-button type="primary" :loading="busy" @click="submitUrl">{{ $t("导入") }}</el-button>
          </div>
        </div>
      </el-tab-pane>
      <el-tab-pane name="text">
        <template #label><span class="tab-l"><ClipboardPaste :size="20" :weight="tab === 'text' ? 'fill' : 'regular'" />{{ $t(" 粘贴文本") }}</span></template>
        <div class="pane">
          <el-input v-model="title" :placeholder="$t(&quot;素材标题（必填）&quot;)" maxlength="200" show-word-limit />
          <el-input v-model="content" type="textarea" :rows="6" resize="none" style="margin-top:10px"
            :placeholder="$t(&quot;粘贴文案正文/口播稿/笔记内容（必填）&quot;)" maxlength="20000" show-word-limit />
          <p class="hint">{{ $t("任何平台的内容都可以手动粘贴进来，零成本、即刻可用于 AI 创作。") }}</p>
          <div class="acts">
            <el-button type="primary" :loading="busy" @click="submitText">{{ $t("加入内容池") }}</el-button>
          </div>
        </div>
      </el-tab-pane>
    </el-tabs>
  </el-dialog>
</template>

<style scoped>
.tab-l { display: inline-flex; align-items: center; gap: 5px; }
.pane { padding-top: 4px; }
.hint { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin: 8px 0 0; line-height: 1.6; }
.acts { display: flex; justify-content: flex-end; margin-top: 14px; }
</style>
