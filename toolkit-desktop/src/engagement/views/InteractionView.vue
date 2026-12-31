<script setup>
import { t as uiText } from '../../i18n/index.js'

import { computed, onMounted, reactive, ref, watch } from 'vue'
import {
  CircleAlert,
  Link2,
  ListChecks,
  MessageSquareText,
  Search,
  Trash2,
} from '../../icons/index.js'
import { useRouter } from 'vue-router'
import DeepSeekCandidates from '../components/DeepSeekCandidates.vue'
import { consumeEngagementContext } from '../context.js'
import { creationEnabled } from '../../../../toolkit-web/web/src/creation/features.mjs'

import { PLATFORM_LABELS, useAccountsStore } from '../stores/accounts.js'
import {
  ACTION_LABELS,
  TASK_STATUS_LABELS,
  useInteractionStore,
} from '../stores/interaction.js'

const store = useInteractionStore()
const accounts = useAccountsStore()
const router = useRouter()

const url = ref('')
const projectId=ref('')
const feedback = reactive({ text: '', tone: 'info' })
const drafts = reactive({})
watch(() => store.batch?.batchId, () => {
  for (const key of Object.keys(drafts)) delete drafts[key]
  for (const item of store.batch?.items ?? []) drafts[item.taskId] = item.commentText ?? ''
}, { immediate: true })
const hasUnsavedComments = computed(() => store.batch?.action === 'comment' && store.batch.items.some(item =>
  drafts[item.taskId] !== undefined && drafts[item.taskId] !== (item.commentText ?? ''),
))

const TONES = ['平和', '认真', '轻松', '直接', '克制']

function say(text, tone = 'info') {
  feedback.text = text
  feedback.tone = tone
}

function platformLabel(platform) {
  return uiText(PLATFORM_LABELS[platform] ?? platform)
}

/** 各平台自己的内容类型叫法；没收录的按原样显示，不猜。 */
const CONTENT_TYPE_LABELS = {
  article: '图文',
  weitoutiao: '微头条',
  video: '视频',
  note: '笔记',
}

function contentTypeLabel(contentType) {
  if (!contentType) return uiText("未知")
  return uiText(CONTENT_TYPE_LABELS[contentType] ?? contentType)
}

const selectableAccounts = computed(() => {
  if (store.target === null) return []
  return accounts.accounts.filter((account) => account.platform === store.target.platform)
})

const selectedCount = computed(() => accounts.selectedIds.length)

/** 如实说明这个平台开放了什么，而不是一句写死的话。 */
const actionNote = computed(() => {
  const names = store.availableActions.map((item) => uiText(item.label)).join('、')
  const platform = store.target ? platformLabel(store.target.platform) : uiText("当前平台")
  return names ? uiText("{p0}可使用{p1}。选择动作与账号，点击立即执行。", { p0: platform, p1: names }) : uiText("{p0}当前未接入此类互动，请选择支持的平台或内容。", { p0: platform })
})

/** 评论必须逐账号有内容；其他动作不需要文本。 */
const canSubmit = computed(() => {
  if (store.busy || store.aiBusy || store.resolving) return false
  if (store.engagementContext && (!store.engagementContext.executable || url.value !== store.engagementContext.url)) return false
  if (store.target === null || selectedCount.value === 0) return false
  if (!store.availableActions.some(item => item.value === store.action)) return false
  if (store.action === 'follow' && !store.target.authorId) return false
  if (store.action !== 'comment') return true
  // 用了逐账号文本：每个账号都得有内容，且没有未处理的重复/相似。
  if (Object.keys(store.aiDrafts).length > 0) return store.aiReady
  return store.commentTemplate.trim().length > 0
})

async function resolve() {
  if (store.busy) return
  const target = await store.resolveTarget(url.value)
  if (target === null) {
    say(store.error ?? uiText("链接解析失败"), 'error')
    return
  }
  say(uiText("已识别：{p0} · {p1}", { p0: platformLabel(target.platform), p1: target.summary ?? target.contentId }), 'success')
  accounts.selectedIds = []
  // 只让用户在目标所属平台的账号里选，避免拿小红书账号去评论头条。
  await accounts.setFilter({ platform: target.platform })
}

function onSelectionChange(rows) {
  accounts.selectedIds = rows.map((row) => row.id)
  // 账号增删要同步草稿映射：新增的留空待生成，移除的直接踢出待执行集合。
  if (store.action === 'comment') store.syncDraftAccounts(accounts.selectedIds)
}

