<template>
  <div class="page">
    <div class="head">
      <div>
        <h2 class="title"> {{ $t('SK 消耗 · 风控') }} </h2>
        <p class="sub"> {{ $t('所有动用「平台内置 Key」的调用记录（在线语音识别 / TTS 配音 / 声音复刻 / 对口型合成 / 视频转文本）。 成本为估算值（供排序参考）。发现异常用户可一键「限制」——限制后不再下发内置 Key、所有 SK 类调用即时拒绝。') }} </p>
      </div>
      <div class="head-ops">
        <el-radio-group v-model="days" size="small" @change="loadSummary">
          <el-radio-button :value="7"> {{ $t('近 7 天') }} </el-radio-button>
          <el-radio-button :value="30"> {{ $t('近 30 天') }} </el-radio-button>
        </el-radio-group>
        <el-tag v-if="dailyLimit > 0" size="small" effect="light" type="info"> {{ $t('每日上限') }} {{ dailyLimit }} {{ $t('次/人') }} </el-tag>
        <el-tag v-else size="small" effect="light" type="warning"> {{ $t('未设每日上限（系统设置 → AI 能力）') }} </el-tag>
      </div>
    </div>

    <!-- 按用户汇总（估算成本降序 = 风险优先） -->
    <el-table :data="rows" v-loading="loading" size="default" class="tbl" :empty-text="$t('该时段没有 SK 消耗记录')">
      <el-table-column :label="$t('用户')" min-width="140">
        <template #default="{ row }">
          <span class="uname">{{ row.username || ('#' + row.user_id) }}</span>
          <el-tag v-if="row.banned" size="small" type="danger" effect="light" class="ml6"> {{ $t('已限制') }} </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t('调用次数')" width="100" align="right">
        <template #default="{ row }"><span class="num">{{ row.count }}</span></template>
      </el-table-column>
      <el-table-column :label="$t('被拒次数')" width="100" align="right">
        <template #default="{ row }">
          <span class="num" :class="{ warn: row.denied > 0 }">{{ row.denied }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="$t('估算成本(元)')" width="120" align="right">
        <template #default="{ row }">
          <span class="num" :class="{ hot: row.est_cost >= 10 }">{{ row.est_cost.toFixed(2) }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="$t('功能分布')" min-width="240">
        <template #default="{ row }">
          <el-tag v-for="(n, f) in row.features" :key="f" size="small" effect="plain" class="mr6">
            {{ featureLabel(f) }} ×{{ n }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t('最近调用')" width="160">
        <template #default="{ row }"><span class="time">{{ fmt(row.last_at) }}</span></template>
      </el-table-column>
      <el-table-column :label="$t('操作')" width="170" fixed="right">
        <template #default="{ row }">
          <el-button size="small" text type="primary" @click="openDetail(row)"> {{ $t('明细') }} </el-button>
          <el-button v-if="!row.banned" size="small" text type="danger" @click="ban(row)"> {{ $t('限制') }} </el-button>
          <el-button v-else size="small" text @click="unban(row)"> {{ $t('解除限制') }} </el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 单用户明细抽屉 -->
    <el-drawer v-model="detailOpen" :title="$t('消耗明细 · {p0}', { p0: detailUser?.username || '' })" size="640px">
      <el-table :data="detail" v-loading="detailLoading" size="small" :empty-text="$t('暂无记录')">
        <el-table-column :label="$t('时间')" width="150">
          <template #default="{ row }"><span class="time">{{ fmt(row.created_at) }}</span></template>
        </el-table-column>
        <el-table-column :label="$t('功能')" width="120">
          <template #default="{ row }">{{ featureLabel(row.feature) }}</template>
        </el-table-column>
        <el-table-column prop="model" :label="$t('模型')" width="150" show-overflow-tooltip />
        <el-table-column :label="$t('用量')" width="90" align="right">
          <template #default="{ row }">
            <span class="num">{{ row.units }}</span><span class="unit">{{ unitLabel(row.unit_type) }}</span>
          </template>
        </el-table-column>
        <el-table-column :label="$t('估算(元)')" width="86" align="right">
          <template #default="{ row }"><span class="num">{{ (row.est_cost || 0).toFixed(3) }}</span></template>
        </el-table-column>
        <el-table-column :label="$t('状态')" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'denied' ? 'danger' : 'success'" effect="light">
              {{ row.status === 'denied' ? $t('已拒绝') : $t('已使用') }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="note" :label="$t('备注')" min-width="140" show-overflow-tooltip />
      </el-table>
      <div class="drawer-pager" v-if="detailTotal > detailPageSize">
        <el-pagination layout="prev, pager, next" background small
          :total="detailTotal" :page-size="detailPageSize" :current-page="detailPage" @current-change="loadDetail" />
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { t, locale } from '../i18n/index.js'

// 运营后台「SK 消耗 · 风控」：按用户聚合平台 SK 用量（估算成本降序），支持看明细与一键限制。
import { ref, onMounted, onUnmounted, watch } from 'vue'
import { createLocaleRequestGuard } from '../i18n/metadata-request.mjs'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { apiErr } from '../api'

const days = ref(7)
const rows = ref([])
const loading = ref(false)
const features = ref({})
const dailyLimit = ref(0)
const summaryMetadata = createLocaleRequestGuard(() => locale.value)
onUnmounted(() => summaryMetadata.dispose())

const detailOpen = ref(false)
const detailUser = ref(null)
const detail = ref([])
const detailLoading = ref(false)
const detailTotal = ref(0)
const detailPage = ref(1)
const detailPageSize = 20

function featureLabel(f) { return t(features.value[f] || f) }
function unitLabel(u) { return { seconds: t(" 秒"), chars: t(" 字"), times: t(" 次") }[u] || '' }
function fmt(s) { return (s || '').replace('T', ' ').slice(0, 16) }

async function loadSummary() {
  const request = summaryMetadata.begin()
  loading.value = true
  try {
    const d = (await api.get('/api/admin/sk-usage/summary', { params: { days: days.value } })).data
    if (!request.isCurrent()) return
    rows.value = d.rows || []
    features.value = d.features || {}
    dailyLimit.value = d.daily_limit || 0
  } catch (e) { if (request.isCurrent()) ElMessage.error(apiErr(e)) }
  finally { if (request.isCurrent()) loading.value = false }
}

async function openDetail(row) {
  detailUser.value = row
  detailOpen.value = true
  detailPage.value = 1
  await loadDetail(1)
}
async function loadDetail(p = detailPage.value) {
  detailLoading.value = true
  detailPage.value = p
  try {
    const d = (await api.get('/api/admin/sk-usage', {
      params: { user_id: detailUser.value.user_id, limit: detailPageSize, offset: (p - 1) * detailPageSize },
    })).data
    detail.value = d.rows || []
    detailTotal.value = d.total || 0
  } catch (e) { ElMessage.error(apiErr(e)) }
  finally { detailLoading.value = false }
}

async function ban(row) {
  let reason = ''
  try {
    const r = await ElMessageBox.prompt(
      t("限制「{p0}」使用平台内置 AI 能力？限制后不再下发内置 Key，语音识别 / 配音 / 复刻 / 对口型 / 视频转文本即时不可用。", { p0: row.username }),
      t("限制使用"), { confirmButtonText: t("限制"), cancelButtonText: t("取消"), inputPlaceholder: t("限制原因（选填）"), type: 'warning' })
    reason = (r && r.value) || ''
  } catch (_) { return }
  try {
    await api.post('/api/admin/sk-ban', { user_id: row.user_id, banned: true, reason })
    ElMessage.success(t("已限制"))
    await loadSummary()
  } catch (e) { ElMessage.error(apiErr(e)) }
}

async function unban(row) {
  try {
    await api.post('/api/admin/sk-ban', { user_id: row.user_id, banned: false })
    ElMessage.success(t("已解除限制"))
    await loadSummary()
  } catch (e) { ElMessage.error(apiErr(e)) }
}

onMounted(loadSummary)
watch(locale, loadSummary)
</script>

<style scoped>
.page { padding: 24px; }
.head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 16px; flex-wrap: wrap; }
.title { margin: 0 0 4px; font-size: var(--font-size-card-title); color: var(--color-text-primary, #0e1318); }
.sub { margin: 0; font-size: var(--font-size-body); line-height: 1.7; color: var(--color-text-tertiary, #686b70); max-width: 720px; }
.head-ops { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.tbl { width: 100%; }
.uname { font-weight: 600; color: var(--color-text-primary, #0e1318); }
.num { font-variant-numeric: tabular-nums; }
.num.warn { color: #af7b0b; font-weight: 600; }
.num.hot { color: #b53333; font-weight: 600; }
.unit { font-size: var(--font-size-meta); color: var(--color-text-tertiary, #99a1af); }
.time { font-variant-numeric: tabular-nums; color: var(--color-text-secondary, #4b4d52); font-size: var(--font-size-meta); }
.ml6 { margin-left: 6px; }
.mr6 { margin-right: 6px; margin-bottom: 4px; }
.drawer-pager { display: flex; justify-content: center; margin-top: 14px; }

/* 移动端：.page 的 24px 内距叠在 AdminLayout .work.mobile 的 16px 上是双重内距，
   可用宽度只剩 295px；同时 .head-ops 带 flex-shrink:0，一组筛选控件放不下也不肯收缩，
   把 .head 顶出 58px。改成整行铺开、允许收缩。 */
@media (max-width: 768px) {
  .page { padding: 0; }
  .head-ops { flex-shrink: 1; flex-wrap: wrap; width: 100%; }
  .head-ops > * { flex: 1 1 auto; min-width: 0; }
  .title { font-size: var(--font-size-card-title); }
}
</style>
