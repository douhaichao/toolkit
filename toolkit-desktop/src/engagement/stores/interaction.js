import { defineStore } from 'pinia'
import { invoke } from '@tauri-apps/api/core'

import { api } from '../api/client.js'
import { api as platformApi } from '../../api.js'
import { getCommentLlmMode } from '../llmMode.js'
import { useUser } from '../../store.js'
import { useAppStore } from './app.js'
import { freezeContextPayload, contextSubmission, recoverContextSubmission } from '../context.js'
import {
  MAX_SLOTS_PER_REQUEST,
  accountsInOverlaps,
  findOverlaps,
  groupForGeneration,
  mapSlotsToAccounts,
  slotMapFor,
} from './aiComments.js'

export const ACTION_LABELS = {
  comment: '评论',
  like: '点赞',
  favorite: '收藏',
  follow: '关注',
  share: '转发',
}

export const TASK_STATUS_LABELS = {
  queued: '待执行',
  running: '执行中',
  waiting_for_user: '等待人工处理',
  succeeded: '成功',
  failed: '失败',
  skipped: '已跳过',
  cancelled: '已取消',
  unknown: '结果未知',
}

export const TASK_STATUS_TONE = {
  queued: 'info',
  running: 'primary',
  waiting_for_user: 'warning',
  succeeded: 'success',
  failed: 'danger',
  skipped: 'info',
  cancelled: 'info',
  unknown: 'warning',
}

export const BATCH_STATUS_LABELS = {
  draft: '草稿',
  confirmed: '待执行',
  running: '执行中',
  completed: '已结束',
  cancelled: '已取消',
}