async function submit() {
  if (store.busy) return
  const batch = await store.submit(accounts.selectedIds)
  if (batch === null) {
    say(store.error ?? uiText("执行未能启动"), 'error')
    return
  }
  say(uiText("已开始执行，可在任务中心查看逐账号进度"), 'success')
}

async function discard() {
  const batch = await store.cancel()
  if (batch === null) {
    say(store.error ?? uiText("取消失败"), 'error')
    return
  }
  store.batch = null
  say(uiText("已取消任务"), 'info')
}

async function execute() {
  if (store.busy) return
  const batch = await store.execute(drafts)
  if (batch === null) {
    say(store.error ?? uiText("执行未能启动"), 'error')
    return
  }
  say(uiText("已开始执行，可在任务中心查看逐账号进度"), 'success')
}

function goToTasks() {
  router.push('/engagement/tasks')
}

/**
 * 执行记录说明这批文本从哪来、当前校验结论是什么。
 *
 * 全部读当前批次：来源逐条来自后端记录，检查结论来自后端按当前文本重新算的
 * blockingReasons。在这里改了一条之后，上一次的「无未处理项」立刻失效。
 */
const batchNote = computed(() => {
  const items = store.batch?.items ?? []
  if (!items.length) return ''

  const generated = items.filter((item) => item.source?.promptVersion)
  const handEdited = items.filter((item) => item.source?.edited)
  const versions = [...new Set(generated.map((item) => item.source.promptVersion))]
  const models = [...new Set(generated.map((item) => item.source.model).filter(Boolean))]

  const parts = []
  if (generated.length) {
    parts.push(
      uiText("{p0} 条由 {p1} 生成（提示词 {p2}）", { p0: generated.length, p1: models.join('、') || uiText("模型"), p2: versions.join('、') }),
    )
  }
  const manual = items.length - generated.length
  if (manual) parts.push(uiText("{p0} 条手写", { p0: manual }))
  if (handEdited.length) parts.push(uiText("其中 {p0} 条经你手动修改", { p0: handEdited.length }))

  const blocked = store.batch.blockingReasons.length
  const verdict = blocked
    ? uiText("按当前文本重新检查后仍有未处理项，见上方原因。")
    : uiText("已按当前文本重新做过长度、重复与高度相似检查，无未处理项。")
  return uiText("共 {p0} 条：{p1}。{p2}", { p0: items.length, p1: parts.join('；'), p2: verdict })
})

/** 逐条来源，落到执行记录每一行上。 */
function sourceLabel(item) {
  const source = item.source
  if (!source || !source.promptVersion) return source?.edited ? uiText("手写") : uiText("手写 / 来源未记录")
  const base = uiText("{p0} · 提示词 {p1}", { p0: source.model ?? uiText("模型"), p1: source.promptVersion })
  return source.edited ? uiText("{p0} · 已手改", { p0: base }) : base
}

function startOver() {
  if (store.busy) return
  url.value = ''
  store.reset()
  accounts.selectedIds = []
  say('', 'info')
}

function rememberContextRoute(context){router.replace?.({query:{...(router.currentRoute?.value?.query || {}),engagementContext:context.contextId}})}
async function saveExternalContext(){
  const context=await store.openContext({operationId:crypto.randomUUID(),url:url.value,...(creationEnabled&&projectId.value?{projectId:Number(projectId.value)}:{})})
  if(context){rememberContextRoute(context);url.value=context.url;accounts.selectedIds=[];say(uiText("人工来源已保存，请解析核对作品与作者"))}
  else say(store.error || uiText("上下文保存失败"),'error')
}
onMounted(async () => {
  accounts.load()
  const staged=consumeEngagementContext() || (router.currentRoute?.value?.query?.engagementContext ? {contextId:String(router.currentRoute.value.query.engagementContext)} : null)
  if(staged){const context=await store.openContext(staged);if(context){rememberContextRoute(context);url.value=context.url;projectId.value=context.projectId || '';accounts.selectedIds=[]}else say(store.error || uiText("无法读取上下文"),'error')}
})
</script>

