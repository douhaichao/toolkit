<script setup>
import { t as uiText } from '../../i18n/index.js'

import { computed, onMounted, ref, watch } from 'vue'
import { invoke } from '@tauri-apps/api/core'
import { getCommentLlmMode, setCommentLlmMode } from '../llmMode.js'
import { useUser } from '../../store.js'

const name = 'deepseek.api-key'
const key = ref('')
const configured = ref(false)
const loaded = ref(false)
const busy = ref(false)
const message = ref('')
const error = ref('')
const ownerId = computed(() => useUser().me?.id)
const mode = ref(getCommentLlmMode(ownerId.value))
watch(ownerId, value => { mode.value = getCommentLlmMode(value) })
watch(mode, value => { if (ownerId.value) setCommentLlmMode(value, ownerId.value) })

async function run(work) {
  busy.value = true
  error.value = ''
  message.value = ''
  try { await work() }
  catch (cause) { error.value = typeof cause === 'string' ? cause : uiText("无法访问桌面凭据服务，请通过桌面客户端重试") }
  finally { busy.value = false }
}

function load() { return run(async () => {
  configured.value = await invoke('engagement_secret_has', { name }) === true
  loaded.value = true
}) }
onMounted(load)

function save() {
  if (!key.value.trim()) return
  return run(async () => {
    await invoke('engagement_secret_set', { name, value: key.value.trim() })
    key.value = ''
    configured.value = true
    message.value = 'API Key 已保存到本机'
  })
}

function remove() {
  return run(async () => {
    await invoke('engagement_secret_delete', { name })
    configured.value = false
    key.value = ''
    message.value = 'API Key 已删除'
  })
}

function test() {
  return run(async () => {
    await invoke('engagement_deepseek_test')
    message.value = '连接成功，DeepSeek-V4-Flash 可用'
  })
}
</script>

<template>
  <article class="deepseek-settings">
    <div class="heading">
      <div><h2>{{ $t("DeepSeek 评论生成") }}</h2><p>{{ $t("使用 DeepSeek-V4-Flash 生成候选评论，选用后仍需人工确认发布。") }}</p></div>
      <el-tag v-if="mode === 'cyok'" :type="configured ? 'success' : 'info'">{{ !loaded ? (busy ? $t("读取中") : $t("读取失败")) : configured ? $t("已配置") : $t("未配置") }}</el-tag>
    </div>
    <el-radio-group v-model="mode" :aria-label="$t(&quot;评论模型调用方式&quot;)">
      <el-radio value="platform">{{ $t("平台模式 · 有效 VIP／SVIP 免费") }}</el-radio>
      <el-radio value="cyok">{{ $t("CYOK · 使用我的 Key") }}</el-radio>
    </el-radio-group>
    <p v-if="mode === 'platform'">{{ $t("评论经 Toolkit 服务端解析，平台 Key 不保存在本机；生成的候选仍需你确认后才会发布。") }}</p>
    <div v-if="mode === 'platform' && configured" class="actions">
      <p>{{ $t("检测到旧版本地 Key。如果这是平台官方 Key，可在此删除；用户自己的 CYOK Key 切勿误删。") }}</p>
      <el-button :disabled="busy" @click="remove">{{ $t("删除旧本地 Key") }}</el-button>
    </div>
    <template v-if="mode === 'cyok'">
    <label for="deepseek-key">DeepSeek API Key</label>
    <el-input id="deepseek-key" v-model="key" type="password" show-password autocomplete="off"
      :disabled="busy || !loaded" :placeholder="configured ? $t(&quot;已保存；输入新 Key 可替换&quot;) : $t(&quot;粘贴你的 API Key&quot;)" @keyup.enter="save" />
    <p>{{ $t("API Key 只会保存到操作系统的安全凭据存储，不会写入本地数据库。重启后自动使用，无需重新填写。") }}</p>
    <div class="actions">
      <el-button :disabled="busy || !loaded || !key.trim()" @click="save">{{ $t("保存 API Key") }}</el-button>
      <el-button :disabled="busy || !configured || !!key.trim()" @click="test">{{ $t("测试连接") }}</el-button>
      <el-button :disabled="busy || !configured" @click="remove">{{ $t("删除 API Key") }}</el-button>
      <span v-if="busy" role="status">{{ $t("处理中…") }}</span>
    </div>
    <p v-if="key.trim() && configured">{{ $t("请先保存新 Key，再测试连接。") }}</p>
    <p v-if="message" role="status">{{ $t(message) }}</p>
    <p v-if="error" class="error" role="alert">{{ $t(error) }}</p>
    <el-button v-if="!loaded && !busy" @click="load">{{ $t("重新读取配置") }}</el-button>
    <details>
      <summary>{{ $t("如何获取 API Key？") }}</summary>
      <ol>
        <li>{{ $t("在浏览器访问 DeepSeek 开放平台：") }}<span class="platform-url">https://platform.deepseek.com/api_keys</span>{{ $t("，注册或登录账号。") }}</li>
        <li>{{ $t("进入「API keys」，创建一个 API Key，并复制到上方输入框。") }}</li>
        <li>{{ $t("点击「保存 API Key」，再点击「测试连接」。如提示余额不足，请在开放平台充值。") }}</li>
      </ol>
      <p>{{ $t("测试连接和生成评论会调用 DeepSeek API，按其平台规则计费。生成时会将目标标题或摘要发送给 DeepSeek。") }}</p>
    </details>
    </template>
    <p v-if="mode === 'platform' && message" role="status">{{ $t(message) }}</p>
    <p v-if="mode === 'platform' && error" class="error" role="alert">{{ $t(error) }}</p>
  </article>
</template>

<style scoped>
.deepseek-settings { padding: var(--space-xl); border-radius: var(--radius-lg); background: var(--color-fill-white); box-shadow: var(--shadow-bottom); display: grid; gap: var(--space-md); }
.heading { display: flex; justify-content: space-between; gap: var(--space-md); }
h2 { margin: 0 0 var(--space-xs); font-size:var(--font-card-title); font-weight:600; }
p { margin: 0; color: var(--color-text-secondary); font-size: var(--font-meta); }
.actions { display: flex; flex-wrap: wrap; gap: var(--space-sm); align-items: center; }
.error { color: var(--color-error-normal); }
summary { cursor: pointer; color: var(--color-text-primary); }
li { margin-bottom: var(--space-sm); line-height: 1.6; }
.platform-url { user-select: all; overflow-wrap: anywhere; }
</style>
