<script setup>
// 产品页：数字人口播（原首页 #showcase / #how / #why / #scenes 与数字人计费说明）。
import { reactive, computed } from 'vue'
import { ArrowRight, Check, Film, UserSound } from '../../icons/index.js'
import SiteNav from '../../components/site/SiteNav.vue'
import SiteFooter from '../../components/site/SiteFooter.vue'
import SiteFaq from '../../components/site/SiteFaq.vue'
import SiteCta from '../../components/site/SiteCta.vue'
import { consoleTarget } from '../../site/sitePages.js'
import { SHOWCASE, DH_STEPS, DH_WHY, DH_SCENES, SECURITY, color, faqFor } from '../../site/siteContent.js'

const loggedIn = typeof localStorage !== 'undefined' && !!localStorage.getItem('tk')
const startTarget = consoleTarget('/console/ai/digital-human', loggedIn)
const reduceMotion = typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// 每格是否可播：视频 404 / 解码失败即置 false，该格隐藏；全部失败时整节显示占位说明。
// 渲染「已过滤的计算属性」而不是对常量 v-for + v-show：常量块会被编译器静态缓存，v-show 失效。
const shcOk = reactive(SHOWCASE.map(() => true))
const shcList = computed(() => SHOWCASE
  .map((s, i) => ({ ...s, tone: color(i) }))   // 配色跟原始下标走，过滤后不串色
  .filter((_, i) => shcOk[i]))
function onShcError(key) {
  const i = SHOWCASE.findIndex((s) => s.key === key)
  if (i >= 0) shcOk[i] = false
}
function toShowcase() {
  document.getElementById('showcase')?.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth' })
}
</script>

