<script setup>
import { locale } from '../../i18n/index.js'
import { TITLE_TOPICS_SYSTEM_EN } from '../../aiPromptLocale.mjs'
// 标题选题：输入文案/主题 → 大模型产出一批「吸睛标题 + 选题角度建议」。
// 纯代理模式：复用 /api/proxy/chat + 地基组件（WalletBar / confirmProxyCost / genHistory）。
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from '../../i18n/messages.js'
import { Lightbulb, Sparkles, Copy } from '../../icons/index.js'
import RechargeDialog from '../../components/RechargeDialog.vue'
import WsLayout from '../../components/workspace/WsLayout.vue'
import HowToDemo from '../../components/workspace/HowToDemo.vue'
import { getProxyStatus, getWallet, chat, isInsufficient } from '../../proxyClient'
import { confirmProxyCost } from '../../proxyCost'
import { createGenHistory, updateGenHistory } from '../../genHistory'

const MODELS = [
  { id: 'qwen-turbo', label: 'qwen-turbo（便宜）' },
  { id: 'qwen-plus', label: 'qwen-plus（推荐）' },
  { id: 'qwen-max', label: 'qwen-max（高级）' },
]

const SYSTEM = [
  '你是资深短视频运营与选题策划。根据用户提供的口播文案或主题，产出可直接使用的标题与选题建议。',
  '严格按下面结构输出，用中文，分点清晰，不要任何多余的开场白或解释：',
  '',
  '【吸睛标题】',
  '给出 5-10 个短视频标题，每个单独一行、带序号，控制在 20 字以内，善用钩子、数字、悬念、对比、痛点。',
  '',
  '【选题角度建议】',
  '给出 3-5 个不同的选题切入角度，每个单独一行、带序号，先用一句话点出角度，再简述可以怎么展开。',
].join('\n')

const balance = ref(null)
const rechargeVisible = ref(false)
const status = ref(null)

async function loadBalance() { try { balance.value = Number((await getWallet()).total_balance).toFixed(2) } catch (_) {} }

const text = ref('')
const model = ref('qwen-plus')
const busy = ref(false)
const result = ref('')
const error = ref('')

const available = computed(() => !!(status.value && status.value.enabled && status.value.key_configured))
const canRun = computed(() => available.value && !busy.value && !!text.value.trim())

onMounted(async () => {
  try { status.value = await getProxyStatus() } catch (_) { /* 门禁不可用即禁用 */ }
  loadBalance()
  // 从「视频转文案」一键带入的文案（sessionStorage 中转，用完即清）
  try {
    const seed = sessionStorage.getItem('tk_tt_seed')
    if (seed) {
      text.value = seed
      sessionStorage.removeItem('tk_tt_seed')
      ElMessage.success('已带入提取的文案，点「生成标题选题」即可')
    }
  } catch (_) { /* ignore */ }
})

async function run() {
  if (busy.value) return
  const content = text.value.trim()
  if (!content) { ElMessage.warning('请先粘贴文案或主题'); return }

  // 扣费前报价确认（余额不足抛 'recharge'，取消抛 'cancel'，不可用抛 Error）
  try {
    await confirmProxyCost({ kind: 'chat', model: model.value },
      { onRecharge: () => { rechargeVisible.value = true } })
  } catch (e) {
    if (e === 'cancel' || e === 'recharge') return
    ElMessage.error((e && e.message) || 'AI 能力暂不可用')
    return
  }

  busy.value = true
  error.value = ''
  result.value = ''
  const hid = await createGenHistory({
    kind: 'title-topics', title: content.slice(0, 30), status: 'running',
    inputs: { model: model.value, text: content },
  }).catch(() => null)

  try {
    const r = await chat({ model: model.value, system: locale.value === 'en' ? TITLE_TOPICS_SYSTEM_EN : SYSTEM, user: content, note: '标题选题' })
    result.value = (r && r.content) || ''
    if (!result.value) throw new Error('模型未返回内容，请重试')
    await updateGenHistory(hid, {
      status: 'success', outputs: { content: result.value }, cost: r.cost,
    }).catch(() => {})
    loadBalance()
    ElMessage.success('生成完成')
  } catch (e) {
    error.value = (e && e.message) || '生成失败'
    await updateGenHistory(hid, { status: 'failed', error: error.value }).catch(() => {})
    if (isInsufficient(e)) rechargeVisible.value = true
  } finally {
    busy.value = false
  }
}

