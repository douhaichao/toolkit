<template>
  <div class="login-page">
    <LanguageSwitcher class="login-language" />
    <!-- 左：品牌介绍区。窄窗口（<960px）自动隐藏，只留右侧表单 -->
    <aside class="intro">
      <div class="blob blob-a"></div>
      <div class="blob blob-b"></div>

      <div class="intro-inner">
        <div class="intro-brand">
          <span class="brand-tile"><BrandLogo :size="30" /></span>
          <span class="brand-word">{{ brand }}</span>
        </div>

        <h1 class="intro-title">{{ $t(" 让每个想法") }}<br />{{ $t("都有新的可能 ") }}</h1>
        <p class="intro-sub">{{ $t(" 素材下载、视频理解、数字人口播与发布互动， 在一个清晰的工作空间里开始创作。 ") }}</p>

        <ul class="feats">
          <li v-for="f in features" :key="f.title" class="feat">
            <span class="feat-icon"><component :is="f.icon" :size="24" weight="fill" /></span>
            <div class="feat-text">
              <div class="feat-title">{{ $t(f.title) }}</div>
              <div class="feat-desc">{{ $t(f.desc) }}</div>
            </div>
          </li>
        </ul>

        <div class="intro-tags">
          <span v-for="t in tags" :key="t" class="tag">{{ $t(t) }}</span>
        </div>
      </div>
    </aside>

    <!-- 右：登录 / 注册表单 -->
    <main class="panel">
      <div class="card">
        <div class="card-brand">
          <span class="brand-tile sm"><BrandLogo :size="24" /></span>
          <span class="brand-word">{{ brand }}</span>
        </div>

        <div class="seg">
          <span class="seg-ink" :class="{ right: mode === 'register' }"></span>
          <button type="button" class="seg-btn" :class="{ active: mode === 'login' }"
            @click="mode = 'login'">{{ $t("登录") }}</button>
          <button type="button" class="seg-btn" :class="{ active: mode === 'register' }"
            @click="mode = 'register'">{{ $t("注册") }}</button>
        </div>

        <div class="card-head">
          <h2 class="card-title">{{ $t(mode === 'login' ? '欢迎回来' : '创建账号') }}</h2>
          <p class="card-sub">
            {{ $t(mode === 'login' ? '登录后继续你未完成的创作' : '注册后查看创作工具与可用权益') }}
          </p>
        </div>

        <el-form label-position="top" class="form" @submit.prevent>
          <el-form-item :label="$t(&quot;用户名&quot;)">
            <el-input v-model="username" size="large" :placeholder="$t(&quot;请输入用户名&quot;)" @keyup.enter="submit">
              <template #prefix><User :size="20" class="fi" /></template>
            </el-input>
          </el-form-item>
          <el-form-item :label="$t(&quot;密码&quot;)">
            <el-input v-model="password" size="large" type="password" show-password
              :placeholder="$t(&quot;请输入密码&quot;)" @keyup.enter="submit">
              <template #prefix><Lock :size="20" class="fi" /></template>
            </el-input>
          </el-form-item>
          <el-form-item v-if="mode === 'register'" :label="$t(&quot;邀请码（选填）&quot;)">
            <el-input v-model="referral" size="large" :placeholder="$t(&quot;有邀请码可填写&quot;)" @keyup.enter="submit">
              <template #prefix><Gift :size="20" class="fi" /></template>
            </el-input>
          </el-form-item>

          <el-button type="primary" size="large" class="submit" :loading="loading" @click="submit">
            {{ $t(mode === 'login' ? '登 录' : '注册并登录') }}
          </el-button>
        </el-form>

        <el-collapse class="adv">
          <el-collapse-item name="handoff">
            <template #title>
              <span class="adv-title"><MonitorSmartphone :size="20" />{{ $t(" 从网页一键登录") }}</span>
            </template>
            <div class="adv-body">
              <el-input v-model="loginCode" size="default" :placeholder="$t(&quot;粘贴网页生成的登录码&quot;)"
                maxlength="16" class="code-input" @keyup.enter="submitCode">
                <template #append>
                  <el-button :loading="codeLoading" @click="submitCode">{{ $t("登录") }}</el-button>
                </template>
              </el-input>
              <div class="adv-hint">{{ $t("在网页端「登录桌面客户端」处生成登录码，粘贴到这里即可用同一账号登录，无需再输密码。") }}</div>
            </div>
          </el-collapse-item>
          <el-collapse-item v-if="!isProd" name="api">
            <template #title>
              <span class="adv-title"><Server :size="20" />{{ $t('后端地址（{base}）', { base }) }}</span>
            </template>
            <div class="adv-body">
              <!-- 环境快选：一键在开发（本机）/ 正式（线上）之间切换，避免手输带空格出错 -->
              <div class="env-picker">
                <button v-for="e in environments" :key="e.id" type="button" class="env-btn"
                  :class="{ active: activeBase === e.base }" @click="pickEnv(e)">
                  {{ $t(e.label) }}
                  <span class="env-url">{{ e.base }}</span>
                </button>
              </div>
              <el-input v-model="baseInput" size="default" placeholder="http://localhost:8000" @change="onBaseChange">
                <template #append>
                  <el-button :loading="testing" @click="testConn">{{ $t("测试") }}</el-button>
                </template>
              </el-input>
              <div class="adv-hint">{{ $t("所有数据均来自该后端接口；本机仅保存地址与登录态。") }}</div>
            </div>
          </el-collapse-item>
        </el-collapse>

        <div class="card-foot">{{ version ? 'v' + version + ' · ' : '' }}{{ $t("桌面客户端") }}</div>
      </div>
    </main>
  </div>
