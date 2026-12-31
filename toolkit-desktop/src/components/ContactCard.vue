<script setup>
// 联系方式卡 —— 对齐网页端「控制台首页」底部那条（web/src/views/Home.vue 的 .contact）：
// 左边二维码（可点开放大），右边微信号 + 复制按钮 + 一句说明。
// 数据全部来自 src/contact.js，改微信号只动那一处。
import { computed } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { locale, t } from '../i18n/index.js'
import { MessageCircle, Copy, Mail } from '../icons/index.js'
import { WECHAT_ID, CONTACT_QR, WHATSAPP_QR, copyText } from '../contact'
const contactQr = computed(() => locale.value === 'en' ? WHATSAPP_QR : CONTACT_QR)

defineProps({
  // 紧凑模式：给「设置」这类窄容器用，二维码小一圈、不显示邮箱行
  compact: { type: Boolean, default: false },
})

async function copy(value, label) {
  if (await copyText(value)) ElMessage.success(t('{label}已复制：{value}', { label: t(label), value }))
  else ElMessage.warning(t('复制失败，请手动记下{label}：{value}', { label: t(label), value }))
}
</script>

<template>
  <section v-if="contactQr" class="contact" :class="{ compact }">
    <el-image
      class="qr"
      :src="contactQr"
      :preview-src-list="[contactQr]"
      :preview-teleported="true"
      :hide-on-click-modal="true"
      fit="contain"
      :alt="locale === 'en' ? 'WhatsApp support QR code' : '客服微信二维码'"
    />
    <div class="ct-main">
      <div class="ct-title"><MessageCircle :size="20" />{{ locale === 'en' ? 'Contact us · WhatsApp' : '联系我们 · 客服微信' }}</div>
      <div v-if="locale !== 'en'" class="ct-id">
        <span class="ct-label">微信号</span>
        <b class="ct-num selectable">{{ WECHAT_ID }}</b>
        <button class="ct-copy" @click="copy(WECHAT_ID, '微信号')">
          <Copy :size="13" />复制
        </button>
      </div>







      <div class="ct-tip">{{ locale === 'en' ? 'Scan the QR code to add me on WhatsApp for subscriptions, top-ups, support or business enquiries.' : '扫码添加，或在微信里搜索上面的微信号。开通、充值、使用问题与合作都可以直接找我。' }}</div>
    </div>
  </section>
</template>

<style scoped>
/* 绿色浅渐变底，与网页端同一张卡；六色轮换里的「绿」在首页只此一处，不与功能卡抢眼 */
.contact { display: flex; align-items: center; gap: var(--space-lg);
  padding: var(--space-lg) var(--space-xl); border-radius: 18px;
  background: #f8f9fc; border:1px solid var(--color-border-secondary);
  box-shadow: none; }
.qr { width: 104px; height: 104px; flex: none; padding: 6px; border-radius: 10px; background: #fff;
  box-shadow: 0 2px 8px rgba(16, 24, 40, .06); cursor: zoom-in; }
.contact.compact { padding: var(--space-md) var(--space-lg); gap: var(--space-md); }
.contact.compact .qr { width: 76px; height: 76px; }

.ct-main { min-width: 0; }
.ct-title { display: flex; align-items: center; gap: 6px; font-size: var(--font-card-title); font-weight: 600;
  color: var(--color-text-primary); }
.ct-title svg { color: var(--color-success-normal); flex: none; }
.ct-id { display: flex; align-items: center; gap: var(--space-sm); margin-top: var(--space-sm);
  flex-wrap: wrap; }
.ct-label { font-size: var(--font-label); color: var(--color-text-tertiary); }
.ct-num { font-size: 16px; font-weight: 600; color: var(--color-text-primary);
  font-variant-numeric: tabular-nums; letter-spacing: .02em; }
.ct-mail { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); }
.ct-copy { display: inline-flex; align-items: center; gap: 4px; cursor: pointer; padding: 4px 10px;
  border: 1px solid var(--color-border-secondary); border-radius: var(--radius-m);
  background: #fff; color: var(--color-text-secondary); font-size: var(--font-meta); }
.ct-copy:hover { color: var(--color-text-primary); border-color: var(--color-success-normal); }
.ct-tip { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: var(--space-sm); line-height: 1.6; }

@media (max-width: 900px) {
  .contact { flex-wrap: wrap; gap: var(--space-md); }
}
</style>
