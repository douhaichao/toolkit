<script setup>
// 音色库（纯代理）：上传音色样本（永久 OSS）→ 试听 → 复刻（代理按次扣费）→ 供数字人合成复用。
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from '../../i18n/messages.js'
import { Mic, Upload, Trash2, BadgeCheck, Loader, ArrowRight } from '../../icons/index.js'
import WalletBar from '../../components/WalletBar.vue'
import RechargeDialog from '../../components/RechargeDialog.vue'
import { getProxyStatus, isInsufficient } from '../../proxyClient'
import { confirmProxyCost } from '../../proxyCost'
import { pickFile } from '../../mediaIo'
import { listVoices, uploadSample, enrollVoice, deleteVoice } from '../../voiceLibrary'

const walletBar = ref(null)
const rechargeVisible = ref(false)
const status = ref(null)
const rows = ref([])
const name = ref('')
const uploading = ref(false)
const upPct = ref(0)
const enrollingId = ref(0)

const available = () => !!(status.value && status.value.enabled && status.value.key_configured)

async function load() { try { rows.value = (await listVoices()).rows || [] } catch (_) {} }
onMounted(async () => {
  try { status.value = await getProxyStatus() } catch (_) {}
  load()
})

async function onUpload() {
  const file = await pickFile('audio/*')
  if (!file) return
  uploading.value = true; upPct.value = 0
  try {
    await uploadSample(file, name.value, (p) => { upPct.value = p })
    ElMessage.success('样本已上传')
    name.value = ''
    load()
  } catch (e) {
    ElMessage.error((e && e.response && e.response.data && e.response.data.detail) || '上传失败')
  } finally { uploading.value = false; upPct.value = 0 }
}

async function onEnroll(row) {
  try {
    await confirmProxyCost({ kind: 'voice_enroll' }, { onRecharge: () => { rechargeVisible.value = true } })
  } catch (e) {
    if (e === 'cancel' || e === 'recharge') return
    ElMessage.error((e && e.message) || '暂时无法复刻'); return
  }
  enrollingId.value = row.id
  try {
    const r = await enrollVoice(row.id)
    ElMessage.success(r.cached ? '该音色已复刻' : '复刻成功')
    if (walletBar.value) walletBar.value.refresh()
    load()
  } catch (e) {
    if (isInsufficient(e)) { rechargeVisible.value = true }
    else ElMessage.error((e && e.response && e.response.data && e.response.data.detail) || '复刻失败')
    load()
  } finally { enrollingId.value = 0 }
}

