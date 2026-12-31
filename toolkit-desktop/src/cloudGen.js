// AI 生成统一门面：按「Key 模式」把调用分发到 CYOK 本机直连（localVideoGen，自己的 Key）
// 或官方 Key 代理（proxyGen，后端签名 + 实时扣余额）。功能页只管调这里，不关心链路。
//
// 任务留痕带 mode：恢复轮询时按创建时的模式走对应链路（代理任务必须回后端查，
// CYOK 任务必须用本机 Key 查），避免中途切模式后取不回成片。

import { ElMessageBox } from './i18n/messages.js'
import { t } from './i18n/index.js'
import { isOfficialMode } from './keyMode'
import { getSecret, hasSecret } from './localKeys'
import * as loc from './localVideoGen'
import * as px from './proxyGen'
import * as copy from './localProductCopy'

export const officialOn = isOfficialMode

const NO_KEY_MSG = '请先在「设置 · 模型设置」填写你的阿里百炼 API Key，或切换为「官方Key（代理模式）」'

async function userKey() {
  const k = await getSecret('key_qwen')
  if (!k) throw new Error(NO_KEY_MSG)
  return k
}

// 当前模式下「可以直接用」吗：官方模式恒可发起（余额由后端校验并明确报错）；CYOK 需已配 Key。
export function genReady() {
  return isOfficialMode() || hasSecret('key_qwen')
}

// 扣费确认（计费红线：扣之前必须把金额明示给用户）。CYOK 模式直接放行；
// 官方模式先向后端要权威报价，弹确认框，用户点了「确认」才返回 ok。
// 返回 { ok, reason }：ok=false 且有 reason（余额不足/模型不支持/未开放）时页面应 toast reason。
export async function confirmGenCost({ kind, model, parameters, count = 1 }) {
  if (!isOfficialMode()) return { ok: true, quote: null }
  let q
  try {
    q = await px.proxyQuote(kind, { model, parameters, count })
  } catch (e) {
    return { ok: false, reason: e.message || '获取报价失败，请稍后重试' }
  }
  if (!q.enabled) return { ok: false, reason: '代理模式暂未开放，请在「设置 · 模型设置」切换为自己的 Key（CYOK）' }
  if (!q.key_configured) return { ok: false, reason: '官方 Key 未配置，请联系客服，或切换为自己的 Key（CYOK）' }
  if (!q.enough) {
    return { ok: false, reason: `余额不足：本次需 ¥${q.total.toFixed(2)}，当前余额 ¥${q.total_balance.toFixed(2)}，请到网页端「控制台 · 余额与账单」充值` }
  }
  const money = q.is_hold
    ? `将预扣 ¥${q.total.toFixed(2)}（上限），按实际用量结算、超出部分自动退回`
    : (count > 1
        ? `共 ${q.count} 条 × ¥${q.cost.toFixed(2)} = 预计 ¥${q.total.toFixed(2)}（逐条提交逐条扣，失败条目自动退回）`
        : `将从余额扣 ¥${q.total.toFixed(2)}，任务失败自动全额退回`)
  try {
    await ElMessageBox.confirm(
      t(money) + '\n' + t('当前余额 ¥{balance}，扣费明细见「个人中心 · 余额与账单」。', { balance: q.total_balance.toFixed(2) }),
      `扣费确认 · ${q.title}`,
      { confirmButtonText: '确认扣费并开始', cancelButtonText: '取消', type: 'warning' })
    return { ok: true, quote: q }
  } catch (_) {
    return { ok: false }   // 用户取消：静默返回，不 toast
  }
}

export function genTextToVideo(opts) {
  if (isOfficialMode()) return px.proxyTextToVideo(opts)
  return userKey().then((apiKey) => loc.textToVideo({ apiKey, ...opts }))
}

export function genImageToVideo(opts) {
  if (isOfficialMode()) return px.proxyImageToVideo(opts)
  return userKey().then((apiKey) => loc.imageToVideo({ apiKey, ...opts }))
}

export function genTextToImage(opts) {
  if (isOfficialMode()) return px.proxyTextToImage(opts)
  return userKey().then((apiKey) => loc.textToImage({ apiKey, ...opts }))
}

export function genVideoExtend(opts) {
  if (isOfficialMode()) return px.proxyVideoExtend(opts)
  return userKey().then((apiKey) => loc.videoExtend({ apiKey, ...opts }))
}

export function genImageEdit(opts) {
  if (isOfficialMode()) return px.proxyImageEdit(opts)
  return userKey().then((apiKey) => loc.imageEdit({ apiKey, ...opts }))
}

// 产品图处理（万相通用图像编辑全 10 种 function）：代理按次 0.20 元 / CYOK 走用户自己的阿里云账户。
export function genImageProcess(opts) {
  if (isOfficialMode()) return px.proxyImageProcess(opts)
  return userKey().then((apiKey) => loc.imageProcess({ apiKey, ...opts }))
}

// AI 产品文案（看图写）：代理走后端 qwen-vl 按 token 结算 / CYOK 本机直连百炼。
export function genProductCopy(opts) {
  if (isOfficialMode()) return px.proxyProductCopy(opts)
  return userKey().then((apiKey) => copy.productCopy({ apiKey, ...opts }))
}

// —— 任务留痕（带 mode） ——
export function saveGenTask(page, taskId, kind) {
  loc.saveTask(page, taskId, kind, isOfficialMode() ? 'official' : 'cyok')
}
export const clearGenTask = loc.clearTask
export const loadGenTask = loc.loadTask

// 恢复上次未完成任务：按留痕里的 mode 走对应链路。
export async function resumeGenTask({ taskId, kind, mode, onProgress }) {
  if (mode === 'official') return px.proxyResumeTask({ taskId, kind, onProgress })
  const apiKey = await getSecret('key_qwen')
  if (!apiKey) throw new Error('本任务由你自己的 Key 发起，但本机未找到该 Key，无法取回')
  return loc.resumeTask({ apiKey, taskId, kind, onProgress })
}
