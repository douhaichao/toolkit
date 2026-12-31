<script setup>
import { t as uiText } from '../i18n/index.js'

import { ref, computed } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { MessageSquarePlus } from '../icons/index.js'
import { getVersion } from '@tauri-apps/api/app'
import { api } from '../api'

const props = defineProps({ modelValue: Boolean })
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const content = ref('')
const contact = ref('')
const sending = ref(false)

function detectPlatform() {
  const ua = navigator.userAgent || ''
  if (/Windows/i.test(ua)) return 'windows'
  if (/Mac/i.test(ua)) return 'mac'
  if (/Linux/i.test(ua)) return 'linux'
  return ''
}

async function submit() {
  if (content.value.trim().length < 5) return
  sending.value = true
  try {
    let ver = ''
    try { ver = await getVersion() } catch (_) { /* 浏览器预览无 Tauri */ }
    await api.post('/api/feedback', {
      content: content.value.trim(),
      contact: contact.value.trim(),
      source: 'desktop',
      platform: detectPlatform(),
      app_version: ver,
    })
    ElMessage.success(uiText("反馈已提交，感谢你的反馈！"))
    content.value = ''
    contact.value = ''
    visible.value = false
  } catch (e) {
    ElMessage.error(uiText("提交失败：") + (e.message || e))
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <el-dialog :model-value="visible" :title="$t(&quot;用户反馈&quot;)" width="460px"
    :close-on-click-modal="false" @update:model-value="visible = $event">
    <p class="fb-tip">{{ $t("遇到的问题、建议或需求，请尽量描述清楚～") }}</p>
    <el-input v-model="content" type="textarea" :rows="5" resize="none" maxlength="2000" show-word-limit
      class="selectable" :placeholder="$t(&quot;请描述你遇到的问题或建议&quot;)" />
    <el-input v-model="contact" class="selectable fb-contact" maxlength="128"
      :placeholder="$t(&quot;联系方式（选填：微信 / 邮箱 / 手机）&quot;)" />
    <template #footer>
      <el-button @click="visible = false">{{ $t("取消") }}</el-button>
      <el-button type="primary" :loading="sending" :disabled="content.trim().length < 5" @click="submit">
        <template #icon><MessageSquarePlus :size="20" /></template>
        {{ $t("提交反馈") }}
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.fb-tip { font-size: var(--font-meta); color: var(--color-text-tertiary); margin: 0 0 var(--space-md); }
.fb-contact { margin-top: var(--space-md); }
</style>
