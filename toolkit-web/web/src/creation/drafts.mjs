import { cleanReference } from './client.mjs'

export function newOperationId() { return globalThis.crypto.randomUUID() }

export function createDraftStore(storage, ownerId, { uuid = newOperationId, scope = '' } = {}) {
  if (!/^[1-9]\d*$/.test(String(ownerId))) throw new Error('请先登录后保存创作草稿。')
  const key = `xiats.creation.drafts.v1.${scope ? encodeURIComponent(scope) + '.' : ''}${ownerId}`
  function read() {
    const text = storage.getItem(key)
    if (!text) return { schema: 1, drafts: [], mappings: {} }
    let state
    try { state = JSON.parse(text) } catch { throw new Error('本机草稿记录无法读取，请保留本机数据并联系支持。') }
    if (state.schema !== 1 || !Array.isArray(state.drafts) || !state.mappings) throw new Error('本机草稿格式与当前版本不兼容，请升级客户端。')
    return state
  }
  function write(state) { storage.setItem(key, JSON.stringify(state)) }
  const normalize = body => ({ title: String(body.title || '').trim(), goal: String(body.goal || ''), references: (body.references || []).map(cleanReference), selected_ref: cleanReference(body.selected_ref) })
  return {
    list: () => read().drafts,
    get: id => read().drafts.find(row => row.id === id),
    resolve: id => read().mappings[id] || null,
    create(body) {
      const payload = normalize(body)
      if (!payload.title) throw new Error('请填写作品名称。')
      const id = uuid()
      const draft = { id, operationId: id, payload, pending: false, error: '', updatedAt: new Date().toISOString() }
      const state = read(); state.drafts.unshift(draft); write(state)
      return draft
    },
    edit(id, body) {
      const state = read(); const row = state.drafts.find(draft => draft.id === id)
      if (!row) throw new Error('草稿不存在。')
      if (row.pending) throw new Error('上次保存结果尚待核实，请先继续保存，避免重复创建。')
      row.payload = normalize(body); row.updatedAt = new Date().toISOString(); write(state)
      return row
    },
    markPending(id) {
      const state = read(); const row = state.drafts.find(draft => draft.id === id)
      if (!row) throw new Error('草稿不存在。')
      row.pending = true; row.error = ''; write(state)
      return row
    },
    markError(id, message) {
      const state = read(); const row = state.drafts.find(draft => draft.id === id)
      if (row) { row.error = message; write(state) }
    },
    complete(id, project) {
      const state = read()
      state.mappings[id] = { projectId: project.id, registeredAt: new Date().toISOString() }
      state.drafts = state.drafts.filter(row => row.id !== id)
      const mappingIds = Object.keys(state.mappings)
      for (const old of mappingIds.slice(0, Math.max(0, mappingIds.length - 100))) delete state.mappings[old]
      write(state)
    },
    discard(id) {
      const state = read(); const row = state.drafts.find(draft => draft.id === id)
      if (row?.pending) throw new Error('保存结果待核实的草稿不能直接丢弃，请先确认原记录。')
      state.drafts = state.drafts.filter(row => row.id !== id); write(state)
    },
  }
}

export async function submitProjectDraft(client, store, draftId, isActive = () => true) {
  const original = store.get(draftId)
  if (!original) throw new Error('草稿不存在，请刷新作品列表。')
  const draft = store.markPending(draftId) // Must persist before any server write.
  try {
    let project
    if (original.pending) {
      try { project = (await client.getProjectOperation(draft.operationId)).project }
      catch (error) { if ((error.status ?? error.response?.status) !== 404) throw error }
    }
    if (!isActive()) throw new Error('账号或作品已切换，原账号草稿已保留。')
    if (!project) project = await client.createProject({ ...draft.payload, operation_id: draft.operationId })
    store.complete(draftId, project)
    return project
  } catch (error) {
    try { store.markError(draftId, error.message || '保存结果待核实') } catch { /* Preserve the initial failure; the pending record remains. */ }
    throw error
  }
}
