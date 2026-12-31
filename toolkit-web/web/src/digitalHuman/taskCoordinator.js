const TERMINAL_PHASES = new Set(['done', 'failed', 'cancelled', 'unknown'])
const REPLACEABLE_PHASES = new Set(['done', 'failed', 'cancelled'])
// composing：人物成片已交付，正在合成插图（add-dh-insert-compose）。它不是付费生成的轮询，刷新后按合成任务续查。
const KNOWN_PHASES = new Set(['idle', 'submitting', 'polling', 'composing', ...TERMINAL_PHASES])

const clone = value => value == null ? value : structuredClone(value)
const objectValue = value => {
  try { return typeof value === 'string' ? JSON.parse(value) || {} : value || {} }
  catch (_) { return {} }
}
export const safeDigitalHumanResultUrl = record => {
  try {
    const url = new URL(objectValue(record?.outputs).video)
    return ['https:', 'http:'].includes(url.protocol) && !url.username && !url.password ? url.href : ''
  } catch (_) { return '' }
}
export const canRecoverDigitalHumanHistory = record => !!record?.task_ref && record?.kind === 'synth'
  && (['running', 'submitting', 'polling', 'unknown', 'pending'].includes(record.status)
    || (record.status === 'success' && objectValue(record.outputs).billing_status === 'pending'))
const taskStorageKey = owner => `tk_dh_wan3_web_v1_${encodeURIComponent(owner)}`
const ownerIdentity = owner => {
  const split = String(owner || '').lastIndexOf('|')
  return split < 0
    ? { apiOrigin: '', userId: '' }
    : { apiOrigin: owner.slice(0, split), userId: owner.slice(split + 1) }
}
const blankRow = (owner, operationId) => ({
  operationId,
  owner,
  phase: 'idle',
  taskId: '',
  historyId: 0,
  cost: 0,
  billingPending: false,
  result: '',
  raw: '',
  composeId: 0,
  composeError: '',
  error: '',
  stage: '',
  referenceBillingPending: false,
  videoCostRecorded: false,
  next: 0,
  slots: {},
  at: Date.now(),
})
const publicSnapshot = row => row ? clone({
  operationId: row.operationId || '',
  phase: row.phase,
  taskId: row.taskId || '',
  historyId: Number(row.historyId) || 0,
  cost: Number(row.cost) || 0,
  billingPending: !!row.billingPending,
  result: row.result || '',
  raw: row.raw || '',
  composeId: Number(row.composeId) || 0,
  composeError: row.composeError || '',
  error: row.error || '',
  stage: row.stage || '',
  next: Number(row.next) || 0,
  confirmedTotal: Number(row.frozenPlan?.estimate?.total) || 0,
  remainingSteps: (row.frozenPlan?.ops || []).slice(Number(row.next) || 0).map(op => op.title || op.op),
}) : null

const productionExecute = async (...args) => (await import('../dhRunner.js')).runOps(...args)
const productionPoll = async (...args) => (await import('../proxyClient.js')).pollGen(...args)
const productionPollCompose = async (...args) => (await import('../dhRunner.js')).pollCompose(...args)
const productionCreateHistory = async (...args) => (await import('../genHistory.js')).createGenHistory(...args)
const productionUpdateHistory = async (...args) => (await import('../genHistory.js')).updateGenHistory(...args)
const productionListHistory = async (...args) => (await import('../genHistory.js')).listGenHistory(...args)

