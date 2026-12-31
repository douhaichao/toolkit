<template>
  <!-- 模型 Key 配置面板（内嵌在「设置 · 模型设置」里）：Key 模式选择 + 各功能页自带 Key 配置。 -->
  <div class="mk">
    <!-- Key 模式：官方Key（代理模式，实时扣余额） vs 自己的Key（CYOK，直连自付） -->
    <div class="mode-box">
      <div class="mode-title">{{ $t("AI 生成走哪条链路（数字人 Wan 3.0 / 文生视频 / 图生视频 / AI 图像 / 图片编辑 / 视频延长 / 标题话题）") }}</div>
      <el-radio-group :model-value="mode" class="mode-group" @change="changeMode">
        <el-radio value="cyok" class="mode-item">
          <div class="mode-name"><KeyRound :size="20" /> {{ $t("自己的Key（CYOK模式，默认）") }}</div>
          <div class="mode-hint">{{ $t("在下方填你自己的阿里百炼 Key，本机直连阿里云，费用走你自己的阿里云账户，\r\n            平台不扣模型费用。数字人 Key 与北京业务空间 ID 按当前 Toolkit 账号保存在本次应用会话，重启应用后需重新填写。") }}</div>
        </el-radio>
        <el-radio value="official" class="mode-item" :disabled="!proxyAvailable">
          <div class="mode-name"><ShieldCheck :size="20" /> {{ $t("官方Key（代理模式）") }}
            <el-tag v-if="!proxyAvailable" size="small" type="info" effect="light">{{ $t("暂未开放") }}</el-tag>
          </div>
          <div class="mode-hint">{{ $t("无需自己的阿里云账号。用平台官方 Key 调用，按价目") }}<b>{{ $t("实时从账户余额扣费") }}</b>{{ $t("——\r\n            每次生成前会先弹出费用确认。数字人按上限预扣，成功后按实际用量结算；失败步骤退款，已完成的配音仍计费。余额与逐笔账单见「个人中心 · 余额与账单」，充值在网页端完成。") }}</div>
        </el-radio>
      </el-radio-group>
      <div v-if="mode === 'official'" class="mode-bal">
        <template v-if="proxyBalance !== null">{{ $t("当前余额") }} <b>¥{{ proxyBalance.toFixed(2) }}</b>；</template>
        {{ $t("代理模式对「自定义 model id」不开放（无法报价），仅支持价目表内模型。") }}
      </div>
      <el-alert v-if="mode === 'official' && !proxyAvailable" type="warning" :closable="false" show-icon
        :title="$t(&quot;代理模式暂未开放，已保留你的选择；不会自动改用自费 Key。&quot;)" />
    </div>

    <!-- CYOK 模式：才需要配置自己的各平台 Key -->
    <template v-if="mode === 'cyok'">
      <el-alert v-if="showGuide" type="info" :closable="false" show-icon class="onb"
        :title="$t(&quot;填你有的平台 Key 即可（可多填几个）&quot;)"
        :description="$t(&quot;通用模型 Key 在本机加密存储，不上传平台服务器。数字人 Wan 3.0 与参考配音在下方单独配置当前账号的会话凭据，不会读取旧全局 Key。&quot;)" />

      <div v-for="p in LLM_PROVIDERS" :key="p.id" class="plat-row">
        <div class="plat-head">
          <span class="plat-name">{{ $t(p.label) }}</span>
          <span class="plat-use">{{ $t(USE[p.id]) }}</span>
          <el-tag v-if="keys[p.id]?.configured" size="small" type="success" effect="light">
            {{ $t("已配置") }} {{ keys[p.id].key_mask }}
          </el-tag>
          <a class="plat-guide" @click="openGuide(p.id)">{{ $t("获取教程") }}</a>
        </div>
        <el-input v-model="form[p.id]" type="password" show-password class="selectable"
          :placeholder="keys[p.id]?.configured ? $t(&quot;留空则不修改&quot;) : $t(&quot;填 {p0} 的 API Key&quot;, { p0: p.label })" />
      </div>

      <div class="plat-row">
        <div class="plat-head">
          <label class="plat-name" for="wan3-api-key">{{ $t("数字人 Wan 3.0 专用 Key") }}</label>
          <el-tag v-if="wan3Workspace.configured" size="small" type="success" effect="light">{{ $t("本次会话已配置") }} {{ wan3Workspace.api_key_mask }}</el-tag>
        </div>
        <el-input id="wan3-api-key" v-model="wan3ApiKeyForm" type="password" show-password
          :aria-label="$t(&quot;当前账号的 Wan3 北京百炼 API Key&quot;)" autocomplete="off" class="selectable"
          :disabled="!wan3Identity" :placeholder="wan3Workspace.configured ? $t(&quot;留空则不修改本次会话 Key&quot;) : $t(&quot;填当前账号自己的北京百炼 API Key&quot;)" />
        <p class="plat-hint">{{ $t("仅保存在当前账号与 API 环境的本次应用会话，不写入浏览器存储、不上传平台。重启应用后需重新填写；旧全局凭据归属不明，不会自动导入。") }}</p>
        <p v-if="!wan3Identity" class="plat-hint" role="status">{{ $t("正在确认账号身份，请稍后配置数字人凭据。") }}</p>
      </div>

      <div class="plat-row">
        <div class="plat-head">
          <label class="plat-name" for="wan3-workspace-id">{{ $t("Wan 3.0 业务空间 ID") }}</label>
          <span class="plat-use">{{ $t("固定华北2（北京）· 与上方数字人专用 Key 配套") }}</span>
          <el-tag v-if="wan3Workspace.configured" size="small" type="success" effect="light">
            {{ $t("已配置") }} {{ wan3Workspace.key_mask }}
          </el-tag>
        </div>
        <el-input id="wan3-workspace-id" v-model="wan3WorkspaceForm" type="password" show-password
          class="selectable" :aria-label="$t(&quot;Wan 3.0 北京业务空间 ID&quot;)" autocomplete="off"
          :disabled="!wan3Identity"
          :placeholder="wan3Workspace.configured ? $t(&quot;留空则不修改业务空间 ID&quot;) : $t(&quot;填北京业务空间 ID（不是 API Key 或域名）&quot;)" />
        <div class="plat-hint">{{ $t("仅支持 1–64 位字母、数字、下划线或短横线。请在百炼控制台选择华北2（北京），复制该 Key 所属业务空间 ID；同时确保已授权 Wan 3.0 及所选配音模型。") }}
          <el-button link class="plat-reg" @click="openWorkspaceConsole">{{ $t("打开阿里云控制台") }}</el-button>
          <el-button link class="plat-reg" @click="openWorkspaceGuide">{{ $t("查看图文教程") }}</el-button>
        </div>
      </div>

      <div class="plat-row">
        <div class="plat-head">
          <span class="plat-name">{{ $t("阿里云 AccessKey") }}</span>
          <span class="plat-use">{{ $t("视频超清（720P→1440P 超分）") }}</span>
          <el-tag v-if="aliyun.ak?.configured && aliyun.sk?.configured" size="small" type="success" effect="light">
            {{ $t("已配置") }} {{ aliyun.ak.key_mask }}
          </el-tag>
        </div>
        <el-input v-model="aliyunForm.ak" class="selectable" style="margin-bottom: 6px"
          :placeholder="aliyun.ak?.configured ? $t(&quot;AccessKeyId 留空则不修改&quot;) : $t(&quot;填阿里云 AccessKeyId&quot;)" />
        <el-input v-model="aliyunForm.sk" type="password" show-password class="selectable"
          :placeholder="aliyun.sk?.configured ? $t(&quot;AccessKeySecret 留空则不修改&quot;) : $t(&quot;填阿里云 AccessKeySecret&quot;)" />
        <div class="plat-hint">{{ $t("视频超清的「超分计算」需用你自己的阿里云 AK/SK 签名调用（算力费走你的阿里云账户）；AK/SK 本机加密存储，仅调用时临时发送、服务器不保存。建议用 RAM 子账号并授予 AliyunVIAPIFullAccess 权限。") }}<a class="plat-reg" @click="openRegister">{{ $t("没有阿里云账号？点此注册") }}</a></div>
      </div>

      <div class="mk-foot">
        <el-button type="primary" :loading="saving" @click="saveAll">{{ $t("保存到本地") }}</el-button>
      </div>
    </template>

    <!-- 代理模式：零配置，只交代清楚「钱从哪扣」 -->
    <div v-else class="official-box">
      <div class="ob-row"><CircleCheck :size="20" /> {{ $t("无需配置任何 Key —— AI 生成全部走平台官方 Key，开箱即用") }}</div>
      <div class="ob-row"><CircleCheck :size="20" /> <b>{{ $t("模型费用从你的账户余额扣除") }}</b>{{ $t("；每次生成前确认费用，数字人按上限预扣、实际用量结算") }}</div>
      <div class="ob-row"><CircleCheck :size="20" /> {{ $t("失败步骤退款，已完成的配音仍计费；状态待核实时不会自动重复提交。逐笔明细见「个人中心 · 余额与账单」") }}</div>
      <div class="ob-actions">
        <el-button type="primary" @click="viewBilling">{{ $t("查看余额与账单") }}</el-button>
        <el-button @click="openRechargeWeb">{{ $t("去网页端充值") }}</el-button>
      </div>
    </div>

    <el-dialog v-model="guideVisible" :title="guideTitle" width="760px" top="6vh" append-to-body>
      <p v-if="consoleOpenFailed && guidePlatform === 'wan3-workspace'" class="open-failed" role="alert">{{ $t("系统浏览器未能打开，请复制下方控制台地址到浏览器访问。") }}</p>
      <Wan3WorkspaceGuide v-if="guidePlatform === 'wan3-workspace'" />
      <SynthGuide v-else-if="guidePlatform === 'volcengine'" />
      <KeyGuide v-else :platform="guidePlatform" />
      <template #footer><el-button type="primary" @click="guideVisible = false">{{ $t("我知道了") }}</el-button></template>
    </el-dialog>
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { ShieldCheck, KeyRound, CircleCheck } from '../icons/index.js'
import { LLM_PROVIDERS, ALIYUN_REGISTER_URL } from '../modelCatalog'
import { setSecret, hasSecret, secretMask } from '../localKeys'
import { getKeyMode, setKeyMode } from '../keyMode'
import { proxyStatus } from '../proxyGen'
import { openExternal } from '../api'
import { emitKeysSaved, openBilling } from '../uiBus'
import SynthGuide from './SynthGuide.vue'
import KeyGuide from './KeyGuide.vue'
import Wan3WorkspaceGuide from './Wan3WorkspaceGuide.vue'
import { wan3CredentialSession } from '../digitalHuman/credentials.js'
import { confirmedDigitalHumanIdentity } from '../digitalHuman/identity.js'

