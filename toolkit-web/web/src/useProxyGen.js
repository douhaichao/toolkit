// 生成流程编排（纯代理）：报价确认 → 留痕 → 提交 → 轮询 → 结算/退款回填。供 AiGen.vue 复用。
import { ref } from 'vue'
import { ElMessage } from './i18n/messages.js'
import { confirmProxyCost } from './proxyCost'
import { genSubmit, pollGen, isInsufficient } from './proxyClient'
import { createGenHistory, updateGenHistory } from './genHistory'

function statusText(st) {
  return ({ PENDING: '排队中…', RUNNING: '生成中，请稍候…' }[String(st || '').toUpperCase()]) || '生成中，请稍候…'
}

export function useProxyGen() {
  const running = ref(false)
  const progress = ref('')
  const result = ref(null)   // { type:'video', video } | { type:'images', images:[] }
  const error = ref('')

  // opts: { kind, model, input, parameters, count, title, note, output, onRecharge }
  async function run(opts) {
    error.value = ''
    result.value = null

    // 1) 扣费前报价确认（余额不足 → onRecharge；未开放 → 抛错）
    try {
      await confirmProxyCost(
        { kind: opts.kind, model: opts.model, parameters: opts.parameters, count: opts.count || 1 },
        { onRecharge: opts.onRecharge })
    } catch (e) {
      if (e === 'cancel' || e === 'recharge') return   // 用户取消 / 已引导充值
      ElMessage.error((e && e.message) || '暂时无法开始')
      return
    }

    running.value = true
    progress.value = '提交中…'
    let hid = 0
    try { hid = await createGenHistory({ kind: opts.kind, title: opts.title, status: 'running', inputs: opts.input }) } catch (_) {}

    try {
      const sub = await genSubmit({ kind: opts.kind, model: opts.model, input: opts.input, parameters: opts.parameters, note: opts.note })
      await updateGenHistory(hid, { task_ref: sub.task_id }).catch(() => {})
      progress.value = '生成中，请稍候…'
      const out = await pollGen(sub.task_id, { onTick: (o) => { progress.value = statusText(o && o.task_status) } })
      const st = String(out.task_status || '').toUpperCase()
      if (st === 'SUCCEEDED') {
        result.value = opts.output === 'video'
          ? { type: 'video', video: out.video_url || (out.image_urls && out.image_urls[0]) || '' }
          : { type: 'images', images: out.image_urls || [] }
        await updateGenHistory(hid, { status: 'success', outputs: result.value, cost: out.final_cost }).catch(() => {})
        ElMessage.success('生成完成')
      } else {
        const msg = out.message || '生成失败，费用已自动退回'
        error.value = msg
        await updateGenHistory(hid, { status: 'failed', error: msg }).catch(() => {})
        ElMessage.error(msg)
      }
    } catch (e) {
      if (isInsufficient(e)) {
        error.value = '余额不足，请充值后重试'
        if (opts.onRecharge) opts.onRecharge()
      } else {
        error.value = (e && e.response && e.response.data && e.response.data.detail) || (e && e.message) || '生成失败'
        ElMessage.error(error.value)
      }
      await updateGenHistory(hid, { status: 'failed', error: error.value }).catch(() => {})
    } finally {
      running.value = false
      progress.value = ''
    }
  }

  return { running, progress, result, error, run }
}