<template>
  <section class="interaction-view">
    <header class="interaction-view__header">
      <div>
        <h1>{{ $t("互动执行") }}</h1>
        <p>{{ $t("粘贴目标链接，选择账号和动作，点击立即执行即可提交到平台。") }}</p>
      </div>
      <el-button v-if="store.hasTarget" text :disabled="store.busy" @click="startOver">{{ $t("重新开始") }}</el-button>
    </header>

    <p v-if="feedback.text" class="interaction-view__feedback" :class="`is-${feedback.tone}`">
      {{ $t(feedback.text) }}
    </p>

    <!-- 第一步：目标解析 -->
    <section class="interaction-view__card">
      <h2><Link2 :size="20" :stroke-width="1.33" aria-hidden="true" /> {{ $t("1. 目标链接") }}</h2>
      <div class="interaction-view__resolve">
        <el-input
          v-model="url"
          :placeholder="$t(&quot;粘贴链接，或直接粘平台「分享 → 复制链接」的整段文字&quot;)"
          :aria-label="$t(&quot;目标链接&quot;)"
          :disabled="store.busy"
          clearable
          @keyup.enter="resolve"
        />
        <el-button :type="store.hasTarget ? 'default' : 'primary'" :disabled="store.busy" :loading="store.resolving" @click="resolve">
          <Search :size="20" :stroke-width="1.33" aria-hidden="true" />
          <span>{{ $t("解析") }}</span>
        </el-button>
      </div>

      <div class="interaction-view__resolve" v-if="!store.batch">
        <el-input v-if="creationEnabled" v-model="projectId" :aria-label="$t(&quot;关联作品编号（可选）&quot;)" :placeholder="$t(&quot;关联作品编号（可选）&quot;)" :disabled="store.busy" />
        <el-button :disabled="store.busy || !url.trim()" @click="saveExternalContext">{{ $t("保存人工来源") }}</el-button>
      </div>
      <p class="interaction-view__note">{{ $t("人工来源只登记你指定的链接，不声称由 Toolkit 发布。回复、评论点赞和转发本期不支持。") }}</p>
      <section v-if="store.engagementContext" class="interaction-view__note" :aria-label="$t(&quot;互动上下文&quot;)">
        <p>{{ $t("来源：") }}{{ store.engagementContext.sourceKind === 'external_manual' ? $t("人工外部链接") : store.engagementContext.sourceKind === 'receipt_manual' ? $t("人工登记回执") : $t("本机发布回执") }} {{ $t("· 修订") }} {{ store.engagementContext.contextRevision }} {{ $t("· 本机声明") }}</p>
        <p>{{ $t("作品作者 UID：") }}{{ store.target?.authorId || $t("尚未核对") }} {{ $t("· 发布账号 UID：") }}{{ store.engagementContext.publisherUid || $t("未知（不会推断）") }}</p>
        <p>{{ $t("执行账号由下方独立选择，不复用发布账号的凭据。核对时间：") }}{{ store.engagementContext.verifiedAt || $t("尚未核对") }}</p>
        <p v-if="!store.engagementContext.executable">{{ $t(store.engagementContext.blockingReason) }}</p>
        <p v-if="creationEnabled && store.engagementContext.projectId">{{ $t("关联作品 #") }}{{ store.engagementContext.projectId }}</p>
        <p v-if="store.engagementContext.batches.length">{{ $t("已有") }} {{ store.engagementContext.batches.length }} {{ $t("个批次，重新打开不会执行。") }}<el-button text @click="goToTasks">{{ $t("查看原任务") }}</el-button></p>
      </section>
      <p class="interaction-view__note">{{ $t("解析时自动使用同平台最近使用的已登录账号；无可用账号时，仅解析公开内容。") }}</p>
      <dl v-if="store.target" class="interaction-view__target">
        <div class="interaction-view__target-wide">
          <dt>{{ $t("解析账号（不是本次执行账号）") }}</dt>
          <dd>{{ store.target.resolvedWithAccount?.displayName || $t("未使用登录账号（公开内容）") }}</dd>
        </div>
        <div>
          <dt>{{ $t("平台") }}</dt>
          <dd>{{ $t(platformLabel(store.target.platform)) }}</dd>
        </div>
        <div>
          <dt>{{ $t("类型") }}</dt>
          <dd>{{ $t(contentTypeLabel(store.target.contentType)) }}</dd>
        </div>
        <div class="interaction-view__target-wide">
          <dt>{{ $t("标题") }}</dt>
          <dd>{{ store.target.summary ?? $t("（页面未提供标题）") }}</dd>
        </div>
        <!-- 粘的是一整段分享文案时，用户得看得见系统到底认下了哪一条链接。 -->
        <div class="interaction-view__target-wide">
          <dt>{{ $t("链接") }}</dt>
          <dd class="interaction-view__target-url">{{ store.target.normalizedUrl }}</dd>
        </div>
      </dl>
    </section>

    <!-- 第二步：动作与账号 -->
    <fieldset v-if="store.hasTarget && !store.batch" :disabled="store.busy" class="interaction-view__card interaction-view__form">
      <h2><MessageSquareText :size="20" :stroke-width="1.33" aria-hidden="true" /> {{ $t("2. 动作与账号") }}</h2>

      <el-radio-group
        :model-value="store.action"
        :aria-label="$t(&quot;选择动作&quot;)"
        @change="store.action = $event"
      >
        <el-radio-button
          v-for="item in (store.target.actions || [])"
          :key="item.value"
          :value="item.value"
          :disabled="item.enabled !== true"
        >
          {{ $t(item.label) }}{{ item.enabled === true ? '' : $t("（不可用）") }}
        </el-radio-button>
      </el-radio-group>
      <p class="interaction-view__note">{{ $t(actionNote) }}</p>
      <p v-for="item in (store.target.actions || []).filter(action => action.enabled !== true)" :key="item.value" class="interaction-view__note">
        {{ $t(item.label) }}{{ $t("不可用：") }}{{ $t(item.reason) || $t("当前平台暂不支持此动作") }}
      </p>
      <p v-if="['favorite', 'follow'].includes(store.action)" class="interaction-view__note">
        {{ $t("已有收藏或关注状态会跳过；结果未知时请先在平台核对。") }}
      </p>
      <p v-if="store.action === 'follow'" class="interaction-view__note">
        {{ $t("要关注的作者：") }}{{ store.target.author || $t("未提供名称") }}
        （{{ store.target.authorId || $t("未解析出作者标识，请重新解析目标") }}）
      </p>

      <template v-if="store.action === 'comment'">
        <label class="interaction-view__field">
          <span>{{ $t("我想表达的内容") }}</span>
          <el-input
            :model-value="store.intent.userText"
            type="textarea"
            :rows="5"
            :placeholder="$t(&quot;把你的完整想法写在这里，多写几段也没关系。AI 会按你的原话为每个账号各写一条不同的评论，不会改变你的意思。&quot;)"
            :aria-label="$t(&quot;我想表达的内容&quot;)"
            @update:model-value="store.setIntent({ userText: $event })"
          />
          <small>{{ $t("原话会完整传给 DeepSeek；太长会明确提示你缩短，不会被悄悄截断。") }}</small>
        </label>

        <div class="interaction-view__intent-row">
          <label class="interaction-view__field">
            <span>{{ $t("补充要求（可选）") }}</span>
            <el-input
              :model-value="store.intent.extra"
              :placeholder="$t(&quot;例如：别写得太官方、提一下时间成本&quot;)"
              :aria-label="$t(&quot;补充要求&quot;)"
              @update:model-value="store.setIntent({ extra: $event })"
            />
          </label>
          <label class="interaction-view__field interaction-view__field--tone">
            <span>{{ $t("语气（可选）") }}</span>
            <el-select
              :model-value="store.intent.tone"
              :placeholder="$t(&quot;不指定&quot;)"
              clearable
              :aria-label="$t(&quot;语气&quot;)"
              @change="store.setIntent({ tone: $event ?? '' })"
            >
              <el-option v-for="tone in TONES" :key="tone" :label="$t(tone)" :value="tone" />
            </el-select>
          </label>
        </div>

        <DeepSeekCandidates />
      </template>

      <el-table
        :data="selectableAccounts"
        class="interaction-view__table"
        :empty-text="$t(&quot;该平台还没有可用账号，请先到账号管理添加&quot;)"
        @selection-change="onSelectionChange"
      >
        <el-table-column type="selection" width="48" />
        <el-table-column prop="displayName" :label="$t(&quot;账号&quot;)" min-width="160" />
        <el-table-column v-if="store.engagementContext" prop="platformAccountId" :label="$t(&quot;执行账号 UID&quot;)" min-width="150" />
        <el-table-column :label="$t(&quot;登录状态&quot;)" width="120">
          <template #default="{ row }">
            <el-tag :type="row.sessionState === 'valid' ? 'success' : 'warning'" size="small">
              {{ row.sessionState === 'valid' ? $t("登录正常") : $t("需检查") }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;使用状态&quot;)" width="110">
          <template #default="{ row }">
            {{ row.usageState === 'paused' ? $t("已暂停") : $t("启用") }}
          </template>
        </el-table-column>
      </el-table>

      <div class="interaction-view__actions">
        <span class="interaction-view__muted">{{ $t("已选") }} {{ selectedCount }} {{ $t("个账号") }}</span>
        <el-button type="primary" :disabled="!canSubmit" :loading="store.busy" @click="submit">
          <ListChecks :size="20" :stroke-width="1.33" aria-hidden="true" />
          <span>{{ $t("立即执行") }}</span>
        </el-button>
      </div>
    </fieldset>

    <!-- 提交后展示记录；校验未通过时可直接编辑并再次执行。 -->
    <section v-if="store.batch" class="interaction-view__card">
      <h2><ListChecks :size="20" :stroke-width="1.33" aria-hidden="true" /> {{ $t("执行记录") }}</h2>
      <p v-if="store.busy" class="interaction-view__note" role="status">{{ $t("正在提交任务…") }}</p>

      <p class="interaction-view__summary">
        {{ $t("对") }}
        <strong v-if="store.batch.action === 'follow'">
          {{ $t("作者") }} {{ store.batch.target?.author || $t("未提供名称") }}（{{ store.batch.target?.authorId }}）
        </strong>
        <strong v-else>{{ store.batch.target?.summary ?? store.batch.target?.normalizedUrl }}</strong>
        {{ $t("执行") }}
        <strong>{{ $t(ACTION_LABELS[store.batch.action]) }}</strong>
        {{ $t("，共") }}
        <strong class="interaction-view__total">{{ store.batch.totalOperations }}</strong>
        {{ $t("次真实操作。") }}
      </p>

      <p v-if="store.batch.action === 'follow'" class="interaction-view__note">{{ $t("来源内容：") }}{{ store.batch.target?.summary || store.batch.target?.normalizedUrl }}</p>
      <p v-if="store.batch.action === 'comment' && batchNote" class="interaction-view__ai-note">
        {{ $t(batchNote) }}
      </p>

      <ul v-if="store.batch.blockingReasons.length" class="interaction-view__blocked">
        <li v-for="reason in store.batch.blockingReasons" :key="reason">
          <CircleAlert :size="20" :stroke-width="1.33" aria-hidden="true" />
          <span>{{ $t(reason) }}</span>
        </li>
      </ul>

      <el-table :data="store.batch.items" class="interaction-view__table">
        <el-table-column prop="accountName" :label="$t(&quot;账号&quot;)" min-width="140" />
        <el-table-column v-if="store.batch.action === 'comment'" :label="$t(&quot;评论内容&quot;)" min-width="320">
          <template #default="{ row }">
            <div v-if="store.isDraft" class="interaction-view__edit">
              <el-input
                v-model="drafts[row.taskId]"
                type="textarea"
                :rows="2"
                maxlength="200"
                :disabled="store.busy"
                :aria-label="$t(&quot;{p0} 的评论内容&quot;, { p0: row.accountName })"
              />
            </div>
            <span v-else>{{ row.commentText }}</span>
            <p class="interaction-view__source">{{ $t(sourceLabel(row)) }}</p>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;状态&quot;)" width="130">
          <template #default="{ row }">{{ $t(TASK_STATUS_LABELS[row.status] ?? row.status) }}</template>
        </el-table-column>
      </el-table>

      <div class="interaction-view__actions">
        <el-button v-if="store.isDraft || store.canExecute" :disabled="store.busy" @click="discard">
          <Trash2 :size="20" :stroke-width="1.33" aria-hidden="true" />
          <span>{{ $t("取消任务") }}</span>
        </el-button>
        <el-button
          v-if="store.isDraft || store.canExecute"
          type="primary"
          :disabled="store.busy || (store.isDraft && !store.batch.readyToConfirm && !hasUnsavedComments)"
          :loading="store.busy"
          @click="execute"
        >
          {{ $t("立即执行") }}
        </el-button>
        <el-button text @click="goToTasks">{{ $t("前往任务中心") }}</el-button>
      </div>
      <p v-if="store.isDraft && hasUnsavedComments" class="interaction-view__note">{{ $t("点击立即执行时会自动保存修改后的评论。") }}</p>
    </section>
  </section>
