export const isPollingStatus = status => ['pending','preparing','understanding','analyzing','running'].includes(status)

const cloudOutputs = ['transcript','prompt','storyboard']
export const normalizeRequestedOutputs = value => {
  const source = value == null ? ['transcript'] : Array.isArray(value) ? value : []
  return [...new Set(source.filter(item => cloudOutputs.includes(item)))].sort()
}
export const hasRequestedOutputs = input => normalizeRequestedOutputs(input?.requested_outputs).length > 0
export const insightRequestKey = input => JSON.stringify(input)
export function cloudCapabilities(value = {}) {
  const outputs = Array.isArray(value.cloud_outputs)
    ? cloudOutputs.filter(output => value.cloud_outputs.includes(output))
    : []
  const enabled = value.official_enabled === true && value.cloud_insight_enabled === true &&
    value.selectable_outputs_enabled === true && outputs.length > 0
  return {
    enabled,
    outputs,
    reason: enabled ? '' : value.official_enabled !== true
      ? value.official_reason || value.reason || '视频理解服务暂未开放'
      : '当前服务端版本不支持可选视频理解，请升级服务端后重试。',
  }
}
export const canRetryInsightJob = job =>
  ['failed','partial_success'].includes(job?.status) && ['cloud_insight','transcript'].includes(job?.task_kind)
export const isFullReportJob = job => job?.result_kind === 'full_prompt'
export const retryQuoteJobId = (retryId, originalJob) =>
  retryId != null && originalJob?.task_kind === 'cloud_insight' ? String(retryId) : null
export const insightRetrySource = job => JSON.parse(JSON.stringify(job?.source || job?.input || {}))

export function createInsightPoller({ fetchJob, onUpdate, onError = () => {}, schedule = setTimeout, cancel = clearTimeout }) {
  let generation = 0, timer
  const stop = () => { generation++; if (timer != null) cancel(timer); timer = null }
  return { stop, start(id) {
    stop()
    const current = generation
    async function tick() {
      try {
        const job = await fetchJob(id)
        if (current !== generation) return
        onUpdate(job)
        if (isPollingStatus(job.status)) timer = schedule(tick, 1500)
      } catch (error) {
        if (current !== generation) return
        onError(error)
        if (error.response?.status !== 401) timer = schedule(tick, error.response?.status === 429 ? 10000 : 5000)
      }
    }
    void tick()
  } }
}

export function makeInsightSource(input) {
  const sourceKind = input.source_kind || 'upload'
  const requestedOutputs = normalizeRequestedOutputs(input.requested_outputs)
  const usesVisual = requestedOutputs.some(item => item === 'prompt' || item === 'storyboard')
  return {
    task_kind: 'cloud_insight',
    source_kind: sourceKind,
    ...(sourceKind === 'link'
      ? {url: input.url?.trim() || ''}
      : {file_id: input.file_id || ''}),
    origin_client: 'web',
    requested_outputs: requestedOutputs,
    ...(usesVisual ? {prompt_language: input.prompt_language === 'en' ? 'en' : 'zh'} : {}),
  }
}

// Keep the old import name for integrations that have not moved to the selectable UI.
export const makeTranscriptSource = makeInsightSource
export const analysisDepths = [
  {id:'quick',label:'快速',description:'减少采样与输出篇幅，适合先看概要，通常耗时较短。'},
  {id:'standard',label:'标准',description:'平衡采样数量与输出篇幅，适合日常分析。'},
  {id:'deep',label:'深入',description:'增加采样与输出篇幅，适合细看镜头，通常耗时与费用更高。'},
]
export const depthLabel = depth => analysisDepths.find(x=>x.id===(depth||'standard'))?.label || depth