export function createDigitalHumanTaskCoordinator(deps = {}) {
  const storage = deps.storage
  const execute = deps.execute || productionExecute
  const poll = deps.poll || productionPoll
  const pollCompose = deps.pollCompose || productionPollCompose
  const createHistory = deps.createHistory || productionCreateHistory
  const updateHistory = deps.updateHistory || productionUpdateHistory
  const fetchHistory = deps.listHistory || productionListHistory
  const lock = deps.lock || (async (_key, work) => work())
  const randomId = deps.randomId || (() => crypto.randomUUID())
  const listeners = new Map()
  const rows = new Map()
  const active = new Map()
  const historyFlushes = new Map()

  const notify = (owner, row) => {
    const snapshot = publicSnapshot(row)
    listeners.get(owner)?.forEach(listener => listener(clone(snapshot)))
  }

  const read = (owner, fresh = false) => {
    if (!fresh && rows.has(owner)) return rows.get(owner)
    if (fresh) rows.delete(owner)
    let row = null
    try {
      const raw = storage?.getItem(taskStorageKey(owner))
      row = raw ? JSON.parse(raw) : null
      if (row && (row.owner && row.owner !== owner)) row = null
      if (row && (!KNOWN_PHASES.has(row.phase) || typeof row.cost !== 'number')) {
        row = { ...blankRow(owner, row.operationId || ''), phase: 'unknown', billingPending: true, error: '任务记录损坏，请保留记录并联系客服核对账单' }
      }
    } catch (_) {
      row = { ...blankRow(owner, ''), phase: 'unknown', billingPending: true, error: '任务记录损坏，请保留记录并联系客服核对账单' }
    }
    if (row) rows.set(owner, row)
    return row
  }

  const persist = (owner, row, { newTask = false } = {}) => {
    const previousRaw = storage?.getItem(taskStorageKey(owner))
    const previous = previousRaw ? JSON.parse(previousRaw) : null
    if (previous && previous.operationId !== row.operationId
      && (!newTask || !REPLACEABLE_PHASES.has(previous.phase) || (previous.phase === 'done' && previous.billingPending))) {
      throw Error('原任务检查点已变化，请查询当前任务，不会覆盖或重新收费')
    }
    const raw = JSON.stringify(row)
    try {
      storage?.setItem(taskStorageKey(owner), raw)
      if (storage && storage.getItem(taskStorageKey(owner)) !== raw) {
        throw Error('无法保存任务检查点，已停止尚未提交的步骤')
      }
    } catch (error) {
      // Callbacks mutate the live row. Restore the last durable paid boundary before
      // catch paths classify the error, or a failed terminal write could erase its ID.
      if (previous?.operationId === row.operationId) {
        for (const key of Object.keys(row)) delete row[key]
        Object.assign(row, previous)
        rows.set(owner, row)
      }
      throw error
    }
    rows.set(owner, row)
    notify(owner, row)
  }

  const setTransient = (owner, row, patch) => {
    Object.assign(row, patch)
    rows.set(owner, row)
    notify(owner, row)
  }

  const expectedIdentity = (owner, token) => ({ ...ownerIdentity(owner), token: String(token || '') })
  const assertIdentity = expected => {
    if (!deps.identity) return
    const current = deps.identity() || {}
    if (String(current.apiOrigin || '') !== expected.apiOrigin
      || String(current.userId || '') !== expected.userId
      || String(current.token || '') !== expected.token) {
      throw Error('登录状态已变化，已停止后续收费步骤，请回原账号核对任务')
    }
  }
  const requestOptions = expected => ({ assertExecution: () => assertIdentity(expected) })

  const pendingSettlements = row => {
    const queue = Array.isArray(row.pendingHistorySettlements) ? row.pendingHistorySettlements : []
    if (row.pendingHistoryPatch && row.historyId) {
      const previous = queue.find(item => item.historyId === row.historyId)
      const patch = { ...previous?.patch, ...row.pendingHistoryPatch }
      const entry = { historyId: row.historyId, revision: (previous?.revision || 0) + 1, patch }
      if (previous) queue.splice(queue.indexOf(previous), 1, entry)
      else queue.push(entry)
      delete row.pendingHistoryPatch
    }
    if (queue.length) row.pendingHistorySettlements = queue
    else delete row.pendingHistorySettlements
    return queue
  }

  const queueHistoryPatch = (owner, row, patch, historyId = row.historyId) => {
    if (!historyId) return false
    const queue = pendingSettlements(row)
    const previous = queue.find(item => item.historyId === historyId)
    const entry = { historyId, revision: (previous?.revision || 0) + 1, patch: { ...previous?.patch, ...clone(patch) } }
    if (previous) queue.splice(queue.indexOf(previous), 1, entry)
    else queue.push(entry)
    row.pendingHistorySettlements = queue
    persist(owner, row)
    return true
  }

  const flushHistory = (owner, row, expected, requestsBound = false) => {
    // Serialize PATCHes for an owner. A task_ref response may arrive after a newer
    // terminal patch was queued; remove only the exact revision that was sent.
    const work = (historyFlushes.get(owner) || Promise.resolve()).then(async () => {
      let releaseRequests
      try {
        releaseRequests = requestsBound ? null : await deps.bindRequests?.(expected)
        for (const settlement of clone(pendingSettlements(row))) {
          try {
            assertIdentity(expected)
            await updateHistory(settlement.historyId, settlement.patch, requestOptions(expected))
            assertIdentity(expected)
            const queue = pendingSettlements(row)
            const index = queue.findIndex(item => item.historyId === settlement.historyId && item.revision === settlement.revision)
            if (index >= 0) queue.splice(index, 1)
            if (!queue.length) delete row.pendingHistorySettlements
            persist(owner, row)
          } catch (_) { /* Keep this settlement; other rows and task recovery remain independent. */ }
        }
        return !pendingSettlements(row).length
      } catch (_) { return false }
      finally { releaseRequests?.() }
    })
    historyFlushes.set(owner, work)
    void work.then(() => { if (historyFlushes.get(owner) === work) historyFlushes.delete(owner) })
    return work
  }

  const settleHistory = async (owner, row, expected, status, extra = {}, requestsBound = false) => {
    const patch = { status, ...extra }
    try {
      if (!queueHistoryPatch(owner, row, patch)) return
    } catch (_) {
      if (!row.historyId) return
      const releaseRequests = requestsBound ? null : await deps.bindRequests?.(expected)
      try {
        assertIdentity(expected)
        await updateHistory(row.historyId, patch, requestOptions(expected))
        assertIdentity(expected)
      } catch (_) { /* Storage and history are both best effort after paid work is already stopped. */ }
      finally { releaseRequests?.() }
      return
    }
    await flushHistory(owner, row, expected, requestsBound)
  }

  const historySuccessPatch = row => ({
    ...(!row.billingPending ? { cost: row.cost } : {}),
    outputs: {
      video: row.result,
      ...(row.raw && row.raw !== row.result ? { raw_video: row.raw } : {}),
      ...(row.composeId ? { compose_id: row.composeId } : {}),
      ...(row.composeError ? { compose_error: row.composeError } : {}),
      billing_status: row.billingPending ? 'pending' : 'settled',
      final_cost: row.billingPending ? null : row.cost,
      ...(row.referenceCost != null ? { reference_cost: row.referenceCost, reference_billing_pending: !!row.referenceBillingPending } : {}),
    },
  })

  // 插图合成失败 = 部分完成：人物成片照常交付，只记下插图没合进去的原因
  const finishWithoutCompose = (row, message) => {
    row.result = row.raw || row.result
    row.composeError = message || '插图合成失败'
    finishOutput(row)
  }

  const classifyFailure = (row, error) => {
    if (error?.composeFailed && (row.raw || row.result)) {
      finishWithoutCompose(row, error.message)
      return row.phase
    }
    if (row.phase === 'idle' && row.next > 0 && row.next < row.frozenPlan?.ops?.length) {
      row.error = error?.message || '已停止后续步骤，请核对已发生费用后确认继续'
      row.stage = ''
      return row.phase
    }
    if (row.taskId) return classifyQueryFailure(row, error)
    const statusCode = error?.response?.status || error?.status
    const definiteRejection = statusCode >= 400 && statusCode < 500 && ![408, 409].includes(statusCode)
    const definiteTaskFailure = ['FAILED', 'CANCELED'].includes(String(error?.task_status || '').toUpperCase())
    const unknown = (!definiteRejection && !definiteTaskFailure && ['submitting', 'polling'].includes(row.phase))
      || error?.task_status === 'UNKNOWN' || error?.billing_status === 'pending'
    row.phase = unknown ? 'unknown' : 'failed'
    row.billingPending ||= unknown
    row.error = error?.message || (unknown ? '任务结果待核实，请勿重复提交' : '合成失败')
    row.stage = ''
    return row.phase
  }

  const classifyQueryFailure = (row, error) => {
    const definiteTaskFailure = ['FAILED', 'CANCELED'].includes(String(error?.task_status || '').toUpperCase())
    row.phase = definiteTaskFailure ? 'failed' : 'unknown'
    row.billingPending ||= !definiteTaskFailure
    row.error = error?.message || (definiteTaskFailure ? '原任务已失败' : '原任务结果或费用待核实，不会重新提交')
    row.stage = ''
    return row.phase
  }

  const runLocked = (owner, expected, action) => {
    if (active.has(owner)) return active.get(owner)
    const work = Promise.resolve().then(() => lock(taskStorageKey(owner), async () => {
      const releaseRequests = await deps.bindRequests?.(expected)
      try {
        assertIdentity(expected)
        return await action()
      } finally { releaseRequests?.() }
    }))
    active.set(owner, work)
    const finish = () => {
      if (active.get(owner) === work) {
        active.delete(owner)
        const current = rows.get(owner)
        if (current) notify(owner, current)
      }
    }
    void work.then(finish, finish)
    return work
  }

  const finishOutput = row => {
    row.phase = row.billingPending ? (row.taskId ? 'polling' : 'unknown') : 'done'
    row.error = row.billingPending ? '成片已生成，费用待核实，请查询原任务确认结算' : ''
    row.stage = ''
  }

  const recoverCompose = async (owner, row, expected) => {
    try {
      assertIdentity(expected)
      setTransient(owner, row, { stage: '正在查询插图合成…' })
      const out = await pollCompose(row.composeId, {
        ...requestOptions(expected),
        onTick: st => { assertIdentity(expected); setTransient(owner, row, { stage: `合成插图…（${st.stage_text || '处理中'}）` }) },
      })
      assertIdentity(expected)
      if (out.stage === 'done' && out.final_url) {
        row.result = out.final_url
        row.slots ||= {}
        row.slots.final_url = out.final_url
        row.next = row.frozenPlan?.ops?.length ?? row.next
        if (Number.isFinite(Number(out.cost))) row.cost = Math.round((row.cost + Number(out.cost)) * 100) / 100
        row.composeError = ''
        finishOutput(row)
      } else finishWithoutCompose(row, out.error)
    } catch (error) {
      // 查不到不等于失败：任务号保留着，页面上还能再查；先把人物成片交付出去
      finishWithoutCompose(row, error?.message || '暂时查不到插图合成结果，可稍后在结果页重试')
    }
    persist(owner, row)
    await settleHistory(owner, row, expected, row.billingPending ? 'unknown' : 'success', historySuccessPatch(row), true)
    return publicSnapshot(row)
  }

  const recoverRow = async (owner, row, expected) => {
    if (!row?.taskId || (REPLACEABLE_PHASES.has(row.phase) && !(row.phase === 'done' && row.billingPending))) return publicSnapshot(row)
    try {
      assertIdentity(expected)
      row.phase = 'polling'
      persist(owner, row)
      setTransient(owner, row, { stage: '正在查询原任务…' })
      const output = await poll(row.taskId, { ...requestOptions(expected), onTick: () => assertIdentity(expected) })
      assertIdentity(expected)
      const taskStatus = String(output?.task_status || '').toUpperCase()
      if (taskStatus === 'SUCCEEDED' && output.video_url) {
        const pending = output.billing_status === 'pending' || output.final_cost == null || !Number.isFinite(Number(output.final_cost))
        row.result = output.video_url
        row.referenceCost ??= row.cost
        row.billingPending = !!row.referenceBillingPending || pending
        if (!row.videoCostRecorded && !pending) {
          row.cost = Math.round((row.cost + Number(output.final_cost)) * 100) / 100
          row.videoCostRecorded = true
        }
        finishOutput(row)
        persist(owner, row)
        await settleHistory(owner, row, expected, row.billingPending ? 'unknown' : 'success', historySuccessPatch(row), true)
      } else {
        row.phase = ['FAILED', 'CANCELED'].includes(taskStatus) ? 'failed' : 'unknown'
        row.billingPending ||= row.phase === 'unknown' || output?.billing_status === 'pending'
        row.error = output?.message || '原任务结果或费用待核实，不会重新提交'
        row.stage = ''
        persist(owner, row)
        await settleHistory(owner, row, expected, row.phase, { error: row.error }, true)
      }
    } catch (error) {
      classifyQueryFailure(row, error)
      try { persist(owner, row) } catch (_) { /* Keep the last durable paid checkpoint. */ }
      await settleHistory(owner, row, expected, row.phase, { error: row.error }, true)
    }
    return publicSnapshot(row)
  }

  const bootstrap = async owner => {
    if (!owner) return null
    if (active.has(owner)) return active.get(owner)
    if (!read(owner, true)) return null
    const expected = expectedIdentity(owner, deps.identity?.()?.token)
    return runLocked(owner, expected, async () => {
      const row = read(owner, true)
      if (!row) return null
      await flushHistory(owner, row, expected, true)
      notify(owner, row)
      if (row.phase === 'submitting' && !row.taskId) {
        row.phase = 'unknown'
        row.billingPending = true
        row.error = '未收到云端任务编号，请联系客服核对账单；不会自动再次生成。'
        persist(owner, row)
        await settleHistory(owner, row, expected, 'unknown', { error: row.error }, true)
      }
      if (row.phase === 'composing' && row.composeId) return recoverCompose(owner, row, expected)
      if ((row.phase === 'polling' || (row.phase === 'done' && row.billingPending)) && row.taskId) return recoverRow(owner, row, expected)
      return publicSnapshot(row)
    })
  }

  const executeRow = async (owner, row, expected, newTask = false) => {
    assertIdentity(expected)
    persist(owner, row, { newTask })
    try {
        const confirmedInput = row.frozenInput
        const confirmedPlan = row.frozenPlan
        if (newTask) {
          let historyId = 0
          try {
            historyId = await createHistory({
              kind: 'synth',
              title: '数字人合成',
              status: 'running',
              inputs: {
                chars: confirmedInput?.script?.length || 0,
                steps: (confirmedPlan?.ops || []).map(op => op.op),
                generation_mode: confirmedInput?.generation_mode,
                resolution: confirmedInput?.resolution,
                duration: confirmedInput?.duration,
              },
            }, requestOptions(expected)) || 0
          } catch (_) { /* History creation is best effort; the durable task journal remains authoritative. */ }
          if (historyId) {
            row.historyId = historyId
            persist(owner, row)
          }
        }

          let pendingOp = ''
          const output = await execute(confirmedPlan.ops, {
            startIndex: row.next,
            initialSlots: clone(row.slots),
            assertExecution: () => assertIdentity(expected),
            onStep: (op, index) => { assertIdentity(expected); pendingOp = op.op; row.next = index },
            onProgress: stage => setTransient(owner, row, { stage }),
            beforeSubmit: () => {
              assertIdentity(expected)
              row.phase = 'submitting'
              row.taskId = ''
              persist(owner, row)
            },
            onTaskRef: taskId => {
              row.taskId = taskId
              row.phase = 'polling'
              row.referenceCost = row.cost
              persist(owner, row)
              if (queueHistoryPatch(owner, row, { task_ref: taskId, outputs: { reference_cost: row.referenceCost, reference_billing_pending: !!row.referenceBillingPending } })) void flushHistory(owner, row, expected, true)
              assertIdentity(expected)
            },
            onStepResult: (op, index, url, extra = {}) => {
              row.slots ||= {}
              row.slots[op.produces] = url
              Object.assign(row.slots, extra)
              row.next = index + 1
              const more = index + 1 < (confirmedPlan?.ops?.length || 0)
              if (op.produces === 'result_url') {
                // 人物成片是付费交付物：后面还有插图合成也先交付，合成失败不影响它
                row.result = url
                row.raw = url
                if (more && !row.billingPending) { row.phase = 'idle'; row.taskId = '' } else finishOutput(row)
              } else if (op.produces === 'final_url') {
                row.result = url
                row.composeError = ''
                finishOutput(row)
              } else { row.phase = 'idle'; row.taskId = '' }
              persist(owner, row)
              assertIdentity(expected)
            },
            onComposeRef: composeId => {
              row.composeId = composeId
              row.phase = 'composing'
              row.taskId = ''
              persist(owner, row)
              assertIdentity(expected)
            },
            onCost: amount => {
              if (amount == null || !Number.isFinite(Number(amount))) {
                row.billingPending = true
                if (pendingOp === 'tts') row.referenceBillingPending = true
              } else {
                row.cost = Math.round((row.cost + Number(amount)) * 100) / 100
                if (pendingOp === 'wan3') row.videoCostRecorded = true
              }
              persist(owner, row)
            },
          })
          assertIdentity(expected)
          row.result = output?.result || row.result
          finishOutput(row)
          persist(owner, row)
          await settleHistory(owner, row, expected, row.billingPending ? 'unknown' : 'success', historySuccessPatch(row), true)
        } catch (error) {
          classifyFailure(row, error)
          try { persist(owner, row) } catch (_) { /* Preserve the earlier paid-boundary checkpoint. */ }
          if (error?.composeFailed && row.result) {
            await settleHistory(owner, row, expected, row.billingPending ? 'unknown' : 'success', historySuccessPatch(row), true)
          } else {
            await settleHistory(owner, row, expected, row.phase, { error: row.error }, true)
          }
        }
        return publicSnapshot(row)
  }

  const start = ({ owner, token, frozenInput, frozenPlan }) => {
    if (!owner) return Promise.reject(Error('缺少任务所属账号'))
    const expected = expectedIdentity(owner, token)
    const row = { ...blankRow(owner, randomId()), frozenInput: clone(frozenInput), frozenPlan: clone(frozenPlan) }
    return runLocked(owner, expected, async () => {
      const previous = read(owner, true)
      if (previous) row.pendingHistorySettlements = clone(pendingSettlements(previous))
      return executeRow(owner, row, expected, true)
    })
  }

  const recover = owner => {
    const expected = expectedIdentity(owner, deps.identity?.()?.token)
    return runLocked(owner, expected, () => recoverRow(owner, read(owner, true), expected))
  }

  const continueIdle = async ({ owner, token, operationId, next }) => {
    if (!owner || active.has(owner)) throw Error('原任务状态已变化，请刷新核对')
    const expected = expectedIdentity(owner, token)
    return runLocked(owner, expected, async () => {
      const row = read(owner, true)
      const ops = row?.frozenPlan?.ops
      if (!row || row.owner !== owner || row.operationId !== operationId || row.phase !== 'idle' || row.taskId
        || !Number.isInteger(next) || row.next !== next || !Array.isArray(ops) || next < 0 || next >= ops.length
        || ops.slice(0, next).some(op => !op.produces || !row.slots?.[op.produces])) {
        throw Error('原任务状态或步骤产物已变化，请保留记录并核对，不会重新收费')
      }
      row.error = ''
      return executeRow(owner, row, expected)
    })
  }

  const listHistory = async ({ owner, token, offset = 0, limit = 20 }) => {
    const expected = expectedIdentity(owner, token)
    const releaseRequests = await deps.bindRequests?.(expected)
    try {
      assertIdentity(expected)
      const result = await fetchHistory({ kind: 'synth', offset: Math.max(0, Number(offset) || 0), limit: Math.min(100, Math.max(1, Number(limit) || 20)) }, requestOptions(expected))
      assertIdentity(expected)
      return clone(result)
    } finally { releaseRequests?.() }
  }

  const recoverHistory = ({ owner, token, historyId, offset = 0 }) => {
    if (active.has(owner)) return Promise.reject(Error('正在处理当前任务，请稍后查询历史记录'))
    const expected = expectedIdentity(owner, token)
    return runLocked(owner, expected, async () => {
      let row = read(owner, true)
      if (row) await flushHistory(owner, row, expected, true)
      assertIdentity(expected)
      const fresh = await fetchHistory({ kind: 'synth', limit: 100, offset: Math.max(0, Number(offset) || 0) }, requestOptions(expected))
      assertIdentity(expected)
      const record = fresh?.rows?.find(item => Number(item.id) === Number(historyId) && item.kind === 'synth')
      if (!record?.task_ref) throw Error('没有可查询的原任务编号，请保留记录并人工核对')
      if (!canRecoverDigitalHumanHistory(record)) return clone(record)
      if (row?.historyId === record.id && row.taskId === record.task_ref) {
        await recoverRow(owner, row, expected)
        return publicSnapshot(row)
      }
      let patch
      try {
        const output = await poll(record.task_ref, { ...requestOptions(expected), onTick: () => assertIdentity(expected) })
        assertIdentity(expected)
        const status = String(output?.task_status || '').toUpperCase()
        if (status === 'SUCCEEDED' && safeDigitalHumanResultUrl({ outputs: { video: output.video_url } })) {
          const previousOutputs = objectValue(record.outputs), inputs = objectValue(record.inputs)
          const hasReferenceCost = previousOutputs.reference_cost != null && Number.isFinite(Number(previousOutputs.reference_cost))
          const noReferenceStep = Array.isArray(inputs.steps) && inputs.steps.length > 0 && !inputs.steps.includes('tts')
          const pending = output.billing_status === 'pending' || output.final_cost == null || !Number.isFinite(Number(output.final_cost))
            || previousOutputs.reference_billing_pending === true || (!hasReferenceCost && !noReferenceStep)
          const cost = Math.round(((hasReferenceCost ? Number(previousOutputs.reference_cost) : 0) + Number(output.final_cost || 0)) * 100) / 100
          patch = { status: pending ? 'unknown' : 'success', error: pending ? '成片已生成，费用待核实' : '',
            ...(!pending ? { cost } : {}), outputs: { ...previousOutputs, video: output.video_url, billing_status: pending ? 'pending' : 'settled', final_cost: pending ? null : cost } }
        } else {
          patch = { status: ['FAILED', 'CANCELED'].includes(status) ? 'failed' : 'unknown', error: output?.message || '原任务结果待核实，不会重新提交' }
        }
      } catch (error) {
        patch = { status: ['FAILED', 'CANCELED'].includes(String(error?.task_status || '').toUpperCase()) ? 'failed' : 'unknown', error: error?.message || '原任务结果待核实，不会重新提交' }
      }
      // Historical reconciliation shares the durable owner queue without replacing
      // the current task or exposing a paid execution path.
      row ||= { ...blankRow(owner, randomId()), phase: 'done' }
      queueHistoryPatch(owner, row, patch, Number(record.id))
      await flushHistory(owner, row, expected, true)
      return { ...clone(record), ...patch }
    })
  }

  const cancelIdle = async (owner, operationId) => {
    if (active.has(owner)) throw Error('原任务状态已变化，请刷新核对')
    const currentIdentity = deps.identity?.() || {}
    const expected = expectedIdentity(owner, currentIdentity.token)
    return lock(taskStorageKey(owner), async () => {
      const releaseRequests = await deps.bindRequests?.(expected)
      try {
        assertIdentity(expected)
        const row = read(owner, true)
        if (!row || row.operationId !== operationId || row.phase !== 'idle') {
          throw Error('原任务状态已变化，请刷新核对')
        }
        row.phase = 'cancelled'
        row.stage = ''
        row.error = '用户停止剩余步骤'
        persist(owner, row)
        await settleHistory(owner, row, expected, 'cancelled', { cost: row.cost, error: row.error }, true)
        return publicSnapshot(row)
      } finally {
        releaseRequests?.()
      }
    })
  }

  const subscribe = (owner, listener) => {
    if (!listeners.has(owner)) listeners.set(owner, new Set())
    listeners.get(owner).add(listener)
    const row = read(owner)
    if (row) listener(publicSnapshot(row))
    return () => {
      const ownerListeners = listeners.get(owner)
      ownerListeners?.delete(listener)
      if (!ownerListeners?.size) listeners.delete(owner)
    }
  }

  // 结果页「调整插图 / 重试合成」拿到新成片后写回当前任务，刷新后看到的还是最新那条
  const setComposedResult = async (owner, { composeId, finalUrl, cost = 0 }) => {
    const expected = expectedIdentity(owner, deps.identity?.()?.token)
    return lock(taskStorageKey(owner), async () => {
      assertIdentity(expected)
      const row = read(owner, true)
      if (!row || Number(row.composeId) !== Number(composeId) || !['done', 'unknown'].includes(row.phase)) {
        throw Error('原任务已变化，请刷新后再看')
      }
      row.result = finalUrl
      row.composeError = ''
      if (Number.isFinite(Number(cost)) && Number(cost) > 0) row.cost = Math.round((row.cost + Number(cost)) * 100) / 100
      persist(owner, row)
      await settleHistory(owner, row, expected, row.billingPending ? 'unknown' : 'success', historySuccessPatch(row))
      return publicSnapshot(row)
    })
  }

  const snapshot = owner => publicSnapshot(read(owner))
  const hasActive = owner => active.has(owner)

  return { bootstrap, start, recover, continueIdle, cancelIdle, listHistory, recoverHistory, subscribe, snapshot, hasActive, setComposedResult }
}

