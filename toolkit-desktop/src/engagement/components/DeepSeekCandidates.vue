<script setup>
import { t as uiText } from '../../i18n/index.js'

/**
 * 逐账号 AI 评论工作台。
 *
 * 这里展示的每一条都是**某个账号最终会发出去的正文**，不是候选池：
 * 一个账号一条，可以逐条改、锁住不被覆盖、单独重写。
 * 生成本身不会发布任何内容，点击「立即执行」后才提交。
 */
import { computed } from 'vue'
import { Lock, LockOpen, RefreshCw, Sparkles, TriangleAlert, XCircle } from '../../icons/index.js'
import { RouterLink } from 'vue-router'

import { useAccountsStore } from '../stores/accounts.js'
import { useInteractionStore } from '../stores/interaction.js'
import { DUPLICATE } from '../stores/aiComments.js'

const MAX_CHARS = 200

const store = useInteractionStore()
const accounts = useAccountsStore()

const rows = computed(() =>
  accounts.selectedIds.map((accountId) => ({
    accountId,
    name:
      accounts.accounts.find((item) => item.id === accountId)?.displayName ??
      uiText("账号 {p0}", { p0: accountId }),
    draft: store.aiDrafts[accountId] ?? null,
  })),
)

const canGenerate = computed(
  () => store.hasTarget && store.intent.userText.trim().length > 0 && rows.value.length > 0,
)

/** 每个账号身上的重复/相似提示，说清楚是跟谁像。 */
const overlapNotes = computed(() => {
  const notes = {}
  const nameOf = (accountId) =>
    rows.value.find((row) => row.accountId === accountId)?.name ?? uiText("账号 {p0}", { p0: accountId })
  for (const overlap of store.aiOverlaps) {
    for (const accountId of overlap.accountIds) {
      const others = overlap.accountIds.filter((id) => id !== accountId).map(nameOf)
      const text =
        overlap.kind === DUPLICATE
          ? uiText("与 {p0} 内容重复", { p0: others.join('、') })
          : uiText("与 {p0} 高度相似（{p1}%）", { p0: others.join('、'), p1: Math.round(overlap.score * 100) })
      notes[accountId] = notes[accountId] ? `${notes[accountId]}；${text}` : text
    }
  }
  return notes
})

function lengthTone(draft) {
  const length = [...(draft?.text ?? '')].length
  if (length === 0) return 'muted'
  return length > MAX_CHARS ? 'danger' : 'ok'
}

/** 生成期间被用户自己改掉、因此没有被这一轮结果覆盖的账号。 */
const preservedNames = computed(() =>
  (store.aiProgress?.preserved ?? []).map(
    (accountId) => rows.value.find((row) => row.accountId === accountId)?.name ?? uiText("账号 {p0}", { p0: accountId }),
  ),
)

function generateAll() {
  return store.generateDrafts()
}

function regenerateOne(accountId) {
  return store.generateDrafts({ only: [accountId] })
}
</script>

