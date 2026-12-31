// 账号级生成历史（读）：/api/gen-history。写入由后端在提交/结算时完成（app/tools/gen_history）。
import api from './api'

// 拉取本人生成历史（新→旧）。opts: { kind?, limit?, offset? }
export async function listGenHistory(opts = {}, { assertExecution } = {}) {
  const params = { limit: opts.limit || 20, offset: opts.offset || 0 }
  if (opts.kind) params.kind = opts.kind
  assertExecution?.()
  const result = (await api.get('/api/gen-history', { params, assertExecution })).data
  assertExecution?.()
  return result   // { rows, total, limit, offset }
}

// 提交时留痕：创建一条历史，返回 id。payload: { kind, title?, task_ref?, status?, inputs?, outputs?, cost? }
// inputs/outputs 传对象会自动 JSON 序列化。
function toStr(v) { return v == null ? '' : (typeof v === 'string' ? v : JSON.stringify(v)) }
export async function createGenHistory(payload, { assertExecution } = {}) {
  const body = { ...payload, inputs: toStr(payload.inputs), outputs: toStr(payload.outputs) }
  assertExecution?.()
  const result = (await api.post('/api/gen-history', body, { assertExecution })).data.id
  assertExecution?.()
  return result
}

// 回填历史终态/产物。patch: { status?, outputs?, cost?, error?, task_ref? }
export async function updateGenHistory(hid, patch = {}, { assertExecution } = {}) {
  if (!hid) return
  const body = { ...patch }
  if (patch.outputs !== undefined) body.outputs = toStr(patch.outputs)
  assertExecution?.()
  await api.patch('/api/gen-history/' + hid, body, { assertExecution })
  assertExecution?.()
}
