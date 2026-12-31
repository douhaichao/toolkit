<script setup>
import { computed } from 'vue'
import { downloadPlatforms } from '../shared/download-links.mjs'
import { platformLogoFor } from '../platformLogos'
const douyin = ''
const kuaishou = ''
const xhs = ''
const bilibili = ''

const props = defineProps({ channels: Boolean })
const platforms = computed(() => downloadPlatforms({ channels: props.channels }))
const logos = { douyin, kuaishou, xhs, bilibili, 'video-download': platformLogoFor('video-download') }
</script>

<template>
  <div class="download-platforms" :aria-label="$t(&quot;支持的平台，粘贴链接后自动识别&quot;)">
    <span v-for="platform in platforms" :key="platform.id" class="download-platform" data-test="download-platform">
      <img :src="logos[platform.id]" alt="" width="32" height="32" />
      <span>{{ $t(platform.label) }}</span>
    </span>
    <span class="automatic">{{ $t("自动识别，无需选平台") }}</span>
  </div>
  <router-link v-if="channels" class="article-entry" to="/console/dl">
    <img :src="platformLogoFor('wechat-mp')" alt="" width="24" height="24" />{{ $t(" 微信公众号 · 桌面端文章归档（不支持在此解析视频） ") }}</router-link>
</template>

<style scoped>
.download-platforms{display:flex;align-items:center;flex-wrap:wrap;gap:14px 20px;margin:0 0 20px;color:var(--color-text-secondary);font-size:16px}
.download-platform{display:inline-flex;align-items:center;gap:8px;min-height:44px;font-weight:500}
.download-platform img{width:32px;height:32px;object-fit:contain;border-radius:7px;flex:none}
.article-entry{display:flex;align-items:center;gap:8px;min-height:44px;margin:-8px 0 16px;color:var(--color-text-secondary);font-size:14px;text-decoration:none}
.article-entry img{object-fit:contain;flex:none}.article-entry:focus-visible{outline:3px solid #6941C6;outline-offset:3px}
.automatic{font-size:14px;color:var(--color-text-tertiary)}
@media(max-width:540px){.download-platforms{gap:12px 16px}.automatic{flex-basis:100%}}
</style>