<template>
  <section class="ai-comments">
    <header class="ai-comments__head">
      <el-button :loading="store.aiBusy" :disabled="!canGenerate" @click="generateAll">
        <Sparkles :size="20" :stroke-width="1.33" aria-hidden="true" />
        <span>{{ $t("为所选") }} {{ rows.length }} {{ $t("个账号生成评论") }}</span>
      </el-button>
      <el-button v-if="store.aiBusy" size="small" @click="store.cancelGeneration()">{{ $t("停止") }}</el-button>
      <span class="ai-comments__hint">
        {{ $t("DeepSeek-V4-Flash · 每个账号一条不同的评论 · 生成不会发布") }}
      </span>
    </header>

    <p v-if="!store.intent.userText.trim()" class="ai-comments__hint">
      {{ $t("先在上面写下你想表达的内容，AI 会按你的原话为每个账号各写一条。") }}
    </p>

    <p v-if="store.aiError" role="alert" class="ai-comments__error">
      {{ $t(store.aiError) }}
      <RouterLink to="/engagement/settings">{{ $t("前往设置") }}</RouterLink>
    </p>

    <p v-if="store.aiProgress && store.aiBusy" class="ai-comments__hint">
      {{ $t("正在生成") }} {{ store.aiProgress.done }} / {{ store.aiProgress.total }} {{ $t("条…") }}
    </p>

    <div v-if="store.aiIntentSummary" class="ai-comments__intent">
      <strong>{{ $t("整理后的核心意思") }}</strong>
      <p>{{ store.aiIntentSummary }}</p>
      <span class="ai-comments__hint">{{ $t("仅供你核对，不会作为评论发布。") }}</span>
    </div>

    <p v-if="preservedNames.length && !store.aiBusy" class="ai-comments__hint">
      {{ $t("生成期间你改过") }} {{ preservedNames.join('、') }}{{ $t("，已保留你写的版本，没有被这一轮结果覆盖。") }}
    </p>

    <p v-if="store.aiHasStaleDrafts" class="ai-comments__warn">
      <TriangleAlert :size="20" :stroke-width="1.33" aria-hidden="true" />
      {{ $t("目标或你的原话有改动，下面") }} {{ store.aiPendingReviewAccounts.length }} {{ $t("条按旧原话写的草稿要先处理：重新生成，或者你看过之后确认还能用。") }}
      <el-button size="small" text :disabled="store.aiBusy" @click="store.acknowledgeDrafts()">
        {{ $t("我已逐条看过，保留这些草稿") }}
      </el-button>
    </p>

    <ul v-if="rows.length" class="ai-comments__list">
      <li v-for="row in rows" :key="row.accountId" class="ai-comments__item">
        <div class="ai-comments__item-head">
          <strong>{{ row.name }}</strong>
          <span
            v-if="row.draft"
            class="ai-comments__count"
            :class="`is-${lengthTone(row.draft)}`"
          >
            {{ [...(row.draft.text ?? '')].length }} / {{ MAX_CHARS }}
          </span>
          <span class="ai-comments__item-actions">
            <el-button
              size="small"
              text
              :disabled="store.aiBusy"
              @click="store.toggleLock(row.accountId)"
            >
              <component
                :is="row.draft?.locked ? Lock : LockOpen"
                :size="20"
                :stroke-width="1.33"
                aria-hidden="true"
              />
              <span>{{ row.draft?.locked ? $t("已锁定") : $t("锁定") }}</span>
            </el-button>
            <el-button
              size="small"
              text
              :disabled="store.aiBusy || row.draft?.locked"
              @click="regenerateOne(row.accountId)"
            >
              <RefreshCw :size="20" :stroke-width="1.33" aria-hidden="true" />
              <span>{{ $t("重写这条") }}</span>
            </el-button>
          </span>
        </div>

        <el-input
          :model-value="row.draft?.text ?? ''"
          type="textarea"
          :rows="3"
          :maxlength="MAX_CHARS"
          show-word-limit
          :placeholder="$t(&quot;{p0} 将要发布的评论&quot;, { p0: row.name })"
          :aria-label="$t(&quot;{p0} 的评论内容&quot;, { p0: row.name })"
          @update:model-value="store.editDraft(row.accountId, $event)"
        />

        <p v-if="row.draft?.error" class="ai-comments__error">
          <XCircle :size="20" :stroke-width="1.33" aria-hidden="true" />
          {{ $t(row.draft.error) }}
        </p>
        <p v-else-if="overlapNotes[row.accountId]" class="ai-comments__warn">
          <TriangleAlert :size="20" :stroke-width="1.33" aria-hidden="true" />
          {{ $t(overlapNotes[row.accountId]) }}{{ $t("——改一改或重写后才能执行") }}
        </p>
        <p v-else-if="row.draft?.stale" class="ai-comments__warn">
          <TriangleAlert :size="20" :stroke-width="1.33" aria-hidden="true" />
          {{ $t("待核对：这条是按改动前的原话写的") }}
        </p>
        <p v-else-if="row.draft?.edited" class="ai-comments__hint">{{ $t("已手动修改，重新生成不会覆盖它") }}</p>
      </li>
    </ul>

    <p v-if="store.aiFlaggedAccounts.size" class="ai-comments__warn">
      <TriangleAlert :size="20" :stroke-width="1.33" aria-hidden="true" />
      {{ $t("有") }} {{ store.aiFlaggedAccounts.size }} {{ $t("个账号的评论重复或高度相似，处理完才能执行。") }}
    </p>
  </section>
</template>

<style scoped>
.ai-comments { display: grid; gap: var(--space-md); }
.ai-comments__head { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-sm); }
.ai-comments__hint { margin: 0; font-size: var(--font-meta); color: var(--color-text-tertiary); }
.ai-comments__error { display: flex; align-items: center; gap: 4px; margin: 0; font-size: var(--font-meta); color: var(--color-error-normal); }
.ai-comments__warn { display: flex; align-items: center; gap: 4px; margin: 0; font-size: var(--font-meta); color: var(--color-warning-normal); }
.ai-comments__intent { padding: var(--space-md); border-radius: var(--radius-m); background: var(--color-info-bg); }
.ai-comments__intent strong { font-size: var(--font-meta); color: var(--color-text-primary); }
.ai-comments__intent p { margin: 4px 0; color: var(--color-text-secondary); }
.ai-comments__list { display: grid; gap: var(--space-md); margin: 0; padding: 0; list-style: none; }
.ai-comments__item { display: grid; gap: var(--space-xs); padding: var(--space-md); border: 1px solid var(--primitive-gray-3, #e5e7eb); border-radius: var(--radius-m); }
.ai-comments__item-head { display: flex; align-items: center; gap: var(--space-sm); }
.ai-comments__item-actions { margin-left: auto; display: flex; gap: 4px; }
.ai-comments__count { font-size: var(--font-meta); font-variant-numeric: tabular-nums; }
.ai-comments__count.is-muted { color: var(--color-text-tertiary); }
.ai-comments__count.is-ok { color: var(--color-text-secondary); }
.ai-comments__count.is-danger { color: var(--color-error-normal); }
</style>
