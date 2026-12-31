<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight } from '../icons/index.js'
import api from '../api'
import PricingPlans from '../components/PricingPlans.vue'

const router = useRouter()
const brand = ref(t('Toolkit 工具平台'))
const loggedIn = ref(typeof localStorage !== 'undefined' && !!localStorage.getItem('tk'))
const ctaTarget = computed(() => (loggedIn.value ? '/console' : '/login'))

const FAQ = [
  { q: '怎么收费？', a: '全平台VIP 按月 ¥39.9 或按年 ¥399，已开放平台的文案提取不限次数，并提供相应桌面客户端权益；AI 创作另按用量计费。具体以购买页列明的权益为准。' },
  { q: '免费版能做什么？', a: '注册即可免费使用「文本导出」：粘贴各平台分享链接，把视频里的口播提取成可复制的文字。' },
  { q: '免费版有次数限制吗？', a: '文本导出可免费使用，无需付费即可体验核心流程；桌面客户端全流程软件、优先提取队列等进阶功能需开通全平台VIP。' },
  { q: 'AI 创作怎么收费？和会员什么关系？', a: '两套计费相互独立。会员订阅（全平台VIP）提供已开放平台文案提取不限次及相应桌面客户端权益；文生视频 / 图生视频 / 文生图 / 图像编辑 / 视频延长 / 数字人合成 / 视频超清 / 视频理解 / 标题选题 / 音色库等 AI 创作按量计费，每次生成前明示金额、从钱包余额实时扣、失败自动退回。开通会员不等于赠送创作余额，AI 创作需单独充值钱包。' },
  { q: '钱包余额怎么充值？失败退不退？', a: '在控制台钱包页面充值即可用于 AI 创作按量扣费。每次生成前会明示本次金额，成功才扣、失败自动退回余额，不重复计费。' },
  { q: '文本解析（上传视频）会员能用吗？', a: '可以。开通全平台VIP 后，除按视频地址提取外，还可上传本地视频提取文案（文本解析），与多平台文案提取一并不限次使用。' },
  { q: '支持哪些支付方式？', a: '微信支付（虎皮椒收银）。支付成功后自动开通，无需人工确认；AI 创作的钱包充值同样用微信支付。支付宝通道正在对接中。' },
  { q: '支付后多久到账？', a: '支付成功后系统自动开通，通常即时生效，无需人工确认；如遇延迟可刷新控制台或联系客服。' },
  { q: '按月和按年怎么选？', a: '短期体验选按月 ¥39.9；长期使用选按年 ¥399 更划算。到期后可随时在控制台续费。' },
  { q: '到期后会怎样？', a: '到期后自动回到免费版（仅文本导出），账号与历史记录仍在，可随时在控制台续费恢复全平台VIP。' },
  { q: '一个账号可以多人使用吗？', a: '权益按账号计，建议每个账号单独使用；团队或多人批量需求可联系客服协助。' },
  { q: '是否提供发票 / 退款？', a: '如需发票请联系客服；虚拟服务一经开通一般不支持退款，建议先用免费版充分体验后再开通。' },
]

function toLanding(hash) { router.push({ path: '/', hash }) }

onMounted(async () => {
  try { const c = (await api.get('/api/config')).data; if (c.brand) brand.value = c.brand } catch (e) {}
})
import { locale, t } from '../i18n/index.js'
import ContactSupport from '../components/ContactSupport.vue'
</script>