const emit = defineEmits(['saved'])

// —— Key 模式（cyok 自己的 Key（默认）/ official 官方代理）：切换立即生效并全局广播 ——
// 运营侧未开放代理时禁用新选择，但保留已选模式，不自动更换费用承担方。
const mode = ref(getKeyMode())
const proxyBalance = ref(null)
const proxyAvailable = ref(false)   // 服务端 proxy_enabled；查询失败按可用处理（真调用时后端还会拦）
async function refreshProxyStatus() {
  try {
    const s = await proxyStatus()
    proxyAvailable.value = s.enabled === true && s.key_configured === true
    proxyBalance.value = Number(s.total_balance || 0)
  } catch (_) { proxyAvailable.value = false; proxyBalance.value = null }
}
function changeMode(v) {
  mode.value = v
  setKeyMode(v)
  void load()
  ElMessage.success(v === 'official'
    ? translate("已切换为「官方Key · 代理模式」：AI 生成将实时从账户余额扣费（每次扣费前会先向你确认金额）")
    : translate("已切换为「自己的Key · CYOK模式」：AI 生成直连你自己的阿里云账户"))
  refreshProxyStatus()
}

function openRegister() { openExternal(ALIYUN_REGISTER_URL).catch(() => window.open(ALIYUN_REGISTER_URL, '_blank')) }
const WORKSPACE_CONSOLE_URL = 'https://bailian.console.aliyun.com/cn-beijing/model/settings/api-key'
async function openWorkspaceConsole() {
  try { await openExternal(WORKSPACE_CONSOLE_URL); consoleOpenFailed.value = false }
  catch (_) { openWorkspaceGuide(); consoleOpenFailed.value = true }
}
function openWorkspaceGuide() { consoleOpenFailed.value = false; guidePlatform.value = 'wan3-workspace'; guideVisible.value = true }