async function onDelete(row) {
  try {
    await ElMessageBox.confirm(`确定删除音色「${row.name}」？`, '删除音色',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' })
  } catch (_) { return }
  try { await deleteVoice(row.id); ElMessage.success('已删除'); load() }
  catch (e) { ElMessage.error('删除失败') }
}

const stTag = (r) => (r.enrolled ? 'success' : (r.status === 'failed' ? 'danger' : 'info'))
const stLabel = (r) => (r.enrolled ? '已复刻' : (r.status === 'failed' ? '复刻失败' : '未复刻'))
</script>

<template>
  <div class="voice-lib">
    <div class="head">
      <div class="h-icon"><Mic :size="32" weight="fill" /></div>
      <div>
        <h2 class="h-title">{{ $t("音色库") }}</h2>
        <p class="h-sub">{{ $t("上传一段清晰人声样本 → 复刻成专属音色，供数字人合成配音复用") }}</p>
      </div>
    </div>

    <section class="card voice-guide" aria-labelledby="voice-guide-title">
      <h3 id="voice-guide-title">{{ $t("如何使用音色库") }}</h3>
      <ol>
        <li><b>{{ $t("上传人声样本") }}</b><span>{{ $t("建议 10 秒以上清晰单人声，尽量没有音乐与环境噪音。") }}</span></li>
        <li><b>{{ $t("试听并检查") }}</b><span>{{ $t("在下方播放上传的原始样本，确认声音清楚、内容完整。") }}</span></li>
        <li><b>{{ $t("确认费用并复刻") }}</b><span>{{ $t("点击样本旁的「复刻」，核对费用后提交，等待「已复刻」状态。") }}</span></li>
        <li><b>{{ $t("用于数字人口播") }}</b><span>{{ $t("前往数字人页面，选择已复刻的音色，为口播文案配音。") }}</span></li>
      </ol>
      <router-link class="voice-guide-link" to="/console/ai/digital-human">{{ $t("前往数字人口播合成 ") }}<ArrowRight :size="16" /></router-link>
    </section>

    <WalletBar ref="walletBar" />

    <el-alert v-if="status && !available()" type="warning" :closable="false" show-icon
      :title="$t(&quot;声音复刻暂不可用&quot;)" :description="$t(&quot;平台代理服务未开启，样本仍可上传/试听，复刻请稍后再试。&quot;)" style="margin-bottom:16px" />

    <!-- 上传 -->
    <div class="card up-card">
      <el-input v-model="name" :aria-label="$t(&quot;音色名称&quot;)" :placeholder="$t(&quot;音色名称（可留空，默认用文件名）&quot;)" maxlength="40" style="max-width:280px" />
      <el-button :loading="uploading" @click="onUpload">
        <Upload :size="15" style="margin-right:6px" />{{ $t(uploading ? '上传中 ' + upPct + '%' : '上传音色样本') }}
      </el-button>
      <span class="up-tip">{{ $t("支持 mp3/wav/m4a 等，≤30MB；建议 10 秒以上清晰单人声") }}</span>
    </div>

    <!-- 列表 -->
    <div class="card list-card">
      <div class="card-title">{{ $t("我的音色（") }}{{ $t(rows.length) }}）</div>
      <div v-if="!rows.length" class="empty">{{ $t("还没有音色，先上传一个样本吧") }}</div>
      <div v-for="r in rows" :key="r.id" class="voice-row">
        <div class="v-main">
          <div class="v-name">{{ r.name }}
            <el-tag size="small" :type="stTag(r)" effect="light">
              <BadgeCheck v-if="r.enrolled" :size="12" style="vertical-align:-2px;margin-right:2px" />{{ $t(stLabel(r)) }}
            </el-tag>
          </div>
          <audio v-if="r.sample_url" :src="r.sample_url" :aria-label="$t(`试听音色：${r.name}`)" controls class="v-audio" />
        </div>
        <div class="v-actions">
          <el-button v-if="!r.enrolled" type="primary" size="small"
            :loading="enrollingId === r.id" :disabled="!available()" @click="onEnroll(r)">{{ $t(" 复刻 ") }}</el-button>
          <el-button size="small" text :aria-label="$t(`删除音色：${r.name}`)" @click="onDelete(r)"><Trash2 :size="15" /></el-button>
        </div>
      </div>
    </div>

    <RechargeDialog v-model="rechargeVisible" @paid="walletBar && walletBar.refresh()" />
  </div>
</template>

<style scoped>
.head { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center;
  justify-content: center; color: #fff; background: var(--color-category-human);  }
.h-title { font-size: var(--font-size-page-title); font-weight: 700; margin: 0; }
.h-sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin: 2px 0 0; }
.card { border: 1px solid var(--color-border, #E5E7EB); border-radius: 12px; padding: 20px;
  background: var(--color-fill-white, #fff); margin-bottom: 16px; }
.voice-guide h3 { margin: 0 0 16px; font-size: var(--font-size-card-title); color: var(--color-text-primary); }
.voice-guide ol { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 24px; margin: 0; padding-left: 22px; }
.voice-guide li { padding-left: 2px; color: var(--color-text-brand); }
.voice-guide li b, .voice-guide li span { display: block; }
.voice-guide li b { margin-bottom: 6px; color: var(--color-text-primary); font-size: var(--font-size-label); }
.voice-guide li span { color: var(--color-text-secondary); font-size: var(--font-size-meta); line-height: 1.6; }
.voice-guide-link { display: inline-flex; align-items: center; gap: 6px; min-height: 44px; margin-top: 12px; color: var(--color-text-brand); font-size: var(--font-size-label); text-decoration: none; }
.voice-guide-link:focus-visible { outline: 2px solid var(--color-focus-ring); outline-offset: 3px; border-radius: 4px; }
.up-card { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.up-tip { color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.card-title { font-size: var(--font-size-card-title); font-weight: 600; margin-bottom: 14px; }
.empty { color: var(--color-text-tertiary); font-size: var(--font-size-meta); padding: 16px 0; text-align: center; }
.voice-row { display: flex; align-items: center; gap: 16px; padding: 12px 0;
  border-top: 1px solid var(--color-border-secondary, #f0f0f0); }
.voice-row:first-of-type { border-top: none; }
.v-main { flex: 1; min-width: 0; }
.v-name { font-weight: 600; font-size: var(--font-size-body); display: flex; align-items: center; flex-wrap: wrap; overflow-wrap: anywhere; gap: 8px; margin-bottom: 8px; }
.v-audio { height: 44px; width: 100%; max-width: 320px; }
.v-actions { display: flex; align-items: center; gap: 6px; }
@media (max-width: 768px) {
  .voice-guide ol { grid-template-columns: 1fr; gap: 14px; }
  .h-icon { flex: none; }
  .voice-row { flex-direction: column; align-items: stretch; }
  .v-actions { justify-content: flex-end; }
}
</style>
