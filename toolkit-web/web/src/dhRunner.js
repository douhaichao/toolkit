// 通用 ops 执行器：按服务端 /api/dh/plan 返回的顺序执行，把每步产物存进槽位，
// 后续步骤 input 里的 `$槽位名` 用真实直链替换。
//
// **这里不许出现「i2v 之后应该做什么」这类判断** —— 那是服务端 planner 的职责。
// 本文件只认识 op 名字与它对应的哪个 /api/proxy/* 端点；换生成路线时，服务端返回新的
// op，这里加一条 handler 即可，页面一行不用改。
//
// 遇到不认识的 op 必须**中止并提示升级**，不能静默跳过——跳过意味着用户花了钱却拿到
// 一个缺步骤的错误成片。
import { genSubmit, pollGen, tts, retalkSubmit, pollRetalk } from './proxyClient'
import { startCompose, composeStatus } from './dhClient'

export class UnsupportedOpError extends Error {
  constructor(op) {
    super(`当前版本还不支持「${op}」这一步，请刷新页面或升级到最新版本后重试`)
    this.op = op
  }
}

// 槽位引用**严格**匹配 `$标识符`（字母或下划线开头）。
//
// 不能用 startsWith('$') —— tts 的 input.text 就是用户原文，带货口播写「$9.9 抢到就是赚到」
// 会被当成槽位引用，取不到就抛错中止。而这时 i2v/t2v 底板往往已经生成并扣过费，
// 失败发生在浏览器本地、服务端退费逻辑够不着，用户白花钱还没拿到片子。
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

// 生成类（t2v / i2v）：提交 + 轮询，产出视频直链。
async function runGen(op, input, ctx) {
  await ctx.beforeSubmit(); ctx.assertExecution()
  const sub = await genSubmit({
    kind: op.op, model: op.model, input, parameters: op.parameters || {},
    note: op.title,
  }, { assertExecution: ctx.assertExecution })
  await ctx.onTaskRef(sub.task_id)
  ctx.assertExecution()
  let out
  try {
    out = await pollGen(sub.task_id, {
      assertExecution: ctx.assertExecution,
      onTick: (o) => ctx.onProgress(`${op.title}…（${statusText(o && o.task_status)}）`),
    })
  } catch (error) {
    error.billing_status ||= 'pending'
    throw error
  }
  if (String(out.task_status || '').toUpperCase() !== 'SUCCEEDED') {
    const unknown = out.task_status === 'UNKNOWN' || out.billing_status === 'pending'
    const error = new Error(out.message || (unknown ? '任务结果与费用待核实，请查看账单后再决定是否重新生成' : `${op.title}失败，请查看账单确认费用状态`))
    error.billing_status = out.billing_status
    error.task_status = out.task_status
    throw error
  }
  const final = out.final_cost ?? (op.op === 'wan3' ? null : out.cost)
  ctx.onCost(out.billing_status === 'pending' || final == null ? null : Number(final))
  const url = out.video_url || (out.image_urls && out.image_urls[0]) || ''
  if (!url) throw new Error(`${op.title}没有产出可用结果`)
  return url
}

function statusText(st) {
  return ({ PENDING: '排队中', RUNNING: '生成中' }[String(st || '').toUpperCase()]) || '生成中'
}