// 代理模式零配置区的两个入口：账单弹窗（AppShell 承接）/ 网页端充值。
const RECHARGE_URL = 'https://site.example.invalid/console'
function viewBilling() { openBilling() }
function openRechargeWeb() { openExternal(RECHARGE_URL).catch(() => window.open(RECHARGE_URL, '_blank')) }

// 每个平台的 Key 用途（共用）：
const USE = computed(() => ({
  deepseek: translate("文案优化"),
  volcengine: translate("文案优化 · 对口型合成"),
  qwen: translate("文案优化 · 其他 AI 短视频与图像生成（数字人请单独配置）"),
}))

const saving = ref(false)
const guideVisible = ref(false)
const consoleOpenFailed = ref(false)
const guidePlatform = ref('')   // 当前打开引导的平台 id
const keys = ref({})   // {platform: {configured, key_mask}}
const form = ref({})   // {platform: 待保存输入}
const wan3Workspace = ref({ configured: false, key_mask: '' })
const wan3WorkspaceForm = ref('')
const wan3ApiKeyForm = ref('')
const wan3Identity = computed(() => confirmedDigitalHumanIdentity())
let loadSequence = 0
const aliyun = ref({})                       // {ak?:{configured,key_mask}, sk?:{configured,key_mask}}
const aliyunForm = ref({ ak: '', sk: '' })   // 阿里云 AK/SK 待保存输入（视频超清 BYOK）

