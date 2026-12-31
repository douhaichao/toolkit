import { loadDirectTask, saveDirectTask, readWan3Credentials } from '../wan3Direct'
import { confirmedDigitalHumanIdentity } from './identity.js'

const clone = value => value == null ? value : JSON.parse(JSON.stringify(value))
const pendingVideoSettlement = (row, mode) => mode === 'official' && row?.taskId && row.billingPending && !row.videoCostRecorded
const terminal = (row, mode) => ['done', 'failed', 'cancelled'].includes(row?.phase)
  && !(row.phase === 'done' && pendingVideoSettlement(row, mode))
  && !row.composeBillingPending
const settlementMessage = '成片已生成，费用待核实，请继续查询原任务'
// Keep the existing DEV journal and Web Lock names, including the original CYOK namespace.
const journalOwner = (owner, mode) => mode === 'official' ? `${owner}|official` : owner
const namespace = (owner, mode) => `${owner}|${mode}`

export function createDesktopDigitalHumanTaskCoordinator(deps = {}) {
  const storage = deps.storage || { getItem: key => localStorage.getItem(key), setItem: (key, value) => localStorage.setItem(key, value) }
  const execute = deps.execute || (async (ops, hooks) => { const { runOps } = await import('../dhRunner'); hooks.assertExecution(); return runOps(ops, hooks) })
  const poll = deps.poll || (async (id, hooks) => { const { proxyPoll } = await import('../proxyGen'); hooks.assertExecution(); return proxyPoll(id, hooks) })
  const pollDirect = deps.pollDirect || (async hooks => { const { pollWan3 } = await import('../wan3Direct'); hooks.assertExecution(); return pollWan3(hooks) })
  const pollCompose = deps.pollCompose || (async (id, hooks) => { const { pollCompose } = await import('../dhRunner'); hooks.assertExecution(); return pollCompose(id, hooks) })
  const recompose = deps.recompose || (async (id, items, assertCurrent) => { const { recompose } = await import('../dhClient'); assertCurrent(); return recompose(id, items) })
  const updateHistory = deps.updateHistory || (async (id, patch, assertCurrent) => { const client = await import('../dhClient'); assertCurrent(); return client.updateDigitalHumanHistory(id, patch) })
  const createHistory = deps.createHistory || (async (input, assertCurrent) => { const client = await import('../dhClient'); assertCurrent(); return client.createDigitalHumanHistory(input) })
  const readCredentials = deps.readCredentials || readWan3Credentials
  const identity = deps.identity || confirmedDigitalHumanIdentity
  const lock = deps.lock || ((key, action) => globalThis.navigator?.locks?.request
    ? navigator.locks.request(key, { mode: 'exclusive', ifAvailable: true }, handle => {
      if (!handle) throw Error('另一窗口正在确认或执行数字人任务，请勿重复提交')
      return action()
    }) : action())
  const active = new Map(), rows = new Map(), listeners = new Map(), epochs = new Map(), activityListeners = new Set()
  const assertOwner = (owner, mode) => {
    if (!['official', 'byok'].includes(mode)) throw Error('无效的计费模式')
    const current = identity()
    if (!current?.confirmed || !current.token || !owner || !owner.split('|').at(-1)) throw Error('正在确认账号身份，请稍后重试')
    if (owner !== current.owner) throw Error('账号已变化，请回原账号核对任务')
  }
  const session = (owner, mode, token = identity()?.token) => {
    assertOwner(owner, mode)
    const epoch = epochs.get(owner) || 0
    return () => {
      assertOwner(owner, mode)
      if (token !== identity().token || epoch !== (epochs.get(owner) || 0)) throw Error('账号或登录状态已变化，已停止后续步骤')
    }
  }
  const read = (owner, mode) => {
    const key = namespace(owner, mode)
    if (active.has(key) && rows.has(key)) return rows.get(key)
    const row = loadDirectTask(journalOwner(owner, mode), storage)
    if (row?.mode && row.mode !== mode) throw Error('任务计费模式不匹配，请保留原记录')
    return row
  }
  const snapshot = (owner, mode) => {
    try { assertOwner(owner, mode) } catch (_) { return null }
    const row = read(owner, mode)
    return row ? { ...clone(row), active: active.has(namespace(owner, mode)) } : null
  }
  const notify = (owner, mode) => {
    let value
    try { value = snapshot(owner, mode) } catch (_) { return }
    for (const listener of listeners.get(namespace(owner, mode)) || []) {
      try { listener(clone(value)) } catch (_) { /* A view cannot interrupt durable execution. */ }
    }
  }
  const activity = () => { for (const listener of activityListeners) { try { listener() } catch (_) {} } }
  const persist = (owner, mode, row, create = false) => {
    saveDirectTask(journalOwner(owner, mode), row, storage, { create })
    rows.set(namespace(owner, mode), row)
    notify(owner, mode)
  }
  const runLocked = (owner, mode, action) => {
    const key = namespace(owner, mode)
    if (active.has(key)) return active.get(key)
    // Defer until the active entry is installed, so bootstrap always joins this work.
    const work = Promise.resolve().then(() => lock(`tk-dh:${journalOwner(owner, mode)}`, action))
    active.set(key, work); activity(); notify(owner, mode)
    const finish = () => {
      if (active.get(key) !== work) return
      active.delete(key); rows.delete(key); activity(); notify(owner, mode)
    }
    void work.then(finish, finish)
    return work
  }
  const pendingSettlements = row => {
    const queue = Array.isArray(row.pendingHistorySettlements) ? row.pendingHistorySettlements : []
    if (row.pendingHistoryPatch && row.historyId) {
      const current = queue.find(item => item.historyId === row.historyId)
      if (current) current.patch = { ...current.patch, ...row.pendingHistoryPatch }
      else queue.push({ historyId: row.historyId, patch: clone(row.pendingHistoryPatch) })
      delete row.pendingHistoryPatch
    }
    if (queue.length) row.pendingHistorySettlements = queue
    else delete row.pendingHistorySettlements
    return queue
  }
  const history = async (owner, mode, row, assertCurrent, status) => {
    if (mode !== 'official') return
    const queue = pendingSettlements(row)
    if (status && row.historyId) {
      const patch = { status, task_ref: row.taskId || '', error: row.error || '' }
      if (status === 'success' || (status === 'unknown' && row.result)) {
        if (status === 'success' && !row.billingPending && row.hasSettledCost) patch.cost = row.settledCost
        patch.outputs = { video: row.result,
          ...(row.composeId || row.ops?.some(op => op.op === 'compose') ? { raw_video: row.raw || '', compose_id: row.composeId || 0, compose_error: row.composeError || '' } : {}),
          billing_status: row.billingPending ? 'pending' : 'settled', final_cost: row.billingPending ? null : row.settledCost }
      } else if (row.phase === 'cancelled' && !row.billingPending) patch.cost = row.settledCost || 0
      const current = queue.find(item => item.historyId === row.historyId)
      if (current) current.patch = { ...current.patch, ...patch }
      else queue.push({ historyId: row.historyId, patch })
      row.pendingHistorySettlements = queue
      persist(owner, mode, row)
    }
    for (const settlement of [...queue]) {
      try {
        assertCurrent()
        await updateHistory(settlement.historyId, clone(settlement.patch), assertCurrent)
        assertCurrent()
        const index = queue.indexOf(settlement)
        if (index >= 0) queue.splice(index, 1)
        if (!queue.length) delete row.pendingHistorySettlements
        persist(owner, mode, row)
      } catch (_) { /* Retain only this failed settlement; later rows and retries remain independent. */ }
    }
  }
  const credentialsFor = async (row, assertCurrent, supplied) => {
    assertCurrent()
    const credentials = supplied || await readCredentials()
    assertCurrent()
    if (credentials.keyFingerprint !== row.keyFingerprint || credentials.workspaceFingerprint !== row.workspaceFingerprint) throw Error('请恢复原北京业务空间和原 Key，再查询原任务')
    return credentials
  }
  const recordComposeCost = (row, mode, status) => {
    if (!row.composeCostRecorded) {
      const known = value => value != null && Number.isFinite(Number(value)) && Number(value) >= 0
      const total = Number(status.cost), render = Number(status.render_cost)
      row.composeBillingPending = !known(status.cost) || !known(status.render_cost) || total < render
        || (row.recomposePending && !known(row.composeAlignmentCost))
      if (!row.composeBillingPending) {
        const alignment = Math.round((total - render) * 100) / 100
        // Cached alignment is charged once. An ingest failure can defer its first charge until retry.
        const amount = row.recomposePending ? render + Math.max(0, alignment - row.composeAlignmentCost) : total
        row.settledCost = Math.round(((row.settledCost || 0) + Number(amount)) * 100) / 100
        row.composeAlignmentCost = Math.max(row.composeAlignmentCost || 0, alignment)
        row.hasSettledCost = true; row.composeCostRecorded = true
      }
    }
    row.billingPending = mode === 'byok' || !!row.ttsBillingPending || !row.videoCostRecorded || !!row.composeBillingPending
  }
  const failure = async (owner, mode, row, error, assertCurrent, querying = false) => {
    if (row.raw && (error.composeFailed || row.composeBillingPending || ['composing', 'compose_submitting'].includes(row.phase))) {
      row.result = row.result || row.raw
      row.composeError = error.message || '插图合成结果待查询'
      row.error = row.composeError; row.stage = ''
      row.phase = error.composeFailed && !row.composeBillingPending ? 'done' : (row.composeId ? 'composing' : 'compose_submitting')
      try { persist(owner, mode, row) } catch (_) { /* Keep the original paid movie checkpoint. */ }
      await history(owner, mode, row, assertCurrent, row.phase === 'done' ? 'success' : 'unknown')
      return
    }
    const authoritative = error.terminal || ['FAILED', 'CANCELED'].includes(error.task_status)
    if (error.settlementPending && pendingVideoSettlement(row, mode)) row.phase = 'polling'
    else if (authoritative || (!querying && !row.taskId && error.rejected && row.phase === 'submitting')) row.phase = 'failed'
    else if (querying || ['submitting', 'polling', 'done'].includes(row.phase)) { row.phase = 'unknown'; row.billingPending = true }
    row.error = error.message || '原任务结果与费用待核对'; row.stage = ''
    try { persist(owner, mode, row) } catch (_) { /* Never repeat the earlier paid checkpoint. */ }
    await history(owner, mode, row, assertCurrent, row.phase === 'failed' ? 'failed' : 'unknown')
  }
  const executeRow = async (owner, mode, row, assertCurrent, supplied, create = false, historyInput) => {
    assertCurrent()
    const credentials = mode === 'byok' ? await credentialsFor(row, assertCurrent, supplied) : undefined
    persist(owner, mode, row, create) // Fail closed before any paid request.
    try {
      if (create && mode === 'official' && historyInput && !row.historyId) {
        try { assertCurrent(); row.historyId = await createHistory(historyInput, assertCurrent) || 0 }
        catch (_) { /* History is best effort; the durable checkpoint remains authoritative. */ }
        persist(owner, mode, row)
      }
      assertCurrent()
      const output = await execute(row.ops, {
        mode, credentials, startIndex: row.next, initialSlots: row.slots, assertExecution: assertCurrent,
        onProgress: stage => { row.stage = stage; notify(owner, mode) },
        onStep: async (_op, index) => { assertCurrent(); row.next = index; row.phase = 'idle'; row.taskId = ''; persist(owner, mode, row) },
        beforeCompose: async () => {
          assertCurrent(); row.phase = 'compose_submitting'; row.composeId = 0; row.composeCostRecorded = false
          row.composeBillingPending = true; row.billingPending = true
          persist(owner, mode, row)
        },
        onComposeRef: async composeId => {
          row.composeId = composeId; row.phase = 'composing'; row.taskId = ''
          persist(owner, mode, row); assertCurrent()
        },
        onComposeCost: status => { recordComposeCost(row, mode, status); persist(owner, mode, row) },
        beforeSubmit: async () => {
          assertCurrent()
          if (mode === 'byok') await credentialsFor(row, assertCurrent)
          assertCurrent(); row.phase = 'submitting'; row.taskId = ''; persist(owner, mode, row)
        },
        onTaskRef: async taskId => { row.taskId = taskId; row.phase = 'polling'; persist(owner, mode, row); assertCurrent() },
        onCost: amount => {
          const video = row.ops[row.next]?.op === 'wan3'
          const compose = row.ops[row.next]?.op === 'compose'
          if (compose) recordComposeCost(row, mode, { cost: amount })
          else if (amount == null || !Number.isFinite(Number(amount))) { row.billingPending = true; if (!video) row.ttsBillingPending = true }
          else if (!video || !row.videoCostRecorded) {
            row.settledCost = Math.round(((row.settledCost || 0) + Number(amount)) * 100) / 100; row.hasSettledCost = true
            if (video) row.videoCostRecorded = true
          }
          if (mode === 'official' && video && amount != null && Number.isFinite(Number(amount))) row.billingPending = !!row.ttsBillingPending
          persist(owner, mode, row)
        },
        onStepResult: async (op, index, url, extra = {}) => {
          Object.assign(row.slots, extra)
          if (op.produces === 'result_url') row.raw = url
          if (op.op === 'wan3' && pendingVideoSettlement(row, mode)) {
            row.slots[op.produces] = url; row.result = op.produces === 'result_url' ? url : ''; row.phase = 'polling'
            persist(owner, mode, row); assertCurrent()
            // Preserve this paid boundary: an unsettled result cannot authorize the next op.
            throw Object.assign(Error(settlementMessage), { settlementPending: true })
          }
          row.slots[op.produces] = url; row.next = index + 1
          const final = ['result_url', 'final_url'].includes(op.produces)
          row.phase = row.next < row.ops.length ? 'idle' : (final ? (row.composeBillingPending ? 'composing' : 'done') : 'idle')
          if (final) row.result = url
          if (op.produces === 'final_url') row.composeError = ''
          if (row.phase === 'idle') row.taskId = ''
          persist(owner, mode, row); assertCurrent()
        },
      })
      assertCurrent(); row.result = output.result; row.raw = output.raw || row.raw; row.stage = ''
      const pending = pendingVideoSettlement(row, mode)
      row.phase = pending ? 'polling' : (row.composeBillingPending ? 'composing' : 'done')
      row.error = pending ? settlementMessage : (row.composeBillingPending ? '插图成片已生成，费用待核实，请继续查询原任务' : '')
      persist(owner, mode, row); await history(owner, mode, row, assertCurrent, pending || row.composeBillingPending ? 'unknown' : 'success')
    } catch (error) { await failure(owner, mode, row, error, assertCurrent) }
    return snapshot(owner, mode)
  }
  const start = ({ owner, mode, token, ops, credentials, confirmedTotal, historyId, historyInput }) => {
    const assertCurrent = session(owner, mode, token)
    return runLocked(owner, mode, async () => {
      assertCurrent()
      const previous = loadDirectTask(journalOwner(owner, mode), storage)
      if (previous && !terminal(previous, mode)) throw Error('本机已有更新的任务记录，请重新读取原任务，不会覆盖或重复提交')
      const pendingHistorySettlements = previous ? clone(pendingSettlements(previous)) : []
      const row = { operationId: crypto.randomUUID(), phase: 'idle', taskId: '', at: Date.now(), ops: clone(ops), next: 0, slots: {}, mode,
        keyFingerprint: credentials?.keyFingerprint, workspaceFingerprint: credentials?.workspaceFingerprint,
        confirmedTotal, historyId, settledCost: 0, hasSettledCost: false, billingPending: mode === 'byok', videoCostRecorded: false, ttsBillingPending: false }
      if (pendingHistorySettlements.length) row.pendingHistorySettlements = pendingHistorySettlements
      return executeRow(owner, mode, row, assertCurrent, credentials, true, clone(historyInput))
    })
  }
  const recoverRow = async (owner, mode, row, assertCurrent) => {
    if (row?.composeId && (row.phase === 'composing' || row.composeBillingPending)) return recoverCompose(owner, mode, row, assertCurrent)
    if (!row?.taskId || terminal(row, mode)) return snapshot(owner, mode)
    const credentials = mode === 'byok' ? await credentialsFor(row, assertCurrent) : null
    row.phase = 'polling'; persist(owner, mode, row)
    try {
      const hooks = { assertExecution: assertCurrent, onProgress: stage => { row.stage = stage; notify(owner, mode) } }
      assertCurrent()
      const output = mode === 'byok' ? await pollDirect({ ...credentials, taskId: row.taskId, ...hooks }) : await poll(row.taskId, hooks)
      assertCurrent()
      if (['FAILED', 'CANCELED'].includes(output.task_status)) throw Object.assign(Error(output.message || '原任务未完成'), { terminal: true })
      if (!output.video_url || output.task_status === 'UNKNOWN') throw Error('任务尚未返回有效成片，请稍后继续查询原任务')
      const pending = mode === 'official' && (output.billing_status === 'pending' || output.final_cost == null || !Number.isFinite(Number(output.final_cost)))
      if (mode === 'official') {
        row.billingPending = !!row.ttsBillingPending || pending
        if (!pending && !row.videoCostRecorded) { row.settledCost = Math.round(((row.settledCost || 0) + Number(output.final_cost)) * 100) / 100; row.hasSettledCost = true; row.videoCostRecorded = true }
      } else row.billingPending = true
      const op = row.ops?.[row.next]
      row.slots ||= {}
      row.slots[op?.produces || 'result_url'] = output.video_url
      if (op?.produces_task) row.slots[op.produces_task] = row.taskId
      row.raw = output.video_url
      if (!pending) row.next += 1
      const more = !pending && row.next < (row.ops?.length || 0)
      row.phase = pending ? 'polling' : (more ? 'idle' : 'done'); row.result = output.video_url; row.error = pending ? settlementMessage : ''; row.stage = ''
      if (more) row.taskId = ''
      persist(owner, mode, row); await history(owner, mode, row, assertCurrent, pending ? 'unknown' : 'success')
    } catch (error) { await failure(owner, mode, row, error, assertCurrent, true) }
    return snapshot(owner, mode)
  }
  const recoverCompose = async (owner, mode, row, assertCurrent) => {
    assertCurrent()
    try {
      const out = await pollCompose(row.composeId, { assertExecution: assertCurrent,
        onTick: status => {
          assertCurrent()
          // A lost POST response cannot turn the previous render's terminal status into a new receipt.
          if (row.recomposePending && !row.recomposeAcknowledged && !['done', 'failed'].includes(status.stage)) {
            row.recomposeAcknowledged = true; persist(owner, mode, row)
          }
          row.stage = status.stage_text || '正在查询插图合成…'; notify(owner, mode)
        } })
      assertCurrent()
      if (row.recomposePending && !row.recomposeAcknowledged) {
        if (out.stage === 'done' && out.final_url && out.final_url !== row.recomposePriorUrl) row.recomposeAcknowledged = true
        else {
          row.error = row.composeError = '重新合成提交结果待核实，尚未确认新的渲染任务；原成片保留，请勿重复提交'
          row.stage = ''; row.phase = 'composing'
          persist(owner, mode, row); await history(owner, mode, row, assertCurrent, 'unknown')
          return snapshot(owner, mode)
        }
      }
      recordComposeCost(row, mode, out)
      persist(owner, mode, row)
      if (out.stage !== 'done' || !out.final_url) throw Object.assign(Error(out.error || '插图合成失败'), { composeFailed: true })
      row.result = out.final_url; row.slots.final_url = out.final_url; row.next = row.ops.length
      if (row.composeBillingPending) {
        row.error = '插图成片已生成，费用待核实，请继续查询原任务'; row.stage = ''; row.phase = 'composing'
        persist(owner, mode, row); await history(owner, mode, row, assertCurrent, 'unknown')
        return snapshot(owner, mode)
      }
      row.recomposePending = false; row.composeError = ''; row.error = ''; row.stage = ''; row.phase = 'done'
      persist(owner, mode, row); await history(owner, mode, row, assertCurrent, 'success')
    } catch (error) { await failure(owner, mode, row, error, assertCurrent) }
    return snapshot(owner, mode)
  }
  const recover = async (owner, mode) => {
    const assertCurrent = session(owner, mode)
    return runLocked(owner, mode, async () => {
      assertCurrent()
      return recoverRow(owner, mode, loadDirectTask(journalOwner(owner, mode), storage), assertCurrent)
    })
  }
  const bootstrap = async (owner, mode) => {
    try { assertOwner(owner, mode) } catch (_) { return null }
    const assertCurrent = session(owner, mode)
    if (active.has(namespace(owner, mode))) return active.get(namespace(owner, mode))
    const row = read(owner, mode)
    if (!row) return null
    const needsSettlement = pendingSettlements(row).length > 0
    if (needsSettlement || (row.taskId && !terminal(row, mode)) || row.composeBillingPending || ['submitting', 'composing', 'compose_submitting'].includes(row.phase)) return runLocked(owner, mode, async () => {
      assertCurrent()
      const latest = loadDirectTask(journalOwner(owner, mode), storage)
      if (!latest) return null
      if (pendingSettlements(latest).length) await history(owner, mode, latest, assertCurrent)
      if (latest.composeId && (latest.phase === 'composing' || latest.composeBillingPending)) return recoverCompose(owner, mode, latest, assertCurrent)
      if (latest.phase === 'compose_submitting') {
        latest.error = '插图提交结果待核实，未收到合成任务编号；原片保留，不会自动重复提交'
        persist(owner, mode, latest)
        return snapshot(owner, mode)
      }
      if (latest.taskId && !terminal(latest, mode)) return recoverRow(owner, mode, latest, assertCurrent)
      if (latest.phase === 'submitting' && !latest.taskId) await failure(owner, mode, latest, Error('未收到任务编号，请核对账单；不会自动再次生成'), assertCurrent, true)
      return snapshot(owner, mode)
    })
    notify(owner, mode); return snapshot(owner, mode)
  }
  const continueIdle = async (owner, mode, confirmation = {}) => {
    const assertCurrent = session(owner, mode, confirmation.token)
    if (!confirmation.confirmed) throw Error('继续剩余步骤前需要重新确认费用')
    return runLocked(owner, mode, async () => {
      assertCurrent()
      const row = loadDirectTask(journalOwner(owner, mode), storage)
      if (!row || row.phase !== 'idle' || row.operationId !== confirmation.operationId || row.next !== confirmation.next || !row.ops?.slice(row.next).length || !row.ops.slice(row.next).every(op => ['wan3', 'compose'].includes(op.op))) throw Error('原任务状态已变化，请重新确认')
      return executeRow(owner, mode, row, assertCurrent, confirmation.credentials)
    })
  }
  const recomposeResult = async (owner, mode, confirmation = {}) => {
    const assertCurrent = session(owner, mode, confirmation.token)
    if (!confirmation.confirmed) throw Error('重新合成插图前需要确认平台费用')
    return runLocked(owner, mode, async () => {
      assertCurrent()
      let row = loadDirectTask(journalOwner(owner, mode), storage)
      if (!row || row.composeBillingPending || row.operationId !== confirmation.operationId || Number(row.composeId) !== Number(confirmation.composeId) || !['done', 'unknown'].includes(row.phase)) throw Error('原任务已变化，请重新核对')
      const original = clone(row)
      row.recomposePriorUrl = row.slots?.final_url || (row.result !== row.raw ? row.result : '')
      row.recomposeAcknowledged = false; row.composeBillingPending = true; row.billingPending = true
      row.phase = 'composing'; row.composeCostRecorded = false; row.recomposePending = true
      persist(owner, mode, row)
      try {
        await recompose(row.composeId, confirmation.items ?? null, assertCurrent)
        row.recomposeAcknowledged = true; persist(owner, mode, row); assertCurrent()
      } catch (error) {
        // These endpoint responses reject before changing render state. 400 can follow a cards failure.
        if ([401, 403, 404, 409, 422].includes(error.status ?? error.response?.status)) {
          row = original; persist(owner, mode, row)
          throw error
        }
        await failure(owner, mode, row, error, assertCurrent); return snapshot(owner, mode)
      }
      return recoverCompose(owner, mode, row, assertCurrent)
    })
  }
  const cancelIdle = async (owner, mode, operationId) => {
    const assertCurrent = session(owner, mode)
    if (active.has(namespace(owner, mode))) throw Error('原任务状态已变化，请重新核对')
    return runLocked(owner, mode, async () => {
      assertCurrent()
      const row = loadDirectTask(journalOwner(owner, mode), storage)
      if (row?.phase !== 'idle' || row.operationId !== operationId) throw Error('原任务状态已变化，请重新核对')
      row.phase = 'cancelled'; row.error = '用户停止剩余步骤'; persist(owner, mode, row)
      await history(owner, mode, row, assertCurrent, 'cancelled')
      return snapshot(owner, mode)
    })
  }
  const subscribe = (owner, mode, listener) => {
    try { assertOwner(owner, mode) } catch (_) { listener(null); return () => {} }
    const key = namespace(owner, mode)
    if (!listeners.has(key)) listeners.set(key, new Set())
    listeners.get(key).add(listener); listener(snapshot(owner, mode))
    return () => { listeners.get(key)?.delete(listener); if (!listeners.get(key)?.size) listeners.delete(key) }
  }
  return { bootstrap, start, recover, continueIdle, cancelIdle, recomposeResult, subscribe, snapshot,
    hasActive: () => active.size > 0,
    subscribeActivity: listener => { activityListeners.add(listener); return () => activityListeners.delete(listener) },
    pauseAccount: owner => { epochs.set(owner, (epochs.get(owner) || 0) + 1) },
  }
}

export const desktopDigitalHumanTasks = createDesktopDigitalHumanTaskCoordinator()

// Reconcile the existing native shared flag after an insight runner clears its own activity.
export function bindDesktopTaskExitGuard(tasks, insights, notify) {
  const sync = () => Promise.resolve(notify(insights.hasActive() || tasks.hasActive())).catch(() => {})
  tasks.subscribeActivity(sync)
  void sync()
  for (const method of ['start', 'resume']) {
    const execute = insights[method].bind(insights)
    insights[method] = async (...args) => {
      try { return await execute(...args) }
      finally { await sync() }
    }
  }
}