</template>

<script setup>
import LanguageSwitcher from '../components/LanguageSwitcher.vue'
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from '../i18n/messages.js'
import { getVersion } from '@tauri-apps/api/app'
import {
  Server, MonitorSmartphone, User, Lock, Gift,
  Mic, Sparkles, Captions, Clapperboard,
} from '../icons/index.js'
import { useUser } from '../store'
import BrandLogo from '../components/BrandLogo.vue'
import { getBaseUrl, setBaseUrl, ENVIRONMENTS } from '../config'
import { ping } from '../api'

const router = useRouter()
const user = useUser()

const mode = ref('login')
const username = ref('')
const password = ref('')
const referral = ref('')
const loading = ref(false)

// 左侧介绍：口径对齐 navCatalog 的侧栏分组，改功能时同步这里即可。
// 「数字人合成」是主线，排第一；「一键成片」已下线，不再出现在这里。
const features = [
  { icon: Clapperboard, title: '数字人口播',
    desc: '写一段想说的话就能出片：AI 配音、对口型、出镜形象都在一页里搞定' },
  { icon: Sparkles, title: '图像与视频创作',
    desc: '文生视频 / 图生视频 / AI 改图 / 标题话题，十余种模型在一个工作台里取用' },
  { icon: Captions, title: '口播转文字 · 文案改写',
    desc: '视频口播一键转成文字稿，再由 AI 改写成你自己的表达' },
  { icon: Mic, title: '音色复刻 · 专属声音',
    desc: '录一段样本复刻你的音色，之后所有成片都能用它配音' },
]
const tags = ['十余种 AI 创作工具', '支持自带 API Key', '成片本地导出']

const baseInput = ref(getBaseUrl())
const base = computed(() => getBaseUrl())

// 客户端版本号；浏览器预览无 Tauri 环境时留空，页脚自动省略版本前缀
const version = ref('')
onMounted(async () => {
  try { version.value = await getVersion() } catch (_) { /* 浏览器预览无 Tauri */ }
})

