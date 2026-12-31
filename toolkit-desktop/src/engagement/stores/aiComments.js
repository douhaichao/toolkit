/**
 * 逐账号 AI 评论的纯逻辑：槽位映射、分组、重复与相似检查。
 *
 * 单独放在这里有两个原因：
 * 1. 这些判断决定「哪条评论发到哪个账号」和「什么算重复」，错了会直接发错内容，
 *    必须能脱离 Vue 组件单独测；
 * 2. 槽位是匿名的——模型只看到 s1/s2，账号 ID 与昵称留在本地，不出这台机器。
 */

/** 与 Rust 侧 MAX_SLOTS_PER_REQUEST 保持一致。改这里也要改 deepseek.rs。 */
export const MAX_SLOTS_PER_REQUEST = 10

/** 完全重复：标准化后一模一样。 */
export const DUPLICATE = 'duplicate'
/** 高度相似：不同字但几乎是同一句话。 */
export const SIMILAR = 'similar'

/**
 * 相似度阈值。0.86 是按「只换标点或几个同义词」这类样例定的：
 * 真正换了说法和结构的两条通常落在 0.6 以下，改几个词的落在 0.9 以上。
 * 调这个值必须同时更新 docs/acceptance/ai-comments/quality-cases.md 里的样例。
 */
export const SIMILARITY_THRESHOLD = 0.86

/**
 * 给这批账号分配匿名槽位。
 *
 * 槽位按账号 ID 排序后稳定生成，保证同一批账号每次拿到同一个槽位——
 * 否则重新生成时旧草稿会和新槽位串位。
 */
export function slotMapFor(accountIds) {
  const ordered = [...new Set(accountIds)].sort((a, b) => a - b)
  const byAccount = new Map()
  const bySlot = new Map()
  ordered.forEach((accountId, index) => {
    const slotId = `s${index + 1}`
    byAccount.set(accountId, slotId)
    bySlot.set(slotId, accountId)
  })
  return { byAccount, bySlot }
}

/** 账号多于单次上限时分组。每组都会带上完整原话，不是只带上一组的摘要。 */
export function groupForGeneration(accountIds, size = MAX_SLOTS_PER_REQUEST) {
  const ordered = [...new Set(accountIds)].sort((a, b) => a - b)
  const groups = []
  for (let index = 0; index < ordered.length; index += size) {
    groups.push(ordered.slice(index, index + size))
  }
  return groups
}

/**
 * 标准化文本用于比较：去掉空白和标点、统一大小写。
 *
 * 目的只有一个——让「就多了个句号」这种改动不算真的不同。
 */
export function normalizeForCompare(text) {
  return (text ?? '')
    .toLowerCase()
    .replace(/\s+/g, '')
    // 中英文标点一起去掉；\p{P} 覆盖不到全角符号里的一部分，所以额外列出常见的。
    .replace(/[\p{P}\p{S}]/gu, '')
    .replace(/[，。！？；：、"'（）《》【】…—～]/g, '')
}

/** 字符二元组集合，用于 Dice 相似度。单字文本退化成它自己。 */
function bigrams(text) {
  if (text.length <= 1) return new Set(text ? [text] : [])
  const set = new Set()
  for (let index = 0; index < text.length - 1; index += 1) {
    set.add(text.slice(index, index + 2))
  }
  return set
}

/**
 * Dice 系数：2×交集 / 两集合大小之和，落在 0–1。
 *
 * 选它是因为可解释——「两条评论有多少比例的相邻字对是一样的」，
 * 出问题时能拿具体样例说清楚为什么判成了相似。
 */
export function similarity(left, right) {
  const a = normalizeForCompare(left)
  const b = normalizeForCompare(right)
  if (!a && !b) return 1
  if (!a || !b) return 0
  if (a === b) return 1
  const first = bigrams(a)
  const second = bigrams(b)
  let shared = 0
  for (const gram of first) if (second.has(gram)) shared += 1
  return (2 * shared) / (first.size + second.size)
}

/**
 * 找出这一批草稿里的重复与高度相似。
 *
 * 入参是 `[{ accountId, text }]`，返回 `[{ kind, accountIds, score }]`。
 * 完全重复会把所有相同的账号归到一组；高度相似按账号**对**报出来，
 * 这样界面能明确说是哪两个账号像，而不是笼统地说「有重复」。
 */
export function findOverlaps(drafts, threshold = SIMILARITY_THRESHOLD) {
  const usable = drafts.filter((draft) => (draft.text ?? '').trim().length > 0)

  const byNormalized = new Map()
  for (const draft of usable) {
    const key = normalizeForCompare(draft.text)
    if (!key) continue
    if (!byNormalized.has(key)) byNormalized.set(key, [])
    byNormalized.get(key).push(draft.accountId)
  }

  const overlaps = []
  const duplicated = new Set()
  for (const accountIds of byNormalized.values()) {
    if (accountIds.length < 2) continue
    overlaps.push({ kind: DUPLICATE, accountIds: [...accountIds], score: 1 })
    for (const accountId of accountIds) duplicated.add(accountId)
  }

  for (let i = 0; i < usable.length; i += 1) {
    for (let j = i + 1; j < usable.length; j += 1) {
      const left = usable[i]
      const right = usable[j]
      // 已经算作完全重复的账号对不再重复报一次「相似」。
      if (duplicated.has(left.accountId) && duplicated.has(right.accountId)) {
        if (normalizeForCompare(left.text) === normalizeForCompare(right.text)) continue
      }
      const score = similarity(left.text, right.text)
      if (score >= 1) continue
      if (score >= threshold) {
        overlaps.push({
          kind: SIMILAR,
          accountIds: [left.accountId, right.accountId],
          score: Number(score.toFixed(3)),
        })
      }
    }
  }
  return overlaps
}

/** 参与重复/相似的账号集合，界面据此拦住确认。 */
export function accountsInOverlaps(overlaps) {
  const flagged = new Set()
  for (const overlap of overlaps) {
    for (const accountId of overlap.accountIds) flagged.add(accountId)
  }
  return flagged
}

/**
 * 把模型返回的槽位结果映射回账号。
 *
 * Rust 已经保证了槽位与请求一一对应，这里再核一次归属：任何对不上的槽位
 * 都直接丢弃并报错，绝不顺位补给别的账号。
 */
export function mapSlotsToAccounts(comments, bySlot) {
  const applied = []
  for (const comment of comments ?? []) {
    const accountId = bySlot.get(comment.slotId)
    if (accountId === undefined) {
      throw new Error('生成结果与账号对不上，请重新生成')
    }
    applied.push({ accountId, text: comment.text })
  }
  return applied
}