</template>

<style scoped>
.interaction-view { display: grid; gap: var(--space-lg); }
.interaction-view__form { min-width: 0; margin: 0; border: 0; }
.interaction-view__header { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-lg); }
.interaction-view__header h1 { margin: 0 0 var(--space-xs); color: var(--color-text-primary); font-size: var(--font-page-title); font-weight: 700; }
.interaction-view__header p { margin: 0; color: var(--color-text-tertiary); }
.interaction-view__card { display: grid; gap: var(--space-md); padding: var(--space-xl); border-radius: var(--radius-lg); background: var(--color-fill-white); box-shadow: var(--shadow-bottom); }
.interaction-view__card h2 { display: flex; align-items: center; gap: var(--space-sm); margin: 0; color: var(--color-text-primary); font-size:var(--font-card-title); font-weight: 600; }
.interaction-view__resolve { display: flex; gap: var(--space-sm); }
.interaction-view__target { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-md); margin: 0; padding: var(--space-md) var(--space-lg); border-radius: var(--radius-m); background: var(--color-info-bg); }
.interaction-view__target-wide { grid-column: 1 / -1; }
.interaction-view__target dt { margin-bottom: 2px; color: var(--color-text-tertiary); font-size: var(--font-meta); }
.interaction-view__target dd { margin: 0; color: var(--color-text-primary); font-weight: 600; }
.interaction-view__target-url { word-break: break-all; font-family: var(--font-mono, ui-monospace, monospace); font-size: var(--font-meta); font-weight: 400; }
.interaction-view__note { margin: 0; color: var(--color-text-tertiary); font-size: var(--font-meta); }
.interaction-view__source { margin: 4px 0 0; color: var(--color-text-tertiary); font-size: var(--font-meta); }
.interaction-view__ai-note { margin: 0; padding: var(--space-sm) var(--space-md); border-radius: var(--radius-m); background: var(--color-info-bg); color: var(--color-text-secondary); font-size: var(--font-meta); }
.interaction-view__field { display: grid; gap: 4px; }
.interaction-view__field > span { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); }
.interaction-view__field small { color: var(--color-text-tertiary); font-size: var(--font-meta); }
.interaction-view__intent-row { display: grid; grid-template-columns: 1fr 200px; gap: var(--space-md); }
@media (max-width: 767px) { .interaction-view__intent-row { grid-template-columns: 1fr; } }
.interaction-view__table { border-radius: var(--radius-m); }
.interaction-view__actions { display: flex; align-items: center; justify-content: flex-end; gap: var(--space-md); }
.interaction-view__muted { margin-right: auto; color: var(--color-text-tertiary); }
.interaction-view__summary { margin: 0; padding: var(--space-md) var(--space-lg); border-radius: var(--radius-m); background: var(--color-warning-bg); color: var(--color-text-secondary); }
.interaction-view__total { font-variant-numeric: tabular-nums; font-size: var(--font-card-title); }
.interaction-view__blocked { display: grid; gap: var(--space-xs); margin: 0; padding: var(--space-md) var(--space-lg); list-style: none; border-radius: var(--radius-m); background: var(--color-error-bg); color: var(--color-error-normal); }
.interaction-view__blocked li { display: flex; align-items: center; gap: var(--space-sm); }
.interaction-view__edit { display: flex; align-items: flex-start; gap: var(--space-sm); }
.interaction-view__feedback { margin: 0; padding: var(--space-sm) var(--space-md); border-radius: var(--radius-m); }
.interaction-view__feedback.is-success { background: var(--color-success-bg); color: var(--color-success-normal); }
.interaction-view__feedback.is-error { background: var(--color-error-bg); color: var(--color-error-normal); }
.interaction-view__feedback.is-warning { background: var(--color-warning-bg); color: var(--color-warning-normal); }
.interaction-view__feedback.is-info { background: var(--color-info-bg); color: var(--color-info-normal); }
@media (max-width: 767px) {
  .interaction-view__header { flex-direction: column; }
  .interaction-view__resolve { flex-direction: column; }
  .interaction-view__target { grid-template-columns: 1fr; }
}
</style>