const HANDLERS = {
  t2v: runGen,
  i2v: runGen,
  wan3: runGen,

  async tts(op, input, ctx) {
    await ctx.beforeSubmit(); ctx.assertExecution()
    const r = await tts({ text: input.text, voice: input.voice, model: op.model }, { assertExecution: ctx.assertExecution })
    ctx.onCost(r.cost == null ? null : Number(r.cost))
    return r.audio_url
  },

  // 插图合成：服务端拿生成任务号自己查成片，对齐台词、生成卡片、云端渲染。
  // 不走 beforeSubmit/onTaskRef——那两个是给「提交到云厂商的付费生成」用的，刷新后会按生成任务去查；
  // 合成任务号单独交给 onComposeRef 持久化，刷新后按合成任务续查。
  async compose(op, input, ctx) {
    ctx.assertExecution()
    const started = await startCompose(input, { assertExecution: ctx.assertExecution })
    await ctx.onComposeRef?.(started.compose_id)
    ctx.assertExecution()
    const out = await pollCompose(started.compose_id, {
      assertExecution: ctx.assertExecution,
      onTick: st => ctx.onProgress(`${op.title}…（${st.stage_text || '处理中'}）`),
    })
    if (out.stage !== 'done' || !out.final_url) throw new ComposeError(out.error, started.compose_id)
    ctx.onCost(out.cost == null ? null : Number(out.cost))
    return out.final_url
  },

  async retalk(op, input, ctx) {
    // 配音真实时长要等这里才知道；显著超出报价时给页面一次拦截机会（费用大头在这一步）。
    if (ctx.beforeRetalk) {
      const ok = await ctx.beforeRetalk(input.audio_url, input.video_url)
      if (!ok) throw new AbortedError()
    }
    await ctx.beforeSubmit(); ctx.assertExecution()
    const sub = await retalkSubmit({
      video_url: input.video_url, audio_url: input.audio_url,
      video_extension: (op.parameters || {}).video_extension !== false,
    }, { assertExecution: ctx.assertExecution })
    await ctx.onTaskRef(sub.task_id)
    ctx.assertExecution()
    const out = await pollRetalk(sub.task_id, {
      assertExecution: ctx.assertExecution,
      onTick: () => ctx.onProgress('对口型合成中，请稍候…'),
    })
    if (String(out.task_status || '').toUpperCase() !== 'SUCCEEDED' || !out.video_url) {
      throw new Error(out.message || '对口型合成未返回有效结果，请查看账单确认费用状态')
    }
    ctx.onCost(out.billing_status === 'pending' || out.final_cost == null ? null : Number(out.final_cost))
    return out.video_url
  },
}

export class AbortedError extends Error {
  constructor() { super('已取消') }
}

// 插图合成失败：成片本身已经交付，只是插图没合进去。调用方据此「部分完成」，不能当整单失败。
export class ComposeError extends Error {
  constructor(message, composeId) {
    super(message || '插图合成失败')
    this.composeFailed = true
    this.composeId = composeId
  }
}

const COMPOSE_TERMINAL = new Set(['done', 'failed'])
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms))

// 轮询插图合成直到结束。查询抖动不算失败，连续失败才放弃（任务号保留着，之后还能再查）。
export async function pollCompose(id, { assertExecution = () => {}, onTick = () => {}, interval = 3000, maxErrors = 5 } = {}) {
  let errors = 0
  for (;;) {
    assertExecution()
    try {
      const status = await composeStatus(id, { assertExecution })
      assertExecution()
      errors = 0
      onTick(status)
      assertExecution()
      if (COMPOSE_TERMINAL.has(status.stage)) return status
    } catch (error) {
      assertExecution()
      if (++errors >= maxErrors) throw error
    }
    await sleep(interval)
  }
}

/**
 * 顺序执行 ops，返回 { slots, result }。
 * ctx: { onStep(op, i, total), onProgress(text), onTaskRef(id), onCost(v),
 *        beforeRetalk?(audioUrl, faceUrl) => Promise<boolean> }
 */
export async function runOps(ops, ctx = {}) {
  const startIndex = ctx.startIndex ?? 0
  if (!Number.isInteger(startIndex) || startIndex < 0 || startIndex > ops.length) throw new Error('任务步骤记录已变化，请核对原任务')
  const initialSlots = ctx.initialSlots || {}
  // 在第一笔配音/视频费用产生前检查完整计划，避免旧客户端执行一半才发现不兼容。
  const plannedSlots = Object.create(null)
  for (let index = 0; index < ops.length; index += 1) {
    const op = ops[index]
    if (!Object.prototype.hasOwnProperty.call(HANDLERS, op.op)) throw new UnsupportedOpError(op.op)
    if (index < startIndex) {
      if (!initialSlots[op.produces]) throw new Error('已完成步骤的产物缺失，请核对原任务')
      plannedSlots[op.produces] = initialSlots[op.produces]
      continue
    }
    // 复用实际解析规则，先确认嵌套引用只能依赖前序步骤；不改写冻结计划。
    resolve(op.input, plannedSlots)
    plannedSlots[op.produces] = true
    if (op.produces_task) plannedSlots[op.produces_task] = true
  }
  const c = {
    beforeSubmit: async () => {}, assertExecution: () => {}, onStepResult: () => {}, onStep: () => {}, onProgress: () => {}, onTaskRef: () => {}, onCost: () => {},
    ...ctx,
  }
  const slots = Object.assign(Object.create(null), initialSlots)
  for (let i = startIndex; i < ops.length; i += 1) {
    const op = ops[i]
    const handler = HANDLERS[op.op]
    if (!handler) throw new UnsupportedOpError(op.op)
    await c.onStep(op, i, ops.length)
    c.onProgress(`${op.title}…`)
    // produces_task：这一步的云端任务号也作为产物交给后续步骤（插图合成凭它在服务端定位成片）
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
