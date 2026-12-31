// 通用 ops 执行器 —— 与网页端 dhRunner.js 同协议。
//
// 按服务端 /api/dh/plan 返回的顺序执行，把每步产物存进槽位，后续步骤 input 里的
// `$槽位名` 用真实直链替换。
//
// **这里不许出现「i2v 之后应该做什么」这类判断** —— 那是服务端 planner 的职责。
// 本文件只认识 op 名字与它对应的哪个 /api/proxy/* 调用；换生成路线时服务端返回新的 op，
// 这里加一条 handler 即可，页面一行不用改。
//
// 遇到不认识的 op 必须**中止并提示升级**：静默跳过意味着用户花了钱却拿到一个缺步骤的错误成片。
import { proxySubmit, proxyPoll, proxyTts } from './proxyGen'
import { submitWan3, pollWan3 } from './wan3Direct'
import { synthesize as directTts } from './localTts'
import { startCompose, composeStatus } from './dhClient'

export class UnsupportedOpError extends Error {
  constructor(op) {
    super(`当前版本还不支持「${op}」这一步，请升级到最新版本后重试`)
    this.op = op
  }
}

// 槽位引用**严格**匹配 `$标识符`（字母或下划线开头）。
//
// 不能用 startsWith('$') —— tts 的 input.text 就是用户原文，带货口播写「$9.9 抢到就是赚到」
// 会被当成槽位引用，取不到就抛错中止。而这时 i2v/t2v 底板往往已经生成并扣过费，
// 失败发生在客户端本地、服务端退费逻辑够不着，用户白花钱还没拿到片子。
// planner 目前产出的引用只有 $face_url / $audio_url，收紧到标识符不影响编排。
const SLOT_REF = /^\$[A-Za-z_][A-Za-z0-9_]*$/

function resolve(input, slots) {
  if (typeof input === 'string' && SLOT_REF.test(input)) {
    const name = input.slice(1)
    if (!Object.prototype.hasOwnProperty.call(slots, name) || !slots[name]) {
      throw new Error(`上一步没有产出 ${input}，无法继续合成`)
    }
    return slots[name]
  }
  if (Array.isArray(input)) return input.map(value => resolve(value, slots))
  if (input && typeof input === 'object') {
    return Object.fromEntries(Object.entries(input).map(([key, value]) => [key, resolve(value, slots)]))
  }
  return input
}

async function runGen(op, input, ctx) {
  await ctx.beforeSubmit(); ctx.assertExecution()
  if (ctx.mode === 'byok') {
    if (op.op !== 'wan3') throw new UnsupportedOpError(op.op)
    const taskId = await submitWan3({ ...ctx.credentials, input, parameters: op.parameters })
    await ctx.onTaskRef(taskId)
    const result = await pollWan3({ ...ctx.credentials, taskId, onProgress: ctx.onProgress, assertExecution: ctx.assertExecution })
    return result.video_url
  }
  let sub
  try {
    sub = await proxySubmit(op.op, {
      model: op.model, input, parameters: op.parameters || {}, note: op.title,
      onProgress: () => ctx.onProgress(`${op.title}…`),
    })
  } catch (error) { throw classifySubmitError(error) }
  if (!sub?.task_id) throw Object.assign(Error('提交未返回任务编号，结果与费用待核对，请勿重复提交'), { billing_status: 'pending' })
  await ctx.onTaskRef(sub.task_id)
  ctx.assertExecution()
  let r
  try { r = await proxyPoll(sub.task_id, { onProgress: () => ctx.onProgress(`${op.title}…`), assertExecution: ctx.assertExecution }) }
  catch (error) { if (['FAILED', 'CANCELED'].includes(error.task_status)) error.terminal = true; else error.billing_status ||= 'pending'; throw error }
  const final = r.final_cost
  ctx.onCost(r.billing_status === 'pending' || final == null ? null : Number(final))
  const url = r.video_url || (r.image_urls || [])[0] || ''
  if (!url) throw new Error(`${op.title}没有产出可用结果`)
  return url
}

