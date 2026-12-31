<script setup>
// 注册登录页：左侧品牌区承载核心能力介绍（让没登录的访客先看懂平台能干什么），
// 右侧表单区。全页常驻「返回首页」入口——进来后不想注册也能原路退回官网，
// 不用手动删 URL。浅色品牌区与白色表单遵循 DESIGN-SYSTEM。
import { ref, onMounted, onUnmounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowLeft, FileText, Clapperboard, UserSquare, Send, MessageSquare,
  ShieldCheck, Wallet, MonitorSmartphone, QrCode, RefreshCw, CheckCircle2,
} from '../icons/index.js'
import api, { apiErr } from '../api'
import { useUser } from '../store'
import BrandLogo from '../components/BrandLogo.vue'

const router = useRouter()
const route = useRoute()
const returnTarget = () => {
  const target = route.query.redirect
  return typeof target === 'string' && /^\/console(?:\/|$)/.test(target) && !target.includes('\\') ? target : '/console'
}
const store = useUser()
const mode = ref('login')            // login | register | qr（小程序扫码）
const form = ref({ username: '', password: '' })
const agreed = ref(false)
const loading = ref(false)
const ref_code = new URLSearchParams(location.search).get('ref') || ''

// ---- 小程序扫码登录 ----
// 流程：本页拿一张小程序码（scene=ticket）→ 轮询 /api/wx/qr/status/{ticket}
//   → 用户在小程序里点「确认登录」→ 这边轮到 confirmed 拿 token 落地。
// ticket 一次性、5 分钟过期，过期就换一张新码（见 app/api/wx_miniapp.py 的注释）。
const qr = ref({ image: '', ticket: '', state: 'idle', error: '' })  // idle|loading|pending|scanned|expired|error
let qrTimer = null

function stopQrPoll() {
  if (qrTimer) { clearInterval(qrTimer); qrTimer = null }
}

async function createQr() {
  stopQrPoll()
  qr.value = { image: '', ticket: '', state: 'loading', error: '' }
  try {
    const { data } = await api.post('/api/wx/qr/create')
    qr.value = { image: data.image, ticket: data.ticket, state: 'pending', error: '' }
    // 服务端 TTL 300s，这里按 2s 轮一次；到期后由 status 返回 expired 收尾
    qrTimer = setInterval(pollQr, 2000)
  } catch (e) {
    // 没配小程序 AppID/Secret 时后端回 501 —— 直接说清楚，别让用户对着转圈猜
    qr.value = { image: '', ticket: '', state: 'error', error: apiErr(e, '二维码获取失败') }
  }
}

async function pollQr() {
  if (!qr.value.ticket) return
  try {
    const { data } = await api.get('/api/wx/qr/status/' + encodeURIComponent(qr.value.ticket))
    if (data.status === 'scanned') { qr.value.state = 'scanned'; return }
    if (data.status === 'expired') { qr.value.state = 'expired'; stopQrPoll(); return }
    if (data.status === 'confirmed' && data.token) {
      stopQrPoll()
      store.setToken(data.token)
      await store.loadConfig(); await store.loadMe()
      ElMessage.success('登录成功')
      router.push(returnTarget())
    }
  } catch (e) { /* 网络抖动继续轮，过期由服务端判定 */ }
}

function switchMode(m) {
  mode.value = m
  if (m === 'qr') { if (qr.value.state !== 'pending' && qr.value.state !== 'scanned') createQr() }
  else stopQrPoll()
}

onMounted(() => { if (mode.value === 'qr') createQr() })
onUnmounted(stopQrPoll)

// 核心能力：给未登录访客看的「平台能干什么」，与官网首页口径一致。
const FEATURES = [
  { icon: FileText, title: '素材采集与视频理解', desc: '整理素材、提取对白，生成提示词与镜头参考' },
  { icon: Clapperboard, title: 'AI 创作', desc: '生成视频、配图与文案，处理产品图和视频画面' },
  { icon: UserSquare, title: '数字人口播', desc: '形象、文案与音色，合成配音对口型成片' },
  { icon: Send, title: '多平台发布', desc: '桌面客户端管理发布账号、内容与任务' },
  { icon: MessageSquare, title: '互动工作台', desc: 'Windows 客户端执行，按当前版本与会员权限使用' },
]

const TRUST = [
  { icon: Wallet, text: '按量计费 · 失败自动退回' },
  { icon: ShieldCheck, text: '密钥本机加密 · 不上传' },
  { icon: MonitorSmartphone, text: '网页免安装 · Win/Mac 客户端' },
]

