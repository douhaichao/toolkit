<script setup>
import { computed } from 'vue'
import { Download, RotateCcw, ScanLine } from '../../icons/index.js'

const props = defineProps({
  qr: { type: Object, default: null },
  busy: Boolean,
  savedPath: { type: String, default: '' },
})
defineEmits(['refresh', 'save'])
const ready = computed(() => props.qr?.status === 'ready' && /^data:image\/(png|jpeg);base64,/.test(props.qr.imageDataUrl || ''))
const tone = computed(() => ['expired', 'error'].includes(props.qr?.status) ? 'warning' : 'info')
</script>

<template>
  <section class="login-qr" :aria-label="$t(&quot;平台扫码登录&quot;)">
    <div class="login-qr__image">
      <img v-if="ready" :src="qr.imageDataUrl" :alt="$t(&quot;当前会话的平台登录二维码&quot;)" width="224" height="224" />
      <div v-else class="login-qr__placeholder">
        <ScanLine :size="32" :stroke-width="1.33" aria-hidden="true" />
        <span>{{ qr?.status === 'scanned' ? $t("等待手机确认") : $t("等待可用二维码") }}</span>
      </div>
    </div>
    <el-alert :title="$t(qr?.detail) || $t(&quot;正在读取平台二维码，请保持登录浏览器打开&quot;)" :type="tone" :closable="false" show-icon />
    <p class="login-qr__notice">{{ $t("可保存图片，通过微信私发给知情同意的账号本人。请使用平台登录页指定的 App 扫码，确认是在登录这台电脑；不要发送到群聊。") }}</p>
    <div class="login-qr__actions">
      <el-button :disabled="busy || qr?.status === 'scanned'" size="small" @click="$emit('refresh')">
        <RotateCcw :size="20" :stroke-width="1.33" aria-hidden="true" /><span>{{ $t("刷新二维码") }}</span>
      </el-button>
      <el-button :disabled="busy || !ready" size="small" @click="$emit('save')">
        <Download :size="20" :stroke-width="1.33" aria-hidden="true" /><span>{{ $t("保存二维码图片") }}</span>
      </el-button>
    </div>
    <p v-if="savedPath" class="login-qr__saved" role="status">{{ $t("图片已保存：") }}<code>{{ savedPath }}</code></p>
    <p class="login-qr__notice">{{ $t("保存的图片不会自动更新，过期或刷新后需要重新保存发送。扫码成功仍需核实账号身份。本次仅保存到本机，尚未接入服务端同步。") }}</p>
  </section>
</template>

<style scoped>
.login-qr { display: grid; gap: var(--space-md); margin: var(--space-lg) 0; }
.login-qr__image { justify-self: center; padding: var(--space-lg); background: var(--color-white, #fff); }
.login-qr__image img { display: block; object-fit: contain; max-width: 100%; image-rendering: pixelated; }
.login-qr__placeholder { width: 224px; height: 160px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: var(--space-lg); color: var(--color-text-tertiary); }
.login-qr__actions { display: flex; flex-wrap: wrap; justify-content: center; gap: var(--space-sm); }
.login-qr__actions .el-button { margin: 0; }
.login-qr__notice { margin: 0; color: var(--color-text-tertiary); font-size: var(--font-meta); line-height: 1.5; }
.login-qr__saved { margin: 0; overflow-wrap: anywhere; color: var(--color-success-normal); font-size: var(--font-meta); user-select: text; }
</style>