const HANDLERS = {
  wan3: runGen,

  async compose(op, input, ctx) {
    ctx.assertExecution()
    await ctx.beforeCompose()
    ctx.assertExecution()
    const started = await startCompose(input)
    if (!started?.compose_id) throw new Error('插图合成未返回任务编号，请核对原任务，不要重复提交')
    await ctx.onComposeRef(started.compose_id)
    ctx.assertExecution()
    const out = await pollCompose(started.compose_id, { assertExecution: ctx.assertExecution,
      onTick: status => ctx.onProgress(`${op.title}…（${status.stage_text || '处理中'}）`) })
    // Alignment may already be billed even when rendering fails and is refunded.
    await ctx.onComposeCost(out)
    if (out.stage !== 'done' || !out.final_url) throw new ComposeError(out.error, started.compose_id)
    return out.final_url
  },

  async tts(op, input, ctx) {
    await ctx.beforeSubmit(); ctx.assertExecution()
    if (ctx.mode === 'byok') {
      const result = await directTts({ apiKey: ctx.credentials?.apiKey, text: input.text, voice: input.voice, model: op.model, onProgress: ctx.onProgress })
      return result.url
    }
    let r
    try { r = await proxyTts({ text: input.text, voice: input.voice, model: op.model }) }
    catch (error) { throw classifySubmitError(error) }
    ctx.onCost(r.cost == null ? null : Number(r.cost))
    return r.audio_url
  },

}

export class ComposeError extends Error {
  constructor(message, composeId) {
    super(message || '插图合成失败')
    this.composeFailed = true
    this.composeId = composeId
  }
}

export async function pollCompose(id, { assertExecution = () => {}, onTick = () => {}, interval = 3000, maxErrors = 5 } = {}) {
  let errors = 0
  for (;;) {
    assertExecution()
    try {
      const status = await composeStatus(id)
      assertExecution()
      errors = 0
      onTick(status)
      if (['done', 'failed'].includes(status.stage)) return status
    } catch (error) { if (++errors >= maxErrors) throw error }
    await new Promise(resolve => setTimeout(resolve, interval))
  }
}

function classifySubmitError(error) {
  if (error.status >= 400 && error.status < 500 && error.status !== 408) error.rejected = true
  else error.billing_status ||= 'pending'
  return error
}

/**
 * 顺序执行 ops，返回 { slots, result }。
 * ctx: { onProgress(text), onTaskRef(id), beforeSubmit(), assertExecution() }
 */
export async function runOps(ops, ctx = {}) {
  const startIndex = ctx.startIndex ?? 0
  if (!Number.isInteger(startIndex) || startIndex < 0 || startIndex > ops.length) throw Error('任务步骤记录已变化，请核对原任务')
  // 在第一笔配音/视频费用产生前检查完整计划，避免旧客户端执行一半才发现不兼容。
  const plannedSlots = Object.create(null)
  for (let index = 0; index < ops.length; index++) {
    const op = ops[index]
    if (ctx.mode === 'byok' && !['wan3', 'tts', 'compose'].includes(op.op)) throw new UnsupportedOpError(op.op)
    if (!Object.prototype.hasOwnProperty.call(HANDLERS, op.op)) throw new UnsupportedOpError(op.op)
    // 复用实际解析规则，先确认嵌套引用只能依赖前序步骤；不改写冻结计划。
    if (index < startIndex) {
      if (!ctx.initialSlots?.[op.produces]) throw Error('已完成步骤的产物缺失，请核对原任务')
      plannedSlots[op.produces] = ctx.initialSlots[op.produces]
    } else {
      resolve(op.input, plannedSlots)
      plannedSlots[op.produces] = true
    }
    if (op.produces_task) plannedSlots[op.produces_task] = ctx.initialSlots?.[op.produces_task] || true
  }
  const c = { onStep: () => {}, beforeSubmit: async () => {},
    beforeCompose: ctx.beforeSubmit || (async () => {}), onComposeRef: ctx.onTaskRef || (async () => {}),
    onComposeCost: status => c.onCost(status.cost == null ? null : Number(status.cost)),
    assertExecution: () => {}, onStepResult: () => {}, onProgress: () => {}, onTaskRef: () => {}, onCost: () => {}, ...ctx }
  const slots = Object.assign(Object.create(null), ctx.initialSlots || {})
  for (let i = startIndex; i < ops.length; i += 1) {
    const op = ops[i]
    const handler = HANDLERS[op.op]
    if (!handler) throw new UnsupportedOpError(op.op)
    await c.onStep(op, i, ops.length)
    c.onProgress(`${op.title}…`)
    let taskRef = ''
    const stepCtx = { ...c, onTaskRef: async id => { taskRef = id; await c.onTaskRef(id) } }
    slots[op.produces] = await handler(op, resolve(op.input, slots), stepCtx)
    const extra = op.produces_task ? { [op.produces_task]: taskRef } : {}
    Object.assign(slots, extra)
    await c.onStepResult(op, i, slots[op.produces], extra)
    c.assertExecution()
  }
  return { slots, result: slots.final_url || slots.result_url || '', raw: slots.result_url || '' }
}