export const useInteractionStore = defineStore('engagement-interaction', {
  state: () => ({
    // 第一步：目标解析。没有解析成功的目标就不允许往下走。
    target: null,
    engagementContext: null,
    resolving: false,
    action: 'comment',
    commentTemplate: '',
    // 点击立即执行后创建批次，自动完成校验并启动。
    batch: null,
    busy: false,
    error: null,

    // ---- 逐账号 AI 评论（add-account-specific-ai-comments）--------------
    // 用户的完整原话。这是生成的唯一意图来源，不是标题摘要。
    intent: { userText: '', extra: '', tone: '' },
    /** 目标 / 原话 / 账号选择的修订号。任何一项变了就 +1，迟到的响应据此丢弃。 */
    revision: 0,
    /**
     * 每次生成请求的编号。发起时 +1，取消时也 +1——
     * 迟到的响应据此整批作废，不是只停掉还没发的分组。
     */
    aiGenerationId: 0,
    /**
     * accountId -> { text, locked, edited, stale, error, revision, editRevision, source }
     *
     * `editRevision` 是这一条被人工改动的次数。请求发出时记下基线，
     * 结果回来时对不上就说明用户在等待期间自己改过，这条不覆盖。
     */
    aiDrafts: {},
    aiIntentSummary: '',
    aiPromptVersion: '',
    aiModel: '',
    aiBusy: false,
    /** { total, done, failed: [{ accountIds, message }] }，分组生成的进度。 */
    aiProgress: null,
    aiError: null,
    /** 用户主动取消分组生成。取消后不再发起后续组，也不自动重试。 */
    aiCancelled: false,
  }),
  getters: {
    hasTarget(state) {
      return state.target !== null
    },
    /** Only explicitly enabled capabilities may become selectable. */
    availableActions(state) {
      return state.target ? (state.target.actions ?? []).filter(item => item.enabled === true) : []
    },
    isDraft(state) {
      return state.batch !== null && state.batch.status === 'draft'
    },
    /** 确认之后才允许执行，这是唯一的执行入口。 */
    canExecute(state) {
      return state.batch !== null && state.batch.status === 'confirmed'
    },
    totalOperations(state) {
      return state.batch?.totalOperations ?? 0
    },

    /** 当前所有草稿的重复与高度相似情况。 */
    aiOverlaps(state) {
      return findOverlaps(
        Object.entries(state.aiDrafts).map(([accountId, draft]) => ({
          accountId: Number(accountId),
          text: draft.text,
        })),
      )
    },
    /** 卷进重复/相似的账号。这些账号没处理完之前不允许确认。 */
    aiFlaggedAccounts() {
      return accountsInOverlaps(this.aiOverlaps)
    },
    /** 还没有有效文本的账号。 */
    aiMissingAccounts(state) {
      return Object.entries(state.aiDrafts)
        .filter(([, draft]) => !(draft.text ?? '').trim())
        .map(([accountId]) => Number(accountId))
    },
    /** 目标或原话变了之后还没重新生成、也没被明确核对的账号。 */
    aiPendingReviewAccounts(state) {
      return Object.entries(state.aiDrafts)
        .filter(([, draft]) => draft.stale)
        .map(([accountId]) => Number(accountId))
    },
    /**
     * 草稿是否已经可以拿去建确认单。
     *
     * 待核对也算没就绪：原话改了之后旧草稿写的还是上一版意思，
     * 必须重新生成或由用户明确核对过才能进确认单。
     */
    aiReady() {
      const ids = Object.keys(this.aiDrafts)
      if (ids.length === 0) return false
      return (
        this.aiMissingAccounts.length === 0 &&
        this.aiFlaggedAccounts.size === 0 &&
        !this.aiHasStaleDrafts
      )
    },
    aiHasStaleDrafts(state) {
      return Object.values(state.aiDrafts).some((draft) => draft.stale)
    },
  },
  actions: {
    // Keep a monotonic request identity across account switches: an old invoke
    // response must never match a fresh user's first generation after $reset.
    revokeSession() {
      const nextGeneration = this.aiGenerationId + 1
      this.$reset()
      this.aiGenerationId = nextGeneration
    },
    async ensureReady() {
      try {
        await useAppStore().ensureSidecar()
      } catch {
        throw new Error('无法连接本地服务。请通过桌面客户端启动，浏览器直接打开时互动功能不可用。')
      }
    },
    async run(work) {
      if (this.busy) return null
      this.busy = true
      this.error = null
      try {
        await this.ensureReady()
        return await work()
      } catch (error) {
        this.error = error.message ?? '操作失败'
        return null
      } finally {
        this.busy = false
      }
    },
    reset() {
      this.engagementContext = null
      this.target = null
      this.batch = null
      this.commentTemplate = ''
      this.error = null
      this.resetAi()
    },

    // ---- 逐账号 AI 评论 -------------------------------------------------

    resetAi() {
      this.aiBusy = false
      this.intent = { userText: '', extra: '', tone: '' }
      this.aiDrafts = {}
      this.aiIntentSummary = ''
      this.aiPromptVersion = ''
      this.aiModel = ''
      this.aiProgress = null
      this.aiError = null
      this.aiCancelled = false
      this.revision += 1
      this.aiGenerationId += 1
    },

    /**
     * 目标、原话或账号选择变了。
     *
     * 已有草稿不删除——用户可能只是多选了一个账号，之前写好的内容还有用——
     * 但一律标记为「待重新核对」，并递增修订号让在途响应失效。
     */
    markDraftsStale() {
      this.revision += 1
      // 在途请求用的是上一版原话，结果回来也不该再落地。
      this.aiGenerationId += 1
      // 旧请求已失效，不会再由其 finally 收尾；立即恢复当前工作台。
      this.aiBusy = false
      this.aiProgress = null
      for (const draft of Object.values(this.aiDrafts)) {
        // 空草稿没什么可核对的，标了只会让用户点一次没有意义的按钮。
        if ((draft.text ?? '').trim()) draft.stale = true
      }
    },

    /**
     * 用户看过后明确说「这些旧草稿还能用」。
     *
     * 只清掉待核对标记，不动文本——核对是人的判断，系统不替他做。
     */
    acknowledgeDrafts(accountIds = null) {
      const wanted = Array.isArray(accountIds) ? accountIds.map(Number) : null
      for (const [accountId, draft] of Object.entries(this.aiDrafts)) {
        if (wanted && !wanted.includes(Number(accountId))) continue
        draft.stale = false
      }
    },

    setIntent(patch) {
      const next = { ...this.intent, ...patch }
      const changed =
        next.userText !== this.intent.userText ||
        next.extra !== this.intent.extra ||
        next.tone !== this.intent.tone
      this.intent = next
      if (changed) this.markDraftsStale()
    },

    /**
     * 账号选择变化时同步草稿映射。
     *
     * 新增账号留空待生成；移除账号的草稿直接删掉，不能留在待执行集合里。
     * 其余账号的文本原地不动——绝不能因为增删账号让内容串位。
     *
     * 勾选账号**不**作废在途生成：那些结果是花钱换来的，而且按账号回填，
     * 已经移除的账号自然找不到草稿，不会串到别人身上。
     */
    syncDraftAccounts(accountIds) {
      const wanted = [...new Set(accountIds)]
      const next = {}
      for (const accountId of wanted) {
        next[accountId] = this.aiDrafts[accountId] ?? {
          text: '',
          locked: false,
          edited: false,
          stale: false,
          error: null,
          revision: this.revision,
          editRevision: 0,
          source: null,
        }
      }
      this.aiDrafts = next
    },

    editDraft(accountId, text) {
      const draft = this.aiDrafts[accountId]
      if (!draft) return
      draft.text = text
      // 用户改过的内容不会被批量重新生成覆盖。
      draft.edited = true
      draft.stale = false
      draft.error = null
      // 记一次人工改动：在途的那一轮结果回来时据此让路。
      draft.editRevision = (draft.editRevision ?? 0) + 1
    },

    toggleLock(accountId) {
      const draft = this.aiDrafts[accountId]
      if (draft) draft.locked = !draft.locked
    },

    /**
     * 停止本轮生成。
     *
     * 除了不再发后续分组，还要让**已经发出去、还没回来**的那一组作废——
     * 用户点了停止就是不想要这批文本了，晚几秒回来也一样。
     */
    cancelGeneration() {
      this.aiCancelled = true
      this.aiGenerationId += 1
      // 作废之后没有哪一轮会再来收尾，忙碌状态在这里收。
      this.aiBusy = false
    },

    /** 哪些账号这一轮会被覆盖：显式选中的优先，否则是所有未锁定未编辑的。 */
    accountsToGenerate(only = null) {
      const ids = Object.keys(this.aiDrafts).map(Number)
      if (Array.isArray(only) && only.length) {
        return ids.filter((id) => only.includes(id) && !this.aiDrafts[id].locked)
      }
      return ids.filter((id) => {
        const draft = this.aiDrafts[id]
        if (draft.locked) return false
        // 已编辑且还有内容的保留；空的仍然要补生成。
        if (draft.edited && (draft.text ?? '').trim()) return false
        return true
      })
    },

    /**
     * 这一轮生成是否还作数。
     *
     * 三件事任意一件发生，本轮结果就不该再落地：用户点了停止、又发起了新一轮、
     * 目标或原话变了。它们统一体现在 generationId 和 revision 上。
     */
    isCurrentGeneration(generationId, { revision, targetId } = {}) {
      if (generationId !== this.aiGenerationId) return false
      if (revision !== undefined && revision !== this.revision) return false
      if (targetId !== undefined && targetId !== this.target?.id) return false
      return true
    },

    /**
     * 为指定账号生成逐条草稿。
     *
     * 账号超过单次上限时分组，每组都带完整原话，并把已有文本一起交给模型避免
     * 重复。任一组失败只标记该组账号，保留已成功的草稿，不自动重试。
     *
     * 回填前逐条核对两件事：这一轮还作数吗（generationId），这一条在等待期间
     * 被用户改过或锁上了吗（editRevision / locked）。任何一条对不上就跳过它，
     * 人工的决定永远优先于迟到的模型结果。
     */
    async generateDrafts({ only = null } = {}) {
      if (this.target === null) {
        this.aiError = '请先解析一个目标'
        return null
      }
      if (!this.intent.userText.trim()) {
        this.aiError = '请先写下你想表达的内容'
        return null
      }
      const targets = this.accountsToGenerate(only)
      if (targets.length === 0) {
        this.aiError = '没有可生成的账号（已锁定或已手动编辑的不会被覆盖）'
        return null
      }

      const revision = this.revision
      const targetId = this.target.id
      const generationId = (this.aiGenerationId += 1)
      const groups = groupForGeneration(targets, MAX_SLOTS_PER_REQUEST)
      // 请求发出那一刻，每条草稿被人工改动过多少次。
      const editBaseline = new Map(
        targets.map((accountId) => [accountId, this.aiDrafts[accountId]?.editRevision ?? 0]),
      )

      this.aiBusy = true
      this.aiError = null
      this.aiCancelled = false
      const progress = { total: targets.length, done: 0, failed: [], preserved: [] }
      this.aiProgress = progress

      try {
        for (const group of groups) {
          if (!this.isCurrentGeneration(generationId)) break
          const { byAccount, bySlot } = slotMapFor(group)
          // 已有文本一起交给模型，避免后面几组重复前面的说法。
          const existingTexts = Object.entries(this.aiDrafts)
            .filter(([id, draft]) => !group.includes(Number(id)) && (draft.text ?? '').trim())
            .map(([, draft]) => draft.text)

          try {
            const request = {
                targetId,
                revision,
                platform: this.target.platform ?? '',
                contentType: this.target.contentType ?? '',
                title: this.target.summary ?? '',
                material: this.target.material ?? '',
                coverage: this.target.coverage ?? 'title_only',
                userText: this.intent.userText,
                extra: this.intent.extra,
                tone: this.intent.tone,
                maxChars: 200,
                slotIds: group.map((id) => byAccount.get(id)),
                existingTexts,
              }
            const response = getCommentLlmMode(useUser().me?.id) === 'cyok'
              ? await invoke('engagement_deepseek_generate_comments', { request })
              : await platformApi.post('/api/llm/analyze', { task: 'engagement_comments', request })

            // 取消了、又发了新一轮、或者目标/原话已经变了：这批文本对不上当前意图，丢弃。
            if (!this.isCurrentGeneration(generationId, { revision, targetId })) return null

            for (const { accountId, text } of mapSlotsToAccounts(response.comments, bySlot)) {
              const draft = this.aiDrafts[accountId]
              // 账号在等待期间被取消勾选，或者用户锁住了这一条。
              if (!draft || draft.locked) continue
              // 等待期间用户自己改过这一条：以人工为准，模型结果丢弃。
              if ((draft.editRevision ?? 0) !== editBaseline.get(accountId)) {
                if (!progress.preserved.includes(accountId)) progress.preserved.push(accountId)
                continue
              }
              draft.text = text
              draft.edited = false
              draft.stale = false
              draft.error = null
              draft.revision = revision
              draft.source = {
                promptVersion: response.promptVersion,
                model: response.model,
                generatedAt: new Date().toISOString(),
              }
            }
            this.aiIntentSummary = response.intentSummary
            this.aiPromptVersion = response.promptVersion
            this.aiModel = response.model
            progress.done += group.length
          } catch (cause) {
            const message = typeof cause === 'string' ? cause : cause?.message ?? '生成失败'
            if (!this.isCurrentGeneration(generationId, { revision, targetId })) return null
            // 这一组失败不影响已经成功的组，也不自动重试（每次都要花钱）。
            progress.failed.push({ accountIds: group, message })
            for (const accountId of group) {
              const draft = this.aiDrafts[accountId]
              if (draft) draft.error = message
            }
          }
        }

        if (progress.failed.length) {
          this.aiError = `有 ${progress.failed.length} 组生成失败，可以手写补齐或单独重试`
        }
        return this.aiDrafts
      } finally {
        // 只有仍然属于自己的那一轮才收起忙碌状态，免得把新一轮的进度条关掉。
        if (generationId === this.aiGenerationId) this.aiBusy = false
      }
    },

    /**
     * 把逐账号最终文本交给 sidecar 建草稿批次。
     *
     * 来源逐条随行：哪条是模型写的、用的哪个提示词版本、生成之后有没有被手改。
     * 混着重写和手写的一批里，每条各说各的，不用最后一次的版本冒充全部。
     */
    async createDraftFromAiComments() {
      const comments = Object.entries(this.aiDrafts).map(([accountId, draft]) => ({
        accountId: Number(accountId),
        text: draft.text,
        source: {
          promptVersion: draft.source?.promptVersion ?? null,
          model: draft.source?.model ?? null,
          generatedAt: draft.source?.generatedAt ?? null,
          edited: Boolean(draft.edited),
        },
      }))
      return this.run(async () => {
        this.batch = await api.post('/api/interaction-batches', {
          targetId: this.target.id,
          action: 'comment',
          accountIds: comments.map((item) => item.accountId),
          comments,
        })
        return this.batch
      })
    },
    /** 目标不再是刚才那个了：上一个目标的草稿和 AI 文本一律不再适用。 */
    dropTargetDerivedState() {
      this.batch = null
      this.aiDrafts = {}
      this.aiIntentSummary = ''
      this.aiProgress = null
      this.revision += 1
    },
    /** 解析目标链接。可以是裸链接，也可以是平台的整段分享文案（后端负责提取）。 */
    async openContext(input) {
      return this.run(async () => {
        const context = input.contextId
          ? await api.get(`/api/engagement-contexts/${input.contextId}`)
          : await api.post('/api/engagement-contexts', input)
        this.engagementContext = context
        this.target = context.target
        this.dropTargetDerivedState()
        const pending = contextSubmission(context.contextId).load()
        if (pending) this.batch = await recoverContextSubmission(context.contextId, pending)
        return context
      })
    },
    async resolveTarget(url) {
      this.resolving = true
      this.error = null
      try {
        await this.ensureReady()
        if (this.engagementContext) {
          if (url !== this.engagementContext.url) throw new Error('链接已改变，请明确保存为新的人工上下文')
          const context = await api.post(`/api/engagement-contexts/${this.engagementContext.contextId}/resolve`, {expectedRevision:this.engagementContext.contextRevision})
          this.engagementContext = context
          this.target = context.target
        } else this.target = await api.post('/api/targets/resolve', { url })
        this.dropTargetDerivedState()
        // 新平台未必开放当前选中的动作。停在一个不可用的动作上，用户要到
        // 「生成确认单」被拒时才知道，那时他已经选完账号、写完内容了。
        const open = this.target?.actions ?? []
        if (open.length && !open.some((item) => item.value === this.action)) {
          this.action = open[0].value
        }
        return this.target
      } catch (error) {
        this.target = null
        // 失败时同样要清干净。旧确认单是给旧目标写的，留在屏幕上，用户很容易
        // 照着它把内容发到另一条内容下面——而这一次他明明想换目标。
        this.dropTargetDerivedState()
        this.error = error.message ?? '链接解析失败'
        return null
      } finally {
        this.resolving = false
      }
    },
    async createDraft(accountIds) {
      return this.run(async () => {
        this.batch = await api.post('/api/interaction-batches', {
          targetId: this.target.id,
          action: this.action,
          accountIds,
          commentTemplate: this.action === 'comment' ? this.commentTemplate : '',
        })
        return this.batch
      })
    },
    /** 一次用户提交，自动串起建单、校验与执行；全程共用 busy 防重复点击。 */
    async submit(accountIds) {
      if (this.busy || this.batch !== null || this.target === null) return null
      // 在第一次 await 前固定本次内容，避免等待期间的输入变化串进任务。
      const payload = {
        targetId: this.target.id,
        action: this.action,
        accountIds: [...accountIds],
        commentTemplate: this.action === 'comment' ? this.commentTemplate : '',
      }
      const contextAtClick = this.engagementContext ? JSON.parse(JSON.stringify(this.engagementContext)) : null
      const targetAtClick = JSON.parse(JSON.stringify(this.target))
      const usesAiDrafts = this.action === 'comment' && Object.keys(this.aiDrafts).length > 0
      const aiReady = this.aiReady
      if (usesAiDrafts) {
        delete payload.commentTemplate
        payload.comments = accountIds.map(accountId => {
          const draft = this.aiDrafts[accountId]
          return {
            accountId,
            text: draft?.text ?? '',
            source: {
              promptVersion: draft?.source?.promptVersion ?? null,
              model: draft?.source?.model ?? null,
              generatedAt: draft?.source?.generatedAt ?? null,
              edited: Boolean(draft?.edited),
            },
          }
        })
      }
      return this.run(async () => {
        if (usesAiDrafts && !aiReady) throw new Error('请先处理评论中的未完成项')
        let frozen = payload
        let pendingStore = null
        if (contextAtClick) {
          pendingStore = contextSubmission(contextAtClick.contextId)
          const pending = pendingStore.load()
          if (pending) {
            const old = await recoverContextSubmission(contextAtClick.contextId, pending)
            if (old) { this.batch = old; return old }
            frozen = pending.payload
          } else frozen = freezeContextPayload(contextAtClick, targetAtClick, payload)
          // Failure to durably record the id stops before batch creation.
          pendingStore.save({payload:frozen})
        }
        this.batch = await api.post('/api/interaction-batches', frozen)
        // Native linkage is already atomic. A UI storage failure retains the real batch ID.
        if (pendingStore) pendingStore.save({payload:frozen,batchId:this.batch.batchId})
        return this.startBatch(this.batch.batchId)
      })
    },
    /** 仅由一次提交内部调用；接口的 confirmed 状态由程序推进，不再要求用户确认。 */
    async startBatch(batchId, edits = {}) {
      if (this.batch.status === 'draft') {
        const changed = this.batch.action === 'comment'
          ? this.batch.items.filter(item => edits[item.taskId] !== undefined && edits[item.taskId] !== (item.commentText ?? ''))
          : []
        for (const item of changed) {
          this.batch = await api.post(`/api/interaction-batches/${batchId}/tasks/${item.taskId}/comment`, { text: edits[item.taskId] })
        }
        if (!this.batch.readyToConfirm) {
          throw new Error(this.batch.blockingReasons?.join('；') || '任务暂时无法执行，请检查账号和内容')
        }
        this.batch = await api.post(`/api/interaction-batches/${batchId}/confirm`)
      }
      if (this.batch.status !== 'confirmed') throw new Error('任务已提交，请在任务中心查看进度')
      this.batch = await api.post(`/api/interaction-batches/${batchId}/execute`)
      return this.batch
    },
    async setComment(taskId, text) {
      return this.run(async () => {
        this.batch = await api.post(
          `/api/interaction-batches/${this.batch.batchId}/tasks/${taskId}/comment`,
          { text },
        )
        return this.batch
      })
    },
    async refresh() {
      if (this.batch === null) return null
      return this.run(async () => {
        this.batch = await api.get(`/api/interaction-batches/${this.batch.batchId}`)
        return this.batch
      })
    },
    async confirm() {
      return this.run(async () => {
        this.batch = await api.post(`/api/interaction-batches/${this.batch.batchId}/confirm`)
        return this.batch
      })
    },
    async cancel() {
      return this.run(async () => {
        this.batch = await api.post(`/api/interaction-batches/${this.batch.batchId}/cancel`)
        return this.batch
      })
    },
    async execute(edits = {}) {
      if (this.busy || this.batch === null) return null
      const batchId = this.batch.batchId
      const submittedEdits = { ...edits }
      return this.run(() => this.startBatch(batchId, submittedEdits))
    },
  },
})
