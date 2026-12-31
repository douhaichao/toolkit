<script setup>
import { computed } from 'vue'
import { t } from '../../i18n/index.js'
// 官网：开放平台介绍（公开页）。完整接口文档在登录后的「个人中心 → 开放平台」，
// 按游客 / 会员分档展示（AGENTS.md 开放平台三档）；公开页只介绍通用接口，不出现受限能力。
import { ArrowRight, Check, Crown, KeyRound, Plug } from '../../icons/index.js'
import SiteNav from '../../components/site/SiteNav.vue'
import SiteFooter from '../../components/site/SiteFooter.vue'
import SiteCta from '../../components/site/SiteCta.vue'
import { consoleTarget } from '../../site/sitePages.js'

const loggedIn = typeof localStorage !== 'undefined' && !!localStorage.getItem('tk')
const docsTarget = consoleTarget('/console/open', loggedIn)
const BASE = typeof location !== 'undefined' ? location.origin : 'https://site.example.invalid'

const APIS = [
  { method: 'POST', path: '/openapi/v1/{tool_id}/resolve', title: '链接解析', desc: '传入平台分享链接，单条或批量（单次最多 20 条）返回解析结果；消耗与网页端同一份工具权益。' },
  { method: 'POST', path: '/openapi/v1/transcribe', title: '视频转写', desc: '传入视频地址，服务器转写其中的语音，只返回文案与字数，不提供视频文件。' },
  { method: 'GET', path: '/openapi/v1/tools', title: '配额查询', desc: '返回各工具当前的开通状态与剩余次数，便于接入方自检。' },
]
const STEPS = [
  { title: '注册并查看文档', desc: '登录后在「个人中心 → 开放平台」查看完整接口文档与调用示例，游客也可以先看。' },
  { title: '开通会员，创建密钥', desc: '会员有效期内可新建 API 密钥（Key / Secret），可建多个分别授权给不同调用方，随时吊销。' },
  { title: '带上密钥调用接口', desc: '请求头带 X-Api-Key 与 X-Api-Secret；每次调用计入账号用量，记录可查。' },
]
const CURL = computed(() => `curl -X POST ${BASE}/openapi/v1/transcribe \\
  -H "X-Api-Key: <${t('你的Key')}>" \\
  -H "X-Api-Secret: <${t('你的Secret')}>" \\
  -H "Content-Type: application/json" \\
  -d '{"url":"<${t('视频地址')}>"}'`)
</script>

<template>
  <div class="site">
    <SiteNav />

    <section class="page-hero">
      <div class="wrap page-hero-in">
        <div>
          <span class="kicker"><Plug :size="14" />{{ $t("开放平台") }}</span>
          <h1>{{ $t("用 API 把") }}<span class="nobr">{{ $t("文案提取") }}</span>{{ $t("接进你的") }}<span class="nobr">{{ $t("工作流") }}</span></h1>
          <p class="lead">{{ $t("自助创建 API 密钥，按接口文档调用链接解析与视频转写。权益与额度和网页端共用同一账号，无需另开账户。") }}</p>
          <div class="hero-btns">
            <router-link :to="$localePath(docsTarget)" class="btn btn-primary btn-lg">{{ $t("查看接口文档") }}<ArrowRight :size="16" /></router-link>
            <router-link :to="$localePath('/pricing')" class="btn btn-glass btn-lg"><Crown :size="16" />{{ $t("了解会员") }}</router-link>
          </div>
        </div>
        <pre class="code-box" :aria-label="$t(&quot;接口调用示例&quot;)"><span class="code-bar" aria-hidden="true"><i /><i /><i /><em>POST /openapi/v1/transcribe</em></span>{{ $t(CURL) }}</pre>
      </div>
    </section>

    <section class="sec">
      <div class="wrap">
        <div class="sec-head"><h2>{{ $t("开放的接口") }}</h2><p>{{ $t("REST 风格，JSON 请求与返回；批量接口单次最多 20 条，逐条返回成功或失败原因。") }}</p></div>
        <div class="grid grid-3">
          <article v-for="a in APIS" :key="a.path" class="card api">
            <span class="api-method" :class="a.method === 'GET' ? 'is-get' : ''">{{ $t(a.method) }}</span>
            <h3>{{ $t(a.title) }}</h3>
            <code>{{ $t(a.path) }}</code>
            <p>{{ $t(a.desc) }}</p>
          </article>
        </div>
      </div>
    </section>

    <section class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head"><h2>{{ $t("三步接入") }}</h2><p>{{ $t("从注册到第一次调用，几分钟就能跑通。") }}</p></div>
        <ol class="steps">
          <li v-for="(s, i) in STEPS" :key="s.title">
            <span class="step-no">{{ $t(i + 1) }}</span>
            <div><h3>{{ $t(s.title) }}</h3><p>{{ $t(s.desc) }}</p></div>
          </li>
        </ol>
        <div class="notes">
          <p><KeyRound :size="16" />{{ $t("密钥等同账号凭证，请勿泄露；会员过期后已有密钥暂停调用，续费即恢复。") }}</p>
          <p><Check :size="16" />{{ $t("调用与网页端共用同一账号的权益与额度，每次调用均有记录。") }}</p>
        </div>
      </div>
    </section>

    <SiteCta :title="$t(&quot;现在开始接入&quot;)" :sub="$t(&quot;登录后即可查看完整接口文档；开通会员后创建密钥调用。&quot;)" :action="$t(&quot;查看接口文档&quot;)" :to="docsTarget" />
    <SiteFooter />
  </div>
</template>

<style scoped>
.api { display: flex; flex-direction: column; align-items: flex-start; gap: 10px; }
.api-method { padding: 2px 10px; border-radius: var(--radius-pill); font-size: var(--font-size-meta); font-weight: 700; letter-spacing: .02em;
  color: var(--color-text-brand); background: rgba(199, 210, 254, .12); }
.api-method.is-get { color: var(--color-success-normal); background: var(--color-success-bg); }
.api h3 { margin: 0; font-size: var(--font-size-card-title); color: var(--color-text-primary); }
.api code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: var(--font-size-meta); color: var(--color-text-secondary);
  padding: 2px 8px; border-radius: 6px; background: rgba(255, 255, 255, .06); word-break: break-all; }
.api p { margin: 0; font-size: var(--font-size-body); line-height: 1.65; color: var(--color-text-secondary); }
.steps { list-style: none; margin: 0 auto; padding: 0; max-width: 820px; display: grid; gap: 16px; }
.steps li { display: flex; align-items: flex-start; gap: 20px; padding: 24px; border-radius: var(--radius-lg); border: 1px solid var(--dark-border); background: var(--color-fill-white); }
.step-no { display: inline-flex; align-items: center; justify-content: center; flex: none; width: 36px; height: 36px; border-radius: 50%;
  font-weight: 700; color: var(--color-cta-text); background: var(--color-cta-bg); font-variant-numeric: tabular-nums; }
.steps h3 { margin: 4px 0 6px; font-size: var(--font-size-card-title); color: var(--color-text-primary); }
.steps p { margin: 0; font-size: var(--font-size-body); line-height: 1.65; color: var(--color-text-secondary); }
.notes { max-width: 820px; margin: 20px auto 0; display: grid; gap: 8px; }
.notes p { display: flex; align-items: flex-start; gap: 8px; margin: 0; font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-tertiary); }
.notes p :deep(svg) { flex: none; margin-top: 2px; color: var(--color-text-brand); }
</style>