const showGuide = computed(() => !Object.values(keys.value).some((v) => v && v.configured))

const GUIDE_TITLE = computed(() => ({
  deepseek: translate("如何获取 DeepSeek API Key"),
  volcengine: translate("如何获取火山方舟配置"),
  qwen: translate("如何获取阿里百炼 API Key"),
  'wan3-workspace': translate("如何获取 Wan 3.0 北京业务空间 ID"),
}))
const guideTitle = computed(() => GUIDE_TITLE.value[guidePlatform.value] || translate("如何获取 API Key"))
function openGuide(id) { guidePlatform.value = id; guideVisible.value = true }

// LLM 平台（文案优化）统一读写本地加密 Key。
const ALL_KEY_PROVIDERS = [...LLM_PROVIDERS]

async function load() {
  const sequence = ++loadSequence
  if (mode.value !== 'cyok') {
    keys.value = {}; form.value = {}; aliyun.value = {}; aliyunForm.value = { ak: '', sk: '' }
    wan3Workspace.value = { configured: false, key_mask: '', api_key_mask: '' }
    wan3ApiKeyForm.value = ''; wan3WorkspaceForm.value = ''
    return
  }
  const out = {}
  for (const p of ALL_KEY_PROVIDERS) {
    if (hasSecret('key_' + p.id)) out[p.id] = { configured: true, key_mask: await secretMask('key_' + p.id) }
  }
  if (sequence !== loadSequence) return
  keys.value = out
  form.value = {}
  const status = wan3CredentialSession.status()
  wan3Workspace.value = { configured: status.configured, key_mask: status.workspace_mask, api_key_mask: status.key_mask }
  wan3ApiKeyForm.value = ''
  wan3WorkspaceForm.value = ''
  const al = {}
  if (hasSecret('aliyun_ak')) al.ak = { configured: true, key_mask: await secretMask('aliyun_ak') }
  if (hasSecret('aliyun_sk')) al.sk = { configured: true, key_mask: await secretMask('aliyun_sk') }
  if (sequence !== loadSequence) return
  aliyun.value = al
  aliyunForm.value = { ak: '', sk: '' }
}
async function saveAll() {
  saving.value = true
  try {
    const workspace = wan3WorkspaceForm.value.trim()
    const wan3Key = wan3ApiKeyForm.value.trim()
    if (workspace && !/^[A-Za-z0-9_-]{1,64}$/.test(workspace)) {
      throw new Error(translate("北京业务空间 ID 仅支持 1–64 位字母、数字、下划线或短横线，请勿填写 API Key 或域名"))
    }
    let saved = 0
    if (workspace || wan3Key) {
      const expected = confirmedDigitalHumanIdentity()
      if (!expected) throw Error(translate("正在确认账号身份，请稍后配置数字人凭据"))
      wan3CredentialSession.configure({ apiKey: wan3Key, workspaceId: workspace }, expected)
      saved++
    }
    for (const p of ALL_KEY_PROVIDERS) {
      const k = (form.value[p.id] || '').trim()
      if (!k) continue
      await setSecret('key_' + p.id, k)   // 本地 AES-GCM 加密存储，各功能共用
      saved++
    }
    const ak = (aliyunForm.value.ak || '').trim()
    const sk = (aliyunForm.value.sk || '').trim()
    if (ak) { await setSecret('aliyun_ak', ak); saved++ }
    if (sk) { await setSecret('aliyun_sk', sk); saved++ }
    if (saved === 0) { ElMessage.warning(translate("没有要保存的配置（已配置的留空即不改）")); return }
    ElMessage.success(workspace || wan3Key ? translate("数字人凭据已保存在当前账号的本次会话；重启应用后需重新填写") : translate("已本地加密保存（不上传平台服务器）"))
    await load()
    emit('saved')
    emitKeysSaved()   // 广播给当前挂载的功能页刷新「已配置」状态
  } catch (e) { ElMessage.error(e.message || translate("保存失败")) }
  finally { saving.value = false }
}