<template>
  <div class="site">
    <SiteNav />

    <section class="page-hero">
      <div class="wrap page-hero-in">
        <div>
          <span class="kicker"><UserSound :size="14" />{{ $t("数字人口播") }}</span>
          <h1>{{ $t("一张人物图，也能开口说话") }}</h1>
          <p class="lead">{{ $t("形象、文案、音色，凑齐这三样就能合成。形象只用给一次，之后每条片只换文案；不想露脸选 AI 形象，也能复刻自己的声音。") }}</p>
          <div class="hero-btns">
            <router-link :to="$localePath(startTarget)" class="btn btn-primary btn-lg">{{ $t("开始合成") }}<ArrowRight :size="16" /></router-link>

          </div>
        </div>

      </div>
    </section>

    <!-- 样片墙：全部是本平台真实合成的成片 -->
    <section v-if="shcList.length" id="showcase" class="sec">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("先看成片效果") }}</h2>
          <p>{{ $t("下面每一条都是用本平台真实合成的，出镜形象均由 AI 生成，全程没有真人拍摄。") }}</p>
        </div>
        <div v-if="shcList.length" class="shc-grid">
          <figure v-for="s in shcList" :key="s.key" class="shc-item">
            <div class="shc-media">
              <video :src="s.video" :poster="s.poster" controls playsinline preload="metadata"
                     @error="onShcError(s.key)" :aria-label="$t('{name} 数字人成片示例', { name: $t(s.title) })"></video>
            </div>
            <figcaption>
              <span class="shc-tag" :class="'st-' + s.tone">{{ $t(s.tag) }}</span>
              <b>{{ $t(s.title) }}</b>
              <em>{{ $t(s.note) }}</em>
            </figcaption>
          </figure>
        </div>
        <div v-else class="shc-empty">
          <div class="ic-chip ic-chip-lg"><Film :size="26" /></div>
          <b>{{ $t("样片正在制作中") }}</b>
          <p>{{ $t("这里会放真实合成的数字人成片：AI 人物出镜、同形象换文案、一张图出镜各一条。") }}</p>
          <router-link :to="$localePath(startTarget)" class="btn btn-primary">{{ $t("先自己生成一条试试") }}<ArrowRight :size="16" /></router-link>
        </div>
      </div>
    </section>

    <!-- 三步出片 -->
    <section class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("三步出片") }}</h2>
          <p>{{ $t("形象、文案、音色，凑齐这三样就能合成。形象只用给一次，之后每条片只换文案。") }}</p>
        </div>
        <div class="grid grid-3">
          <div v-for="(s, i) in DH_STEPS" :key="s.title" class="card step">
            <div class="step-no">{{ $t(i + 1) }}</div>
            <div class="ic-chip"><component :is="s.icon" :size="20" /></div>
            <h3>{{ $t(s.title) }}</h3>
            <p>{{ $t(s.desc) }}</p>
            <div class="step-hint">{{ $t(s.hint) }}</div>
          </div>
        </div>
        <ul class="safe-row">
          <li v-for="s in SECURITY" :key="s.title">
            <span class="ic-chip ic-chip-sm"><component :is="s.icon" :size="16" /></span>
            <span class="safe-txt"><b>{{ $t(s.title) }}</b><em>{{ $t(s.desc) }}</em></span>
          </li>
        </ul>
      </div>
    </section>

    <!-- 为什么用它做数字人 -->
    <section class="sec">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("为什么用它做数字人") }}</h2>
          <p>{{ $t("不只是能对上口型——形象、声音、文案、费用这四件事都替你解决了。") }}</p>
        </div>
        <div class="grid grid-3">
          <div v-for="(f, i) in DH_WHY" :key="f.title" class="card feat">
            <div class="vtile" :class="'vt-' + color(i)"><component :is="f.icon" :size="32" weight="fill" /></div>
            <h3>{{ $t(f.title) }}</h3>
            <p>{{ $t(f.desc) }}</p>
          </div>
        </div>
      </div>
    </section>

    <!-- 场景 -->
    <section class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("大家拿它做什么") }}</h2>
          <p>{{ $t("共同点是「同一个人要反复说不同的话」——这正是数字人最省事的场景。") }}</p>
        </div>
        <div class="grid grid-4">
          <div v-for="s in DH_SCENES" :key="s.title" class="card scene">
            <div class="ic-chip"><component :is="s.icon" :size="20" /></div>
            <h3>{{ $t(s.title) }}</h3>
            <p>{{ $t(s.desc) }}</p>
          </div>
        </div>
      </div>
    </section>

    <!-- 计费：合成前明示金额 -->
    <section class="sec">
      <div class="wrap">
        <div class="bill-card">
          <div class="bill-head">
            <span class="ic-chip"><UserSound :size="18" /></span>
            <h2>{{ $t("数字人合成怎么算钱") }}</h2>
          </div>
          <ul class="check-list">
            <li><Check :size="15" /> <span><b>{{ $t("配音") }}</b>{{ $t("：按文案字数计费。") }}</span></li>
            <li><Check :size="15" /> <span><b>{{ $t("对口型") }}</b>{{ $t("：按成片实际秒数计费（成片时长 ≈ 配音时长），有最低收费。") }}</span></li>
            <li><Check :size="15" /> <span><b>{{ $t("点合成前会弹窗") }}</b>{{ $t("写清「配音 ¥X + 对口型 ¥Y = 合计约 ¥Z」和当前余额，确认后才扣。") }}</span></li>
            <li><Check :size="15" /> <span><b>{{ $t("合成失败自动全额退回") }}</b>{{ $t("钱包余额，不用找客服。") }}</span></li>
          </ul>
          <p class="bill-note">{{ $t("具体单价以工作台价目表为准，登录后从「数字人口播」进入可查看实时报价。数字人合成按量从钱包扣费，与会员订阅相互独立，") }}<router-link :to="$localePath('/pricing')">{{ $t("查看订阅套餐") }}</router-link>。</p>
        </div>
      </div>
    </section>

    <SiteFaq :items="faqFor('digital-human')" />
    <SiteCta :title="$t(&quot;现在就合成第一条口播&quot;)" :sub="$t(&quot;上传出镜素材或选择 AI 形象，给一段文案、选一个音色即可。&quot;)" :action="$t(&quot;开始合成&quot;)" :to="startTarget" />
    <SiteFooter />
  </div>
</template>