// 环境快选：开发（本机）/ 正式（线上）。选中即填入输入框并立即持久化，供一键切换。
const environments = ENVIRONMENTS
// 当前输入规整后的地址（去空白/尾斜杠），用于高亮命中的预设环境。
const activeBase = computed(() => String(baseInput.value || '').replace(/\s+/g, '').replace(/\/+$/, ''))
function pickEnv(e) {
  baseInput.value = e.base
  setBaseUrl(e.base)
}
// 手动改地址后失焦即持久化（规整由 setBaseUrl 内部完成，自动去空白/尾斜杠）。
function onBaseChange() {
  if (baseInput.value) { setBaseUrl(baseInput.value); baseInput.value = getBaseUrl() }
}

// 生产环境（打包后 vite build）隐藏「后端地址」入口——正式包固定连线上后端，不给用户改。
const isProd = import.meta.env.PROD
const testing = ref(false)

// —— 从网页一键登录（一次性登录码） ——
const loginCode = ref('')
const codeLoading = ref(false)
async function submitCode() {
  const c = loginCode.value.trim()
  if (!c) { ElMessage.warning('请粘贴网页生成的登录码'); return }
  codeLoading.value = true
  try {
    await persistBase()
    await user.loginWithCode(c)
    router.replace('/home')
  } catch (e) {
    ElMessage.error(e.message || '登录码无效或已过期')
  } finally {
    codeLoading.value = false
  }
}

const brand = computed(() => user.config?.brand === 'Toolkit工具平台' ? 'Toolkit' : (user.config?.brand || 'Toolkit'))

async function persistBase() {
  // setBaseUrl 内部会规整（去空白/尾斜杠）；直接写入避免比较时漏 trim 导致的地址错位。
  if (baseInput.value) setBaseUrl(baseInput.value)
}

async function testConn() {
  testing.value = true
  try {
    await persistBase()
    await ping(getBaseUrl())
    ElMessage.success('连接正常')
  } catch (e) {
    ElMessage.error('连接失败：' + (e.message || e))
  } finally {
    testing.value = false
  }
}

async function submit() {
  if (!username.value || !password.value) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  loading.value = true
  try {
    await persistBase()
    if (mode.value === 'login') await user.login(username.value, password.value)
    else await user.register(username.value, password.value, referral.value || undefined)
    router.replace('/home')
  } catch (e) {
    ElMessage.error(e.message || '操作失败')
  } finally {
    loading.value = false
  }
}
</script>



