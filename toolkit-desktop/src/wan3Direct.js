// Wan3 CYOK only: supplier credentials never enter Toolkit API requests or journals.
import { fetch } from '@tauri-apps/plugin-http'
import { wan3CredentialSession } from './digitalHuman/credentials.js'
import { confirmedDigitalHumanIdentity } from './digitalHuman/identity.js'

export function workspaceBase(workspaceId) {
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(workspaceId || '')) throw Error('请在模型设置填写有效的 Wan3 北京业务空间 ID')
  return `https://${workspaceId}.cn-beijing.maas.aliyuncs.com/api/v1`
}

export async function readWan3Credentials() {
  const expected = confirmedDigitalHumanIdentity()
  const { apiKey, workspaceId } = wan3CredentialSession.read()
  if (!apiKey) throw Error('请在模型设置填写自己的北京百炼 API Key')
  workspaceBase(workspaceId)
  const fingerprint = async value => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value))), v => v.toString(16).padStart(2, '0')).join('')
  const credentials = { apiKey, workspaceId, keyFingerprint: await fingerprint(apiKey), workspaceFingerprint: await fingerprint(`workspace:${workspaceId}`) }
  const current = confirmedDigitalHumanIdentity()
  if (!current || current.owner !== expected?.owner || current.token !== expected?.token) throw Error('账号身份已变化，请重新确认数字人凭据')
  return credentials
}

function pending(message, taskStatus = '') {
  return Object.assign(new Error(message), { billing_status: 'pending', task_status: taskStatus })
}

async function request({ apiKey, workspaceId }, path, body) {
  if (!apiKey) throw Error('未配置自己的北京百炼 API Key')
  const base = workspaceBase(workspaceId)
  let response
  try {
    response = await fetch(base + path, {
      method: body ? 'POST' : 'GET',
      headers: { Authorization: `Bearer ${apiKey}`, ...(body ? { 'Content-Type': 'application/json', 'X-DashScope-Async': 'enable' } : {}) },
      ...(body ? { body: JSON.stringify(body) } : {}),
    })
  } catch (_) { throw pending('阿里云连接中断，提交结果与费用待核对；请勿重复生成') }
  let data
  try { data = await response.json() } catch (_) { throw pending('阿里云响应无法解析，请查询原任务并核对阿里云账单') }
  if (!response.ok) {
    const error = new Error(`阿里云请求未完成（${response.status}）：${data.message || data.code || '请核对模型权限、Key 与业务空间'}`)
    error.status = response.status
    // Only definite rejection before receipt can unblock a new attempt.
    if (response.status >= 400 && response.status < 500 && response.status !== 408) error.rejected = true
    else error.billing_status = 'pending'
    throw error
  }
  return data
}

export async function submitWan3({ apiKey, workspaceId, input, parameters = {} }) {
  if (parameters.duration !== -1) throw Error('请重新获取 Wan3 智能时长计划')
  const body = { model: 'wan3.0-video', input, parameters: {
    resolution: parameters.resolution || '720P', ratio: parameters.ratio || '9:16',
    duration: -1, audio: true, prompt_extend: parameters.prompt_extend === true,
  } }
  const data = await request({ apiKey, workspaceId }, '/services/aigc/video-generation/video-synthesis', body)
  if (!data.output?.task_id) throw pending('阿里云未返回任务编号，请核对账单，不要重复提交')
  return data.output.task_id
}

export async function queryWan3({ apiKey, workspaceId, taskId }) {
  if (!taskId) throw pending('没有可查询的原任务编号，请核对阿里云账单，不会重新提交')
  const data = await request({ apiKey, workspaceId }, `/tasks/${encodeURIComponent(taskId)}`)
  return { ...data.output, usage: data.usage, billing_status: 'external_unknown' }
}

export async function pollWan3({ apiKey, workspaceId, taskId, onProgress = () => {}, assertExecution = () => {} }) {
  const deadline = Date.now() + 20 * 60 * 1000
  while (true) {
    assertExecution()
    const output = await queryWan3({ apiKey, workspaceId, taskId })
    const status = String(output.task_status || '').toUpperCase()
    if (status === 'SUCCEEDED' && output.video_url) return output
    if (status === 'UNKNOWN') throw pending('原任务已过期或状态不可查；这不代表失败或退款，请核对阿里云账单', status)
    if (['FAILED', 'CANCELED'].includes(status)) throw Object.assign(new Error(output.message || '阿里云任务未完成，费用以阿里云账单为准'), { task_status: status, terminal: true })
    if (Date.now() >= deadline) throw pending('本次查询已超时，云端任务可能仍在运行，请稍后查询原任务')
    onProgress(status === 'PENDING' ? '阿里云任务排队中…' : '阿里云生成中…')
    await new Promise(resolve => setTimeout(resolve, 15000))
  }
}

export const directTaskKey = identity => `tk_wan3_direct_v1_${encodeURIComponent(identity)}`
export function loadDirectTask(identity, storage = localStorage) {
  const raw = storage.getItem(directTaskKey(identity))
  if (!raw) return null
  const row = JSON.parse(raw)
  if (!row || typeof row !== 'object' || Array.isArray(row)) throw Error('本机 Wan3 检查点不可读取，请保留记录并核对账单')
  row.operationId ||= `legacy:${row.at || 0}:${row.taskId || ''}`
  return row
}
export function saveDirectTask(identity, row, storage = localStorage, { create = false } = {}) {
  const current = loadDirectTask(identity, storage)
  if (current && (create ? !['done', 'failed', 'cancelled'].includes(current.phase) : current.operationId !== row.operationId)) {
    throw Error('本机已有更新的任务记录，请重新读取原任务，不会覆盖或重复提交')
  }
  // Explicit allowlist: never serialize a credentials object or raw API key.
  const saved = Object.fromEntries(['operationId', 'phase', 'taskId', 'workspaceFingerprint', 'keyFingerprint', 'at', 'ops', 'next', 'slots', 'result', 'raw', 'composeId', 'composeError', 'composeCostRecorded', 'composeBillingPending', 'composeAlignmentCost', 'recomposePending', 'recomposePriorUrl', 'recomposeAcknowledged', 'error', 'mode', 'historyId', 'pendingHistoryPatch', 'pendingHistorySettlements', 'confirmedTotal', 'settledCost', 'hasSettledCost', 'billingPending', 'videoCostRecorded', 'ttsBillingPending']
    .filter(key => row[key] !== undefined).map(key => [key, row[key]]))
  storage.setItem(directTaskKey(identity), JSON.stringify(saved))
  return saved
}