<template>
  <div class="pg">
    <!-- 顶部导航 -->
    <header class="nav">
      <div class="wrap nav-in">
        <a class="logo" :href="$localePath('/')" @click.prevent="router.push($localePath('/'))">{{ brand }}</a>
        <nav class="links">
          <a @click="router.push('/')">{{ $t("官网首页") }}</a>
          <a @click="toLanding('#features')">{{ $t("功能") }}</a>
          <a @click="toLanding('#tools')">{{ $t("支持平台") }}</a>
          <a class="cur">{{ $t("价格") }}</a>
        </nav>
        <div class="nav-cta">
          <a v-if="loggedIn" class="btn btn-primary" @click="router.push('/console')">{{ $t("进入控制台 ") }}<ArrowRight :size="16" /></a>
          <template v-else>
            <a class="btn btn-ghost" @click="router.push('/login')">{{ $t("登录") }}</a>
            <a class="btn btn-primary" @click="router.push('/login')">{{ $t("免费开始") }}</a>
          </template>
        </div>
      </div>
    </header>

    <!-- 页头 -->
    <section class="head">
      <div class="wrap">
        <div class="eyebrow">{{ $t("价格与套餐") }}</div>
        <h1>{{ $t("会员权益与 AI 创作费用") }}</h1>
        <p>{{ $t("全平台VIP 提供已开放平台文案提取与相应桌面客户端权益；AI 创作按用量计费。会员可按月或按年开通。") }}</p>
      </div>
    </section>

    <!-- 定价（卡片 + 对比矩阵） -->
    <section class="body">
      <div class="wrap">
        <PricingPlans />
      </div>
    </section>

    <!-- 计费说明：订阅解锁 vs AI 创作按量 -->
    <section class="billing">
      <div class="wrap wrap-narrow">
        <div class="bill-card">
          <h2>{{ $t("关于 AI 创作计费") }}</h2>
          <p>{{ $t("Toolkit 是内容创作与多平台互动工具，采用") }}<strong>{{ $t("两套相互独立") }}</strong>{{ $t("的计费方式，请按需选择：") }}</p>
          <div class="bill-grid">
            <div class="bill-col">
              <div class="bill-tag">{{ $t("会员订阅 · 全平台VIP") }}</div>
              <p>{{ $t("按月 ¥39.9 / 按年 ¥399，一次开通即解锁：多平台") }}<strong>{{ $t("文案提取不限次") }}</strong>{{ $t("、桌面客户端全流程、开放平台 API。适合高频提取文案的用户。") }}</p>
            </div>
            <div class="bill-col">
              <div class="bill-tag bill-tag-ai">{{ $t("AI 创作 · 钱包按量") }}</div>
              <p>{{ $t("文生视频 / 图生视频 / 文生图 / 图像编辑 / 视频延长 / 数字人合成 / 视频超清 / 视频理解 / 标题选题 / 音色库等，") }}<strong>{{ $t("每次生成前明示金额、从钱包余额实时扣、失败自动退回") }}</strong>{{ $t("，需单独充值钱包。") }}</p>
            </div>
          </div>
          <p class="bill-foot">{{ $t("开通会员不等于赠送创作余额；AI 创作按实际用量计费，与会员订阅互不影响。") }}</p>
        </div>
      </div>
    </section>

    <!-- FAQ -->
    <section id="faq" class="faq-sec">
      <div class="wrap wrap-narrow">
        <h2>{{ $t("常见问题") }}</h2>
        <el-collapse>
          <el-collapse-item v-for="(item, i) in FAQ" :key="i" :title="$t(item.q)" :name="i">
            <div class="faq-a">{{ $t(item.a) }}</div>
          </el-collapse-item>
        </el-collapse>
      </div>
    </section>

    <!-- CTA -->
    <section class="cta">
      <div class="wrap cta-in">
        <h2>{{ $t("准备好了就开始") }}</h2>
        <p>{{ $t("按需开通，随时可升级。") }}</p>
        <a class="btn btn-primary btn-lg" @click="router.push(ctaTarget)">
          {{ $t(loggedIn ? '进入控制台' : '免费注册') }} <ArrowRight :size="18" />
        </a>
      </div>
    </section>

    <footer class="foot">
      <div class="wrap foot-bottom">
        © 2026 {{ brand }} · <a @click="router.push('/')">{{ $t("返回官网") }}</a>
      </div>
    <ContactSupport v-if="locale === 'en'" /></footer>
  </div>
</template>

<style scoped>
.pg { background: var(--color-fill-white); color: var(--color-text-secondary); }
.wrap { max-width: 1120px; margin: 0 auto; padding: 0 24px; }
.wrap-narrow { max-width: 760px; }

.btn { display: inline-flex; align-items: center; gap: 6px; height: 40px; padding: 0 18px;
  border-radius: var(--radius-m); font-size: var(--font-size-body); font-weight: 600; cursor: pointer;
  white-space: nowrap; border: 1px solid transparent; transition: all .15s; }