<style scoped>
.hero-sample { justify-self: center; width: min(320px, 100%); margin: 0; }
.hero-sample video { display: block; width: 100%; aspect-ratio: 9 / 16; object-fit: cover; border-radius: var(--radius-media);
  border: 1px solid var(--dark-border-strong); background: #000; box-shadow: 0 24px 80px rgba(37, 99, 235, .25); }
.hero-sample figcaption { margin-top: 12px; text-align: center; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }

/* 样片墙：列数跟着条数走（auto-fit），.shc-item 的 max-width 防止格数少时把 9:16 竖屏拉成巨型竖条 */
.shc-grid { display: grid; gap: 20px; justify-content: center; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
.shc-item { margin: 0; max-width: 300px; justify-self: center; width: 100%; }
.shc-media { border-radius: var(--radius-hero); overflow: hidden; background: #000; border: 1px solid var(--dark-border); }
.shc-media video { display: block; width: 100%; aspect-ratio: 9 / 16; object-fit: cover; background: #000; }
.shc-item figcaption { display: flex; flex-direction: column; gap: 6px; padding: 14px 2px 0; }
.shc-tag { align-self: flex-start; font-size: var(--font-size-meta); font-weight: 600; padding: 2px 10px; border-radius: var(--radius-pill); }
.st-blue, .st-indigo { color: var(--color-category-insights); background: rgba(123, 150, 242, .14); }
.st-green { color: var(--color-category-download); background: rgba(44, 197, 205, .14); }
.st-purple { color: var(--color-category-human); background: rgba(168, 116, 247, .14); }
.st-amber { color: var(--color-category-video); background: rgba(246, 153, 90, .14); }
.st-rose { color: var(--color-category-image); background: rgba(244, 107, 187, .14); }
.shc-item figcaption b { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.shc-item figcaption em { font-size: var(--font-size-meta); line-height: 1.55; color: var(--color-text-tertiary); font-style: normal; }
.shc-empty { max-width: 560px; margin: 0 auto; text-align: center; padding: 48px 24px; border: 1px dashed var(--dark-border-strong);
  border-radius: var(--radius-hero); background: var(--color-fill-white); display: flex; flex-direction: column; align-items: center; gap: 10px; }
.shc-empty b { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.shc-empty p { font-size: var(--font-size-body); line-height: 1.7; color: var(--color-text-secondary); margin: 0 0 8px; }

.step { position: relative; }
.step-no { position: absolute; top: 18px; right: 20px; font-size: var(--font-size-page-title); font-weight: 700; color: rgba(255, 255, 255, .12); font-variant-numeric: tabular-nums; }
.step h3, .scene h3 { font-size: var(--font-size-card-title); color: var(--color-text-primary); margin: 16px 0 8px; }
.step p { font-size: var(--font-size-body); color: var(--color-text-secondary); margin: 0; line-height: 1.65; }
.step-hint { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--dark-border); font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-tertiary); }
.scene p { font-size: var(--font-size-meta); line-height: 1.65; color: var(--color-text-secondary); margin: 0; }
.safe-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 18px 24px; list-style: none; margin: 32px 0 0; padding: 24px 0 0; border-top: 1px solid var(--dark-border); }
.safe-row li { display: flex; align-items: flex-start; gap: 10px; }
.safe-txt { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.safe-txt b { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.safe-txt em { font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-tertiary); font-style: normal; }

.bill-card { max-width: 820px; margin: 0 auto; padding: 32px; border-radius: var(--radius-media); border: 1px solid var(--dark-border);
  background: radial-gradient(80% 90% at 0% 0%, rgba(147, 51, 234, .18), transparent 70%), var(--dark-surface); }
.bill-head { display: flex; align-items: center; gap: 12px; margin-bottom: 20px; }
.bill-head h2 { margin: 0; font-size: var(--font-size-section-title); font-weight: 700; color: var(--color-text-primary); }
.bill-note { margin: 20px 0 0; padding-top: 16px; border-top: 1px solid var(--dark-border); font-size: var(--font-size-meta); line-height: 1.7; color: var(--color-text-tertiary); }
.bill-note a { color: var(--color-text-brand); font-weight: 600; }
@media (max-width: 900px) { .safe-row { grid-template-columns: 1fr 1fr; } }
@media (max-width: 640px) {
  .safe-row { grid-template-columns: 1fr; }
  .shc-grid { grid-template-columns: 1fr; }
  .shc-item { max-width: 100%; }
  .bill-card { padding: 24px; }
}
</style>