<style scoped>
.login-language { position: absolute; top: 20px; right: 24px; z-index: 2; }
.login-page { position:relative; min-height:100vh; height:100vh; display:flex; background:#fff; overflow:hidden; }
.intro { position:relative; flex:1 1 0; min-width:0; overflow:auto; display:flex; background:var(--grad-hero); color:var(--color-text-primary); }
.blob { display:none; }.intro-inner { width:100%; max-width:620px; margin:auto; padding:48px; }
.intro-brand { display:flex; align-items:center; gap:12px; margin-bottom:48px; }
.brand-tile { display:inline-flex; align-items:center; justify-content:center; width:48px; height:48px; border-radius:14px; background:white; }.brand-tile.sm { width:40px; height:40px; }
.brand-word { font-size:20px; font-weight:700; }.intro-title { margin:0; font-size: var(--font-display); line-height:48px; font-weight:700; }
.intro-sub { max-width:450px; margin:20px 0 0; font-size: var(--font-body); line-height:28px; color:var(--color-text-secondary);  font-weight: 400;}
.feats { list-style:none; display:grid; gap:24px; margin:32px 0 0; padding:0; }.feat { display:flex; align-items:flex-start; gap:16px; }
.feat-icon { width:48px; height:48px; flex:none; border-radius:50%; display:flex; align-items:center; justify-content:center; background:#8b3df3; color:#fff; }.feat:nth-child(2) .feat-icon { background:#ee37a2; }.feat:nth-child(3) .feat-icon { background:#456de5; }.feat:nth-child(4) .feat-icon { background:#00a9b2; }
.feat-title { font-size:var(--font-card-title); line-height:var(--line-card-title); font-weight:600; }.feat-desc { margin-top:4px; font-size: var(--font-body); line-height: var(--line-body); color:var(--color-text-secondary);  font-weight: 400;}
.intro-tags { display:flex; flex-wrap:wrap; gap:8px; margin-top:32px; }.tag { border-radius:999px; padding:5px 12px; font-size: var(--font-meta); background:rgba(255,255,255,.7); color:var(--color-text-secondary); }
.panel { flex:none; width:480px; display:flex; justify-content:center; padding:84px 32px 32px; overflow-y:auto; background:#fff; }.card { width:360px; max-width:100%; margin:auto; }
.card-brand { display:none; align-items:center; gap:12px; margin-bottom:32px; }
.seg { position:relative; display:flex; padding:4px; border-radius:12px; background:#f8f9fc; }.seg-ink { position:absolute; top:4px; left:4px; width:calc(50% - 4px); height:calc(100% - 8px); border-radius:8px; background:#fff; box-shadow:0 1px 5px #10182812; transition:left .16s; }.seg-ink.right { left:50%; }.seg-btn { position:relative; z-index:1; flex:1; min-height:40px; border:0; background:transparent; cursor:pointer; font-size: var(--font-label); font-weight:600; color:#686b70; }.seg-btn.active { color:#6941c6; }
.card-head { margin:32px 0 24px; }.card-title { margin:0; font-size: var(--font-page-title); line-height:40px; font-weight:700; }.card-sub { margin:8px 0 0; font-size: var(--font-body); line-height: var(--line-body); color:#686b70;  font-weight: 400;}
.form :deep(.el-form-item) { margin-bottom:20px; }.form :deep(.el-form-item__label) { font-size: var(--font-label); padding-bottom:8px; }.form :deep(.el-input__wrapper) { min-height:44px; border-radius:10px; padding:3px 12px; }.fi { color:#686b70; }.submit { width:100%; min-height:44px; margin-top:4px; font-size: var(--font-label); }
.adv { margin-top:24px; border-top:1px solid #e4e7ec; }.adv-title { display:inline-flex; align-items:center; gap:8px; font-size:var(--font-label); font-weight:600; color:#4b4d52; }.adv-body { padding-top:8px; }.adv-hint { font-size: var(--font-meta); line-height: var(--line-meta); color:#686b70; margin-top:12px; }.card-foot { margin-top:24px; text-align:center; font-size: var(--font-meta); line-height: var(--line-meta); color:#686b70; }
.env-picker { display:flex; gap:8px; margin-bottom:8px; }.env-btn { flex:1; min-width:0; display:flex; flex-direction:column; gap:4px; cursor:pointer; padding:10px; border-radius:10px; text-align:left; border:1px solid #e4e7ec; background:#fff; font-size: var(--font-label); font-weight:600; color:#4b4d52; }.env-btn.active { border-color:#b79ee8; color:#6941c6; background:#faf8ff; }.env-url { font-size: var(--font-meta); line-height: var(--line-meta); font-weight:400; color:#686b70; overflow-wrap:anywhere; }
:deep(.el-collapse),:deep(.el-collapse-item__wrap),:deep(.el-collapse-item__header) { border:0; background:transparent; }
@media(max-height:760px) { .intro-inner { padding:32px 40px; }.intro-brand { margin-bottom:24px; }.feats { gap:16px; margin-top:24px; }.intro-tags { margin-top:24px; } }
@media(max-width:960px) { .intro { display:none; }.panel { flex:1; width:auto; background:var(--grad-hero); padding:84px 24px 24px; }.card { width:420px; padding:32px; background:white; border-radius:24px; border:1px solid #e4e7ec; }.card-brand { display:flex; } }
</style>
