<script setup>
import { t as uiText } from '../../i18n/index.js'

import { computed, onBeforeUnmount, onMounted, reactive } from 'vue'
import { CircleAlert, ExternalLink, PauseCircle, PlayCircle, RotateCcw, ShieldAlert, XCircle } from '../../icons/index.js'

import { PLATFORM_LABELS } from '../stores/accounts.js'
import { CONTROL_EVENT_LABELS } from '../stores/audit.js'
import {
  ACTION_LABELS,
  BATCH_STATUS_LABELS,
  TASK_STATUS_LABELS,
  TASK_STATUS_TONE,
} from '../stores/interaction.js'
import { useTasksStore } from '../stores/tasks.js'
import { useRouter } from 'vue-router'
import { stageExistingEngagementContext } from '../context.js'
import { creationEnabled } from '../../../../toolkit-web/web/src/creation/features.mjs'

const store = useTasksStore()
const router=useRouter()
function openContext(context){stageExistingEngagementContext(context.contextId);router.push('/engagement/interaction')}
function openProject(context){if(creationEnabled&&context.projectId)router.push(`/projects/${context.projectId}`)}
const feedback = reactive({ text: '', tone: 'info' })
const openingTargets = reactive(new Set())

let timer = null

function say(text, tone = 'info') {
  feedback.text = text
  feedback.tone = tone
}

function platformLabel(platform) {
  return uiText(PLATFORM_LABELS[platform] ?? platform)
}