const browserStorage = {
  getItem: key => globalThis.localStorage?.getItem(key) ?? null,
  setItem: (key, value) => globalThis.localStorage?.setItem(key, value),
  removeItem: key => globalThis.localStorage?.removeItem(key),
}

const browserLock = async (key, work) => {
  if (!globalThis.navigator?.locks?.request) {
    throw Error('当前浏览器不支持安全生成锁，请使用最新版浏览器并通过 HTTPS 访问')
  }
  return navigator.locks.request(key, { ifAvailable: true }, lockHandle => {
    if (!lockHandle) throw Error('另一个页面正在处理数字人任务，请先核对原任务')
    return work()
  })
}

let applicationOwner = ''
let applicationToken = ''
export const setDigitalHumanApplicationOwner = (owner, token) => {
  applicationOwner = String(owner || '')
  applicationToken = String(token || '')
}
const productionIdentity = () => ({
  apiOrigin: globalThis.location?.origin || '',
  userId: applicationToken && applicationToken === globalThis.localStorage?.getItem('tk')
    && ownerIdentity(applicationOwner).apiOrigin === globalThis.location?.origin
    ? ownerIdentity(applicationOwner).userId : '',
  token: globalThis.localStorage?.getItem('tk') || '',
})
export const digitalHumanTasks = createDigitalHumanTaskCoordinator({
  storage: browserStorage,
  lock: browserLock,
  identity: productionIdentity,
})