async function copyAll() {
  try { await navigator.clipboard.writeText(result.value); ElMessage.success('已复制') }
  catch (_) { ElMessage.warning('复制失败，请手动选择文本') }
}
</script>

<template>
  <div class="tt" style="height:100%">
  <WsLayout canvas-label="生成结果">
    <el-alert v-if="status && !available" type="warning" :closable="false" show-icon
      :title="$t(&quot;AI 能力暂不可用&quot;)" :description="$t(&quot;平台代理服务未开启，请稍后再试或联系客服。&quot;)" />

    <!-- 主卡片：模式说明 + 文案输入 -->
    <div class="ws-card">
      <div class="ws-mode">
        <span class="vtile vt-blue ws-mode-ic"><Lightbulb :size="26" weight="fill" /></span>
        <div><h2>{{ $t("标题选题") }}</h2><p>{{ $t("粘贴口播文案或主题，AI 一键产出吸睛标题 + 选题角度建议。") }}</p></div>
      </div>

      <div class="ws-prompt">
        <el-input v-model="text" type="textarea" :rows="8" resize="none" :disabled="!available"
          :aria-label="$t(&quot;文案或主题&quot;)"
          :placeholder="$t(&quot;把口播文案或视频主题粘贴到这里，例：教你 3 招在家做出餐厅级别的煎牛排…&quot;)"
          maxlength="2000" show-word-limit />
      </div>
    </div>

    <!-- 参数卡：一行一项 -->
    <div class="ws-card ws-rows">
      <div class="ws-row">
        <label for="tt-model">{{ $t("文本模型") }}</label>
        <div class="ws-ctl">
          <el-select id="tt-model" v-model="model" :disabled="!available">
            <el-option v-for="m in MODELS" :key="m.id" :label="$t(m.label)" :value="m.id" />
          </el-select>
        </div>
      </div>
    </div>

    <template #action>
      <el-button type="primary" class="ws-run" :loading="busy" :disabled="!canRun" @click="run">
        <Sparkles :size="18" style="margin-right:6px" />{{ $t(busy ? '生成中…' : '生成标题选题') }}
      </el-button>
      <div class="ws-run-meta">
        <span>{{ $t("余额 ") }}<b>{{ $t(balance == null ? '—' : '¥' + balance) }}</b>{{ $t(" · 生成前确认费用，按 token 计费多退少补") }}</span>
        <a @click="rechargeVisible = true">{{ $t("充值") }}</a>
      </div>
      <p v-if="error" class="ws-err">{{ $t(error) }}</p>
    </template>

    <template #canvas>
      <div class="ws-canvas-in">
        <div class="ws-stage">
          <div v-if="busy" class="ws-working" role="status">
            <div class="ws-breath" aria-hidden="true" />
            <b>{{ $t("AI 生成中…") }}</b>
            <span>{{ $t("通常十几秒出结果，生成前已确认费用") }}</span>
          </div>
          <div v-else-if="result" class="ws-result tt-result">
            <div class="ws-result-actions">
              <el-button type="primary" plain size="small" @click="copyAll">
                <Copy :size="14" style="margin-right:5px" />{{ $t("复制全部 ") }}</el-button>
            </div>
            <div class="tt-body selectable">{{ result }}</div>
          </div>
          <HowToDemo v-else :title="$t(&quot;如何使用标题选题&quot;)" input="prompt" output="text"
            action-label="生成标题选题" progress-label="生成中" result-label="标题选题显示在这里"
            example="教你 3 招在家做出餐厅级别的煎牛排，外焦里嫩的关键是…"
            :steps="[
              { title: '粘贴文案或主题', desc: '口播稿、视频主题都可以' },
              { title: '选择文本模型', desc: 'qwen-plus 性价比最稳' },
              { title: '生成标题选题', desc: '确认费用后提交，结果显示在右侧' }]" />
        </div>
      </div>
    </template>
  </WsLayout>

  <RechargeDialog v-model="rechargeVisible" @paid="loadBalance" />
  </div>
</template>


<style scoped>
.tt { height: 100%; }
.tt .tt-result { max-width: 760px; }
.tt .tt-body { white-space: pre-wrap; line-height: 1.8; font-size: var(--font-size-body); color: var(--color-text-primary);
  background: rgba(255, 255, 255, .04); border: 1px solid var(--dark-border); border-radius: var(--radius-m); padding: 18px 20px; }
.tt .selectable { user-select: text; }
</style>