function goHome() { router.push('/') }

async function submit() {
  const kind = mode.value
  if (!form.value.username || !form.value.password) {
    ElMessage.warning('请输入用户名和密码'); return
  }
  if (kind === 'register' && !agreed.value) {
    ElMessage.warning('请先阅读并同意《用户协议》和《隐私政策》'); return
  }
  loading.value = true
  try {
    const body = { ...form.value }
    if (kind === 'register') body.referral_code = ref_code
    const { data } = await api.post('/api/' + kind, body)
    store.setToken(data.token)
    await store.loadConfig(); await store.loadMe()
    router.push(returnTarget())
  } catch (e) {
    ElMessage.error(apiErr(e, kind === 'login' ? '登录失败' : '注册失败'))
  } finally { loading.value = false }
}
</script>

<template>
  <div class="auth">
    <!-- 返回首页：常驻左上角，窄屏也在（此前只有左侧品牌区的 logo 可点，窄屏被隐藏后就出不去了） -->
    <button type="button" class="home-link" @click="goHome">
      <ArrowLeft :size="15" /><span>{{ $t("返回首页") }}</span>
    </button>

    <div class="authcard">
      <!-- 左：品牌 + 核心能力 -->
      <aside class="side">
        <div class="side-bg" aria-hidden="true"><i class="orb o1" /><i class="orb o2" /></div>
        <div class="side-in">
          <router-link :to="$localePath('/')" class="brand" :title="$t(&quot;返回首页&quot;)"><BrandLogo :size="44" /></router-link>
          <h1 class="side-title">{{ $t("内容创作与多平台互动工具") }}</h1>
          <p class="side-sub">{{ $t("素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。各端可用能力不同。") }}</p>

          <ul class="feats">
            <li v-for="f in FEATURES" :key="f.title">
              <span class="fi"><component :is="f.icon" :size="16" /></span>
              <span class="ft">
                <b>{{ $t(f.title) }}</b>
                <em>{{ $t(f.desc) }}</em>
              </span>
            </li>
          </ul>

          <ul class="trust">
            <li v-for="t in TRUST" :key="t.text">
              <component :is="t.icon" :size="13" /><span>{{ $t(t.text) }}</span>
            </li>
          </ul>
        </div>
      </aside>

      <!-- 右：表单 -->
      <section class="panel">
        <div class="panel-head">
          <BrandLogo :size="40" class="panel-logo" />
          <div class="seg">
            <button :class="{ on: mode === 'login' }" @click="switchMode('login')">{{ $t("登录") }}</button>
            <button :class="{ on: mode === 'register' }" @click="switchMode('register')">{{ $t("注册") }}</button>
            <button :class="{ on: mode === 'qr' }" @click="switchMode('qr')">
              <QrCode :size="14" />{{ $t(" 扫码 ") }}</button>
          </div>
        </div>

        <h2 class="panel-title">
          {{ $t(mode === 'qr' ? '微信扫码登录' : (mode === 'login' ? '欢迎回来' : '创建账号')) }}
        </h2>
        <p class="panel-sub">
          {{ $t(mode === 'qr'
            ? '用微信扫下面的小程序码，在手机上点一下「确认登录」即可。'
            : (mode === 'login' ? '登录后进入工作台，继续你的创作。' : '注册即可体验，基础能力有免费额度，无需信用卡。')) }}
        </p>

        <el-alert v-if="ref_code && mode !== 'qr'" type="success" :closable="false"
                  :title="$t(&quot;🎁 通过邀请链接注册，注册成功后你与邀请人都可获得奖励&quot;)"
                  style="margin-bottom:14px" />

        <!-- 扫码登录：小程序码 + 状态遮罩。ticket 一次性、5 分钟过期 -->
        <div v-if="mode === 'qr'" class="qr-wrap">
          <div class="qr-box">
            <img v-if="qr.image" :src="qr.image" :alt="$t(&quot;小程序登录码&quot;)" />
            <div v-else class="qr-ph">
              <RefreshCw v-if="qr.state === 'loading'" :size="22" class="spin" />
              <QrCode v-else :size="26" />
            </div>

            <!-- 已扫：盖住二维码，避免用户以为还要再扫一次 -->
            <div v-if="qr.state === 'scanned'" class="qr-mask">
              <CheckCircle2 :size="26" />
              <b>{{ $t("已扫描") }}</b>
              <span>{{ $t("请在手机上点「确认登录」") }}</span>
            </div>
            <div v-else-if="qr.state === 'expired'" class="qr-mask">
              <b>{{ $t("二维码已失效") }}</b>
              <button type="button" class="qr-refresh" @click="createQr">{{ $t("点击刷新") }}</button>
            </div>
          </div>

          <p v-if="qr.state === 'error'" class="qr-err">{{ $t(qr.error) }}</p>
          <p v-else class="qr-tip">{{ $t(" 打开微信「扫一扫」，扫码后在小程序里确认。") }}<br />{{ $t(" 还没登录过小程序？扫码后会先让你登录，登录完自动回到确认页。 ") }}</p>

          <button type="button" class="qr-alt" @click="switchMode('login')">{{ $t("用账号密码登录") }}</button>
        </div>

        <el-form v-else label-position="top" class="form" @submit.prevent>
          <el-form-item :label="$t(&quot;用户名&quot;)">
            <el-input v-model="form.username" size="large" :placeholder="$t(&quot;请输入用户名&quot;)" />
          </el-form-item>
          <el-form-item :label="$t(&quot;密码&quot;)">
            <el-input v-model="form.password" type="password" size="large" show-password
                      :placeholder="$t(&quot;请输入密码&quot;)" @keyup.enter="submit" />
          </el-form-item>

          <label v-if="mode === 'register'" class="agree">
            <el-checkbox v-model="agreed" />
            <span>{{ $t("我已阅读并同意 ") }}<router-link :to="$localePath('/terms')" target="_blank">{{ $t("《用户协议》") }}</router-link>{{ $t(" 和 ") }}<router-link :to="$localePath('/privacy')" target="_blank">{{ $t("《隐私政策》") }}</router-link>
            </span>
          </label>

          <button type="button" class="submit" :disabled="loading" @click="submit">
            <span v-if="!loading">{{ $t(mode === 'login' ? '登 录' : '注 册') }}</span>
            <span v-else>{{ $t("处理中…") }}</span>
          </button>

          <p class="switch">
            <template v-if="mode === 'login'">{{ $t("还没有账号？") }}<a @click="switchMode('register')">{{ $t("立即注册") }}</a></template>
            <template v-else>{{ $t("已有账号？") }}<a @click="switchMode('login')">{{ $t("去登录") }}</a></template>
          </p>
        </el-form>

        <!-- 窄屏左侧品牌区被收起，这里补一条能力摘要 + 回首页，保证信息与出口都不丢 -->
        <div class="mini">
          <div class="mini-feats">
            <span v-for="f in FEATURES" :key="f.title">{{ $t(f.title) }}</span>
          </div>
          <router-link :to="$localePath('/')" class="mini-home"><ArrowLeft :size="13" />{{ $t("返回首页") }}</router-link>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.auth { position: relative; min-height: 100vh; display: grid; place-items: center; padding: 80px 24px 40px; background: #f8fbff; }
.home-link { position: absolute; top: 24px; left: 32px; display: inline-flex; align-items: center; gap: 8px; padding: 10px 12px; min-height: 44px; border-radius: var(--radius-m); font-size: var(--font-size-label); color: var(--color-text-secondary); text-decoration: none; background: #fff; border: 1px solid var(--color-border-secondary); }
.home-link:hover { color: var(--color-text-brand); border-color: #b8d1f5; }
.authcard { display: grid; grid-template-columns: 1fr 1fr; width: min(1040px,100%); border: 1px solid var(--color-border-secondary); border-radius: var(--radius-hero); overflow: hidden; background: #fff; box-shadow: 0 12px 40px rgba(37,99,235,.06); }
.side { position: relative; overflow: hidden; padding: 48px 40px; background: var(--grad-page); color: var(--color-text-primary); }
.side-bg { display: none; }
.side-in { position: relative; display: flex; flex-direction: column; height: 100%; }
.brand { display: inline-flex; text-decoration: none; }
.side-title { margin: 32px 0 16px; font-size: var(--font-size-display); font-weight: 700; line-height: 1.3; }
.side-sub { margin: 0 0 28px; font-size: var(--font-size-body); color: var(--color-text-secondary); line-height: 1.75; }
.feats { list-style: none; margin: 0; padding: 0; display: grid; gap: 20px; }
.feats li { display: flex; align-items: flex-start; gap: 12px; }
.fi { width: 40px; height: 40px; display: grid; place-items: center; flex: none; border-radius: 12px; background: rgba(255,255,255,.75); color: var(--color-text-brand); }
.ft { display: flex; flex-direction: column; gap: 4px; }
.ft b { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.ft em { font-size: var(--font-size-meta); color: var(--color-text-secondary); font-style: normal; line-height: 1.6; }
.trust { list-style: none; margin: auto 0 0; padding: 32px 0 0; display: flex; flex-wrap: wrap; gap: 12px; }
.trust li { display: inline-flex; align-items: center; gap: 6px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.trust svg { flex: none; }
.panel { padding: 48px 40px; align-self: center; }
.panel-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 32px; gap: 12px; }
.panel-logo { display: none; }
.seg { display: inline-flex; gap: 4px; padding: 4px; background: var(--color-fill-primary); border-radius: var(--radius-m); }
.seg button { border: 0; background: transparent; cursor: pointer; padding: 10px 16px; min-height: 42px; border-radius: 8px; color: var(--color-text-tertiary); font-size: var(--font-size-label); }
.seg button.on { background: #fff; color: var(--color-text-brand); box-shadow: var(--shadow-bottom); }
.seg button :deep(svg) { vertical-align: -2px; margin-right: 3px; }
.panel-title { margin: 0 0 8px; font-size: var(--font-size-section-title); font-weight: 700; color: var(--color-text-primary); }
.panel-sub { margin: 0 0 24px; font-size: var(--font-size-body); color: var(--color-text-tertiary); line-height: 1.7; }
.qr-wrap { display: flex; flex-direction: column; align-items: center; padding-top: 8px; }
.qr-box { position: relative; width: 200px; height: 200px; display: grid; place-items: center; border-radius: var(--radius-lg); overflow: hidden; background: #fff; border: 1px solid var(--color-border-secondary); }
.qr-box img { width: 100%; height: 100%; object-fit: contain; }
.qr-ph { color: var(--color-text-tertiary); }
.spin { animation: qrspin 1s linear infinite; }
@keyframes qrspin { to { transform: rotate(360deg); } }
.qr-mask { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; background: rgba(255,255,255,.96); padding: 16px; text-align: center; }
.qr-mask :deep(svg) { color: var(--color-success-normal); }
.qr-mask b { font-size: var(--font-size-body); color: var(--color-text-primary); font-weight: 600; }
.qr-mask span { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.qr-refresh { margin-top: 4px; padding: 8px 14px; min-height: 42px; border: 1px solid var(--color-border-secondary); border-radius: var(--radius-m); background: #fff; color: var(--color-text-primary); cursor: pointer; }
.qr-tip, .qr-err { margin: 16px 0 0; font-size: var(--font-size-meta); color: var(--color-text-tertiary); text-align: center; line-height: 1.7; }
.qr-err { color: var(--color-error-normal); }
.qr-alt { margin-top: 16px; min-height: 44px; background: transparent; border: 0; color: var(--color-text-brand); font-size: var(--font-size-label); cursor: pointer; }
.agree { display: flex; align-items: flex-start; gap: 8px; font-size: var(--font-size-meta); margin: 0 0 20px; line-height: 1.7; }
.agree a { color: var(--color-text-brand); text-decoration: none; }
.submit { width: 100%; min-height: 46px; padding: 12px; border: 0; border-radius: var(--radius-m); background: var(--grad-primary); color: #fff; font-size: var(--font-size-body); font-weight: 600; box-shadow: var(--grad-shadow); cursor: pointer; }
.submit:hover { background: var(--grad-primary-hover); }
.submit:disabled { opacity: .5; cursor: not-allowed; box-shadow: none; }
.switch { text-align: center; margin-top: 20px; color: var(--color-text-tertiary); font-size: var(--font-size-label); }
.switch a { color: var(--color-text-brand); cursor: pointer; }
.mini { display: none; }
@media(max-width:860px) {
  .auth { padding: 80px 16px 24px; }
  .authcard { grid-template-columns: 1fr; width: min(480px,100%); }
  .side { display: none; }
  .panel { padding: 32px 24px; }
  .panel-logo { display: inline-flex; }
  .panel-head { flex-wrap: wrap; }
  .home-link { top: 20px; left: 16px; }
  .mini { display: block; margin-top: 28px; padding-top: 20px; border-top: 1px solid var(--color-border-secondary); }
  .mini-feats { display: flex; flex-wrap: wrap; gap: 8px; }
  .mini-feats span { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
  .mini-home { display: inline-flex; align-items: center; gap: 6px; min-height: 44px; margin-top: 12px; text-decoration: none; font-size: var(--font-size-label); }
}
</style>