/** 时间戳按 UTC 存，界面按本机时区显示到分钟。 */
function formatTimestamp(value) {
  if (!value) return '—'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  const pad = (part) => String(part).padStart(2, '0')
  return (
    `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}` +
    ` ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
  )
}

/** 暂停不是批次状态，而是「已确认但停在这里」，所以要单独说清楚。 */
function batchStateLabel(batch) {
  if (batch.paused) return uiText("已暂停")
  return BATCH_STATUS_LABELS[batch.status] ?? batch.status
}

function batchStateTone(batch) {
  if (batch.paused) return 'warning'
  if (batch.status === 'running') return 'primary'
  if (batch.status === 'cancelled') return 'info'
  if(batch.status==='completed')return (batch.counts?.unknown || batch.counts?.failed) ? 'warning' : 'info'
  return 'info'
}

function progressText(batch) {
  const done =
    batch.counts.succeeded +
    batch.counts.failed +
    batch.counts.skipped +
    batch.counts.cancelled +
    batch.counts.unknown
  return `${done} / ${batch.totalOperations}`
}

const canPause = (batch) =>
  !batch.paused && ['confirmed', 'running'].includes(batch.status)
const canResume = (batch) => batch.paused
const canCancel = (batch) =>
  !['completed', 'cancelled'].includes(batch.status) && batch.counts.queued > 0

const needsAttention = computed(() => store.takeovers.length > 0)

async function act(work, successText) {
  const result = await work()
  if (result === null) {
    say(store.error ?? uiText("操作失败"), 'error')
    return null
  }
  say(successText, 'success')
  return result
}

const pause = (batch) => act(() => store.pause(batch.batchId), uiText("已暂停，正在执行的账号会先跑完当前一次操作"))
const resume = (batch) => act(() => store.resume(batch.batchId), uiText("已恢复执行"))
const cancel = (batch) => act(() => store.cancel(batch.batchId), uiText("已取消尚未执行的任务"))

async function openTarget(batch, accountId) {
  if (openingTargets.has(batch.batchId)) return
  openingTargets.add(batch.batchId)
  try {
    if (accountId === undefined) {
      const preview = batch.items ? batch : await store.inspectTarget(batch.batchId)
      if (preview === null) {
        say(store.error ?? uiText("无法读取任务账号"), 'error')
        return
      }
      if (preview.items.length !== 1) {
        store.detail = preview
        say(uiText("请在下方选择任务账号，点击「使用此账号查看」"), 'info')
        return
      }
      accountId = preview.items[0].accountId
    }
    const result = await store.openTarget(batch.batchId, accountId)
    if (result === null) say(store.error ?? uiText("账号页面打开失败"), 'error')
    else say(uiText("已使用「{p0}」打开解析地址", { p0: result.displayName || uiText("任务账号") }), 'success')
  } finally {
    openingTargets.delete(batch.batchId)
  }
}

const resolveTakeover = (takeover, decision) =>
  act(
    () => store.resolveTakeover(takeover.id, decision),
    decision === 'resume'
      ? uiText("已记录人工处理，本次提交结果需要你核对")
      : uiText("已终止该任务"),
  )

/** 有任务在跑或有人在等的时候才轮询，闲置时不打扰本地服务。 */
function schedulePolling() {
  timer = window.setInterval(() => {
    if (store.needsPolling) store.load()
  }, 3000)
}

let disposed = false
onMounted(async () => {
  await store.load()
  if (!disposed) schedulePolling()
})

onBeforeUnmount(() => {
  disposed = true
  if (timer !== null) window.clearInterval(timer)
})
</script>

<template>
  <section class="tasks-view">
    <header class="tasks-view__header">
      <div>
        <h1>{{ $t("任务中心") }}</h1>
        <p>{{ $t("查看每个批次的逐账号结果，暂停、取消或处理需要人工介入的任务。") }}</p>
        <p>{{ $t("每页 10 条，最多展示最近 30 条记录（3 页），按新到旧排序；仅限制展示，不删除历史数据。") }}</p>
      </div>
      <el-button :loading="store.loading" @click="store.load()">
        <RotateCcw :size="20" :stroke-width="1.33" aria-hidden="true" />
        <span>{{ $t("刷新") }}</span>
      </el-button>
    </header>

    <p v-if="feedback.text" class="tasks-view__feedback" :class="`is-${feedback.tone}`">
      {{ $t(feedback.text) }}
    </p>
    <p v-if="store.error" class="tasks-view__feedback is-error">{{ $t(store.error) }}</p>

    <!-- 3.8 人工接管入口：验证码/风控停在这里等人处理 -->
    <section v-if="needsAttention" class="tasks-view__takeovers">
      <h2>
        <ShieldAlert :size="20" :stroke-width="1.33" aria-hidden="true" />
        {{ $t("需要人工处理（") }}{{ store.takeovers.length }}）
      </h2>
      <p class="tasks-view__note">
        {{ $t("浏览器窗口保持打开，请在窗口里完成验证后回到这里选择。系统不会替你绕过验证码或风控。") }}
      </p>
      <article v-for="takeover in store.takeovers" :key="takeover.id" class="tasks-view__takeover">
        <div>
          <strong>{{ takeover.accountLabel }}</strong>
          <span class="tasks-view__muted">{{ $t(platformLabel(takeover.platform)) }} · {{ $t(takeover.reason) }}</span>
        </div>
        <div class="tasks-view__takeover-actions">
          <el-button size="small" :loading="store.busy" @click="resolveTakeover(takeover, 'resume')">
            {{ $t("我已处理完，继续") }}
          </el-button>
          <el-button size="small" type="danger" plain :loading="store.busy" @click="resolveTakeover(takeover, 'abort')">
            {{ $t("终止这条任务") }}
          </el-button>
        </div>
      </article>
    </section>

    <div class="tasks-view__filters">
      <el-select
        :model-value="store.filters.status"
        :placeholder="$t(&quot;全部状态&quot;)"
        clearable
        :aria-label="$t(&quot;按批次状态筛选&quot;)"
        @change="store.setFilter({ status: $event ?? '' })"
      >
        <el-option
          v-for="(label, value) in BATCH_STATUS_LABELS"
          :key="value"
          :label="$t(label)"
          :value="value"
        />
      </el-select>
      <el-select
        :model-value="store.filters.action"
        :placeholder="$t(&quot;全部动作&quot;)"
        clearable
        :aria-label="$t(&quot;按动作筛选&quot;)"
        @change="store.setFilter({ action: $event ?? '' })"
      >
        <el-option :label="$t(&quot;评论&quot;)" value="comment" />
        <el-option :label="$t(&quot;点赞&quot;)" value="like" />
        <el-option :label="$t(&quot;收藏&quot;)" value="favorite" />
        <el-option :label="$t(&quot;关注&quot;)" value="follow" />
      </el-select>
    </div>

    <el-table :data="store.batches" class="tasks-view__table" :empty-text="$t(&quot;还没有任务批次&quot;)">
      <el-table-column :label="$t(&quot;目标&quot;)" min-width="240">
        <template #default="{ row }">
          <div class="tasks-view__target">
            <span class="tasks-view__target-title">{{ row.target.summary ?? row.target.normalizedUrl }}</span>
            <span class="tasks-view__muted">{{ $t(platformLabel(row.target.platform)) }} · #{{ row.batchId }}</span>
            <span v-if="row.engagementContext" class="tasks-view__muted">{{ $t("上下文修订") }} {{ row.engagementContext.contextRevision }} {{ $t("· 本机声明") }}
              <el-button text @click="openContext(row.engagementContext)">{{ $t("查看接力来源") }}</el-button>
              <el-button v-if="creationEnabled && row.engagementContext.projectId" text @click="openProject(row.engagementContext)">{{ $t("返回作品 #") }}{{ row.engagementContext.projectId }}</el-button>
            </span>
          </div>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;动作&quot;)" width="90">
        <template #default="{ row }">{{ $t(ACTION_LABELS[row.action] ?? row.action) }}</template>
      </el-table-column>
      <el-table-column :label="$t(&quot;状态&quot;)" width="130">
        <template #default="{ row }">
          <el-tag :type="batchStateTone(row)" size="small">{{ $t(batchStateLabel(row)) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;进度&quot;)" width="100">
        <template #default="{ row }">
          <span class="tasks-view__metric">{{ progressText(row) }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;结果&quot;)" min-width="200">
        <template #default="{ row }">
          <span class="tasks-view__counts">
            <span v-if="row.counts.succeeded">{{ $t("成功") }} {{ row.counts.succeeded }}</span>
            <span v-if="row.counts.failed" class="is-danger">{{ $t("失败") }} {{ row.counts.failed }}</span>
            <span v-if="row.counts.unknown" class="is-warning">{{ $t("未知") }} {{ row.counts.unknown }}</span>
            <span v-if="row.counts.skipped">{{ $t("跳过") }} {{ row.counts.skipped }}</span>
            <span v-if="row.counts.cancelled">{{ $t("取消") }} {{ row.counts.cancelled }}</span>
            <span v-if="row.counts.waiting_for_user" class="is-warning">
              {{ $t("待人工") }} {{ row.counts.waiting_for_user }}
            </span>
          </span>
          <el-button
            size="small"
            text
            type="primary"
            :disabled="!row.target?.normalizedUrl"
            :loading="openingTargets.has(row.batchId)"
            @click="openTarget(row)"
          >
            <ExternalLink :size="20" aria-hidden="true" />
            <span>{{ $t("查看解析地址") }}</span>
          </el-button>
        </template>
      </el-table-column>
      <el-table-column :label="$t(&quot;创建时间&quot;)" width="150">
        <template #default="{ row }">{{ formatTimestamp(row.createdAt) }}</template>
      </el-table-column>
      <el-table-column :label="$t(&quot;操作&quot;)" width="230" fixed="right">
        <template #default="{ row }">
          <el-button size="small" text @click="store.openDetail(row.batchId)">{{ $t("详情") }}</el-button>
          <el-button v-if="canPause(row)" size="small" text :loading="store.busy" @click="pause(row)">
            <PauseCircle :size="20" :stroke-width="1.33" aria-hidden="true" />
            <span>{{ $t("暂停") }}</span>
          </el-button>
          <el-button v-if="canResume(row)" size="small" text :loading="store.busy" @click="resume(row)">
            <PlayCircle :size="20" :stroke-width="1.33" aria-hidden="true" />
            <span>{{ $t("恢复") }}</span>
          </el-button>
          <el-button
            v-if="canCancel(row)"
            size="small"
            text
            type="danger"
            :loading="store.busy"
            @click="cancel(row)"
          >
            <XCircle :size="20" :stroke-width="1.33" aria-hidden="true" />
            <span>{{ $t("取消") }}</span>
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      v-if="store.total > store.filters.limit"
      layout="prev, pager, next"
      :total="store.total"
      :page-size="store.filters.limit"
      :current-page="store.page"
      @current-change="store.setPage($event)"
    />

    <el-drawer
      :model-value="store.detail !== null"
      :title="$t(&quot;批次详情&quot;)"
      size="620px"
      @close="store.closeDetail()"
    >
      <template v-if="store.detail">
        <div class="tasks-view__detail-target">
          <span class="tasks-view__target-title">{{ store.detail.target?.summary ?? store.detail.target?.normalizedUrl }}</span>
          <el-button
            size="small"
            type="primary"
            plain
            :disabled="!store.detail.target?.normalizedUrl"
            :loading="openingTargets.has(store.detail.batchId)"
            @click="openTarget(store.detail)"
          >
            <ExternalLink :size="20" aria-hidden="true" />
            <span>{{ $t("查看解析地址") }}</span>
          </el-button>
          <p v-if="feedback.text" role="status" class="tasks-view__feedback" :class="`is-${feedback.tone}`">{{ $t(feedback.text) }}</p>
          <p class="tasks-view__note">{{ $t("使用任务账号的登录状态查看页面；关闭该浏览器窗口后，可继续运行此账号的任务。") }}</p>
        </div>
        <dl class="tasks-view__detail-meta">
          <div>
            <dt>{{ $t("动作") }}</dt>
            <dd>{{ $t(ACTION_LABELS[store.detail.action] ?? store.detail.action) }}</dd>
          </div>
          <div>
            <dt>{{ $t("状态") }}</dt>
            <dd>{{ $t(batchStateLabel(store.detail)) }}</dd>
          </div>
          <div>
            <dt>{{ $t("提交时间") }}</dt>
            <dd>{{ formatTimestamp(store.detail.confirmedAt) }}</dd>
          </div>
          <div>
            <dt>{{ $t("总操作数") }}</dt>
            <dd class="tasks-view__metric">{{ store.detail.totalOperations }}</dd>
          </div>
        </dl>

        <el-table :data="store.detail.items" class="tasks-view__table">
          <el-table-column prop="accountName" :label="$t(&quot;账号&quot;)" min-width="120" />
          <el-table-column :label="$t(&quot;状态&quot;)" width="120">
            <template #default="{ row }">
              <el-tag :type="TASK_STATUS_TONE[row.status]" size="small">
                {{ $t(TASK_STATUS_LABELS[row.status] ?? row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="$t(&quot;说明&quot;)" min-width="200">
            <template #default="{ row }">
              <span v-if="row.errorMessage" class="tasks-view__muted">{{ $t(row.errorMessage) }}</span>
              <span v-else>{{ row.commentText ?? '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="$t(&quot;查看页面&quot;)" width="155">
            <template #default="{ row }">
              <el-button size="small" text type="primary"
                :disabled="!store.detail.target?.normalizedUrl"
                :loading="openingTargets.has(store.detail.batchId)"
                @click="openTarget(store.detail, row.accountId)">
                {{ $t("使用此账号查看") }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>

        <section v-if="store.detail.controlEvents.length" class="tasks-view__events">
          <h3>{{ $t("控制操作记录") }}</h3>
          <p class="tasks-view__note">{{ $t("暂停、恢复、取消和人工处理都会留下不可修改的记录。") }}</p>
          <ul>
            <li v-for="event in store.detail.controlEvents" :key="event.id">
              <span class="tasks-view__metric">{{ formatTimestamp(event.occurredAt) }}</span>
              <strong>{{ $t(CONTROL_EVENT_LABELS[event.event] ?? event.event) }}</strong>
              <span class="tasks-view__muted">{{ $t(event.detail) }}</span>
            </li>
          </ul>
        </section>

        <p v-if="store.detail.counts.unknown" class="tasks-view__warning">
          <CircleAlert :size="20" :stroke-width="1.33" aria-hidden="true" />
          {{ $t("有") }} {{ store.detail.counts.unknown }} {{ $t("条任务结果未知，请到平台人工核对，系统不会自动重发。") }}
        </p>
      </template>
    </el-drawer>
  </section>
</template>

<style scoped>
.tasks-view { display: grid; gap: var(--space-lg); }
.tasks-view__header { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-lg); }
.tasks-view__header h1 { margin: 0 0 var(--space-xs); color: var(--color-text-primary); font-size: var(--font-page-title); font-weight: 700; }
.tasks-view__header p { margin: 0; color: var(--color-text-tertiary); }
.tasks-view__takeovers { display: grid; gap: var(--space-sm); padding: var(--space-lg); border-radius: var(--radius-lg); background: var(--color-warning-bg); }
.tasks-view__takeovers h2 { display: flex; align-items: center; gap: var(--space-sm); margin: 0; color: var(--color-warning-normal); font-size:var(--font-card-title); font-weight: 600; }
.tasks-view__takeover { display: flex; align-items: center; justify-content: space-between; gap: var(--space-md); padding: var(--space-md); border-radius: var(--radius-m); background: var(--color-fill-white); }
.tasks-view__takeover-actions { display: flex; gap: var(--space-sm); }
.tasks-view__filters { display: flex; flex-wrap: wrap; gap: var(--space-sm); }
.tasks-view__filters > * { width: 168px; }
.tasks-view__table { border-radius: var(--radius-lg); background: var(--color-fill-white); }
.tasks-view__target { display: grid; gap: 2px; }
.tasks-view__target-title { color: var(--color-text-primary); font-weight: 600; }
.tasks-view__muted { color: var(--color-text-tertiary); font-size: var(--font-meta); }
.tasks-view__metric { font-variant-numeric: tabular-nums; }
.tasks-view__counts { display: flex; flex-wrap: wrap; gap: var(--space-sm); font-size: var(--font-meta); color: var(--color-text-secondary); }
.tasks-view__counts .is-danger { color: var(--color-error-normal); }
.tasks-view__counts .is-warning { color: var(--color-warning-normal); }
.tasks-view__detail-meta { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-md); margin: 0 0 var(--space-lg); }
.tasks-view__detail-target { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-sm); margin-bottom: var(--space-lg); overflow-wrap: anywhere; }
.tasks-view__detail-meta dt { margin-bottom: 2px; color: var(--color-text-tertiary); font-size: var(--font-meta); }
.tasks-view__detail-meta dd { margin: 0; color: var(--color-text-primary); font-weight: 600; }
.tasks-view__events { margin-top: var(--space-lg); }
.tasks-view__events h3 { margin: 0 0 var(--space-xs); font-size: var(--font-meta); font-weight: 600; }
.tasks-view__events ul { display: grid; gap: var(--space-xs); margin: var(--space-sm) 0 0; padding: 0; list-style: none; }
.tasks-view__events li { display: flex; flex-wrap: wrap; gap: var(--space-sm); font-size: var(--font-meta); color: var(--color-text-secondary); }
.tasks-view__note { margin: 0; color: var(--color-text-tertiary); font-size: var(--font-meta); }
.tasks-view__warning { display: flex; align-items: center; gap: var(--space-sm); margin-top: var(--space-lg); padding: var(--space-md); border-radius: var(--radius-m); background: var(--color-warning-bg); color: var(--color-warning-normal); }
.tasks-view__feedback { margin: 0; padding: var(--space-sm) var(--space-md); border-radius: var(--radius-m); }
.tasks-view__feedback.is-success { background: var(--color-success-bg); color: var(--color-success-normal); }
.tasks-view__feedback.is-error { background: var(--color-error-bg); color: var(--color-error-normal); }
.tasks-view__feedback.is-warning { background: var(--color-warning-bg); color: var(--color-warning-normal); }
.tasks-view__feedback.is-info { background: var(--color-info-bg); color: var(--color-info-normal); }
@media (max-width: 767px) {
  .tasks-view__header { flex-direction: column; }
  .tasks-view__filters > * { width: 100%; }
  .tasks-view__takeover { flex-direction: column; align-items: flex-start; }
  .tasks-view__detail-meta { grid-template-columns: 1fr; }
}
</style>