.btn-lg { height: 46px; padding: 0 24px; font-size: var(--font-size-body); }
.btn-primary { background: var(--cloud-primary, #2563eb); color: #fff; }
.btn-primary:hover { background: var(--cloud-primary-hover, #1d4ed8); }
.btn-ghost { color: var(--color-text-primary); background: transparent; }
.btn-ghost:hover { background: var(--color-list-hover); }

.nav { position: sticky; top: 0; z-index: 20; background: var(--color-fill-white);
  border-bottom: 1px solid var(--color-border-primary); }
.nav-in { height: 64px; display: flex; align-items: center; gap: 24px; }
.logo { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); cursor: pointer; }
.links { display: flex; gap: 22px; flex: 1; }
.links a { color: var(--color-text-secondary); cursor: pointer; font-size: var(--font-size-body); }
.links a:hover, .links a.cur { color: var(--color-text-primary); }
.links a.cur { font-weight: 600; }
.nav-cta { display: flex; gap: 10px; }

.head { padding: 64px 0 8px; text-align: center; background:
  radial-gradient(1000px 320px at 50% -20%, var(--primitive-light-brown-1), transparent 60%); }
.eyebrow { display: inline-block; font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-brand);
  background: var(--primitive-light-brown-1); border: 1px solid var(--primitive-light-brown-4);
  padding: 4px 12px; border-radius: var(--radius-pill); margin-bottom: 16px; }
.head h1 { font-size: var(--font-size-page-title); font-weight: 700; color: var(--color-text-primary); margin: 0 0 12px; }
.head p { font-size: var(--font-size-body); color: var(--color-text-tertiary); max-width: 600px; margin: 0 auto; line-height: 1.6; }

.body { padding: 40px 0 64px; }

.billing { padding: 8px 0 40px; }
.bill-card { background: var(--color-fill-white); border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg); padding: 26px 24px; }
.bill-card h2 { font-size: var(--font-size-section-title); font-weight: 700; color: var(--color-text-primary); margin: 0 0 10px; }
.bill-card > p { font-size: var(--font-size-body); color: var(--color-text-secondary); line-height: 1.7; margin: 0 0 16px; }
.bill-card strong { color: var(--color-text-primary); font-weight: 600; }
.bill-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; }
.bill-col { background: var(--color-fill-primary); border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-m); padding: 16px 16px 4px; }
.bill-col p { font-size: var(--font-size-meta); color: var(--color-text-secondary); line-height: 1.7; margin: 0 0 12px; }
.bill-tag { display: inline-flex; align-items: center; font-size: var(--font-size-meta); font-weight: 600;
  color: var(--color-text-brand); background: var(--color-nav-bg); border: 1px solid var(--primitive-light-brown-4);
  padding: 3px 10px; border-radius: var(--radius-pill); margin-bottom: 10px; }
.bill-tag-ai { color: #2563eb; background: rgba(37, 99, 235, .08); border-color: rgba(37, 99, 235, .22); }
.bill-foot { font-size: var(--font-size-meta); color: var(--color-text-tertiary); line-height: 1.6; margin: 14px 0 0; }
@media (max-width: 640px) { .bill-grid { grid-template-columns: 1fr; } }

.faq-sec { padding: 8px 0 64px; }
.faq-sec h2 { text-align: center; font-size: var(--font-size-section-title); font-weight: 700; color: var(--color-text-primary); margin: 0 0 28px; }
.faq-a { color: var(--color-text-secondary); line-height: 1.7; font-size: var(--font-size-body); }

.cta { padding: 64px 0; background: var(--grad-page); }
.cta-in { text-align: center; }
.cta h2 { color: var(--color-text-primary); font-size: var(--font-size-page-title); font-weight: 700; margin: 0 0 10px; }
.cta p { color: var(--color-text-secondary); font-size: var(--font-size-body); margin: 0 0 22px; }
.cta .btn-primary { background: var(--grad-primary); color: #fff; }
.cta .btn-primary:hover { background: var(--grad-primary-hover); }

.foot { background: var(--color-fill-primary); border-top: 1px solid var(--color-border-primary); }
.foot-bottom { padding: 20px 0; text-align: center; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.foot-bottom a { color: var(--color-text-secondary); cursor: pointer; }
.foot-bottom a:hover { color: var(--color-text-primary); }

@media (max-width: 640px) {
  .links { display: none; }
  .head h1 { font-size: var(--font-size-page-title); }
}
</style>