onMounted(() => { load(); refreshProxyStatus() })
watch(() => [wan3Identity.value?.owner, wan3Identity.value?.token], () => {
  loadSequence++
  wan3ApiKeyForm.value = ''; wan3WorkspaceForm.value = ''; form.value = {}; aliyunForm.value = { ak: '', sk: '' }
  wan3Workspace.value = { configured: false, key_mask: '', api_key_mask: '' }
  void load()
}, { flush: 'sync' })
onBeforeUnmount(() => { loadSequence++; wan3ApiKeyForm.value = ''; wan3WorkspaceForm.value = '' })
</script>

<style scoped>
.mk { font-size: var(--font-meta); }
.mode-box {
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-m);
  padding: var(--space-md); margin-bottom: var(--space-md);
  background: linear-gradient(135deg, #eff4ff 0%, #f5f0ff 100%);
}
.mode-title { font-size:var(--font-card-title); font-weight: 600; color: var(--color-text-primary); margin-bottom: 8px; }
.mode-group { display: flex; flex-direction: column; gap: 6px; }
.mode-item { align-items: flex-start; height: auto; padding: 6px 0; margin-right: 0; white-space: normal; }
.mode-item :deep(.el-radio__label) { display: block; }
.mode-name { display: flex; align-items: center; gap: 6px; font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); }
.mode-name :deep(svg) { color: #5645a1; }
.mode-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); line-height: 1.6; margin-top: 2px; }
.mode-hint b { color: var(--color-text-secondary); }
.mode-bal { font-size: var(--font-meta); color: var(--color-text-secondary); margin-top: 6px; font-variant-numeric: tabular-nums; }
.mode-bal b { font-weight: 600; }

/* 代理模式零配置说明区 */
.official-box {
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-m);
  padding: var(--space-lg); background: var(--color-fill-white, #fff);
}
.ob-row { display: flex; align-items: flex-start; gap: 8px; font-size: var(--font-meta); line-height: 1.7;
  color: var(--color-text-secondary); margin-bottom: 8px; }
.ob-row :deep(svg) { color: var(--color-success-normal, #2f7613); flex-shrink: 0; margin-top: 3px; }
.ob-row b { color: var(--color-text-primary); }
.ob-actions { display: flex; gap: var(--space-sm); margin-top: var(--space-md); }
.onb { margin-bottom: var(--space-md); }
.onb :deep(.el-alert__description) { line-height: 1.5; }
.plat-row { margin-bottom: var(--space-md); }
.plat-head { display: flex; align-items: center; gap: var(--space-sm); margin-bottom: 6px; }
.plat-name { font-size: var(--font-menu); font-weight: 500; color: var(--color-text-primary); }
.plat-use { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.plat-guide { font-size: var(--font-meta); color: var(--color-text-brand); cursor: pointer; font-weight: 600; margin-left: auto; }
.plat-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 6px; word-break: break-all; }
.plat-reg { color: var(--color-text-brand); cursor: pointer; font-weight: 600; margin-left: 4px; white-space: nowrap; }
.mk-foot { display: flex; justify-content: flex-end; margin-top: var(--space-lg); }
.open-failed { color: var(--color-text-primary); background: #f0ebff; border-radius: var(--radius-m); padding: var(--space-sm); }
</style>
