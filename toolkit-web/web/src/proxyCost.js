// 扣费前统一报价确认（桌面端 confirmGenCost/confirmSynthCost 的 web 等价）。
// 任一代理扣费动作提交前调用：先 /api/proxy/quote 取权威报价，再弹确认框。
// 用户确认 → resolve(quoteData)；取消 → 抛 'cancel'；不可执行(未开放/未配Key/余额不足) → 抛带 reason 的错误。
import { ElMessageBox } from 'element-plus'
import { h } from 'vue'
import { quote as fetchQuote } from './proxyClient'
import { apiErr } from './api'
import { useUser } from './store'

function quoteMessage(q) {
  const yuan = (n) => '¥' + Number(n || 0).toFixed(2)
  const holdNote = q.is_hold ? '（按实际用量结算，多退少补）' : ''
  // 使用文本节点呈现服务端字段，避免将报价标题作为 HTML 插入。
  return h('div', { class: 'proxy-cost' }, [
    h('div', ['项目：', h('b', q.title || q.kind || '当前任务'), q.count > 1 ? ` × ${q.count}` : '']),
    h('div', ['预计扣费：', h('b', { class: 'proxy-cost-total' }, yuan(q.total)), ` ${holdNote}`]),
    h('div', { class: 'proxy-cost-balance' }, `现金余额：${yuan(q.total_balance)}`),
    h('p', { class: 'proxy-cost-note' }, '会员权益与按量计费独立；本次 AI 调用仍按以上报价从现金余额扣费，开通会员不会抵扣本次费用。'),
    q.enough === false ? h('p', { class: 'proxy-cost-shortfall' }, `余额不足，还差 ${yuan(Math.max(0, Number(q.total) - Number(q.total_balance)))}。充值后请重新提交并确认报价。`) : null,
  ])
}

// 接受工具已有报价，不重新询价，也不提交任务。两条购买动线均以异常中止原流程。
export async function showInsufficientBalance(q, opts = {}) {
  try {
    await ElMessageBox.confirm(
      quoteMessage({ ...q, enough: false }), '余额不足', {
        confirmButtonText: '充值余额', cancelButtonText: '开通会员',
        distinguishCancelAndClose: true, closeOnClickModal: false,
        customClass: 'proxy-cost-dialog', type: 'warning',
      })
  } catch (action) {
    if (action === 'cancel') useUser().openPlan()
    throw 'cancel'
  }
  if (opts.onRecharge) opts.onRecharge()
  throw 'recharge'
}

// payload: { kind, model?, parameters?, count? }
// opts: { onRecharge? () 余额不足时点「充值余额」的回调 }
export async function confirmProxyCost(payload, opts = {}) {
  let q
  try { q = await fetchQuote(payload) }
  catch (e) { throw new Error(apiErr(e, '获取报价失败')) }

  if (q.enabled === false || q.key_configured === false) {
    throw new Error('AI 能力暂不可用，请稍后再试或联系客服')
  }
  if (q.enough === false) return showInsufficientBalance(q, opts)

  try {
    await ElMessageBox.confirm(quoteMessage({ ...q, kind: q.kind || payload.kind }), '确认扣费', {
      confirmButtonText: '确认并开始', cancelButtonText: '取消',
      customClass: 'proxy-cost-dialog', type: 'info',
    })
  } catch (_) { throw 'cancel' }
  return q
}
