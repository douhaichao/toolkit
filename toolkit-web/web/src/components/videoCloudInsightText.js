import { t } from '../i18n/index.js'
import { transcriptToTxt } from './videoTranscriptText.js'

const labels = { prompt:'视频生成提示词', storyboard:'主要镜头参考' }

export function visibleCloudOutputs(job = {}) {
  const selected = Array.isArray(job.requested_outputs) ? job.requested_outputs : []
  const statuses = job.output_statuses || {}
  const analysis = job.analysis || {}
  return ['prompt','storyboard'].filter(id => selected.includes(id)).map(id => ({
    id,
    label: labels[id],
    status: statuses[id] || 'pending',
    text: id === 'prompt' ? analysis.prompt_text || '' : analysis.storyboard_text || '',
  }))
}

export function visibleCloudResultOutputs(job = {}) {
  const outputs = visibleCloudOutputs(job)
  if (job.requested_outputs?.includes('transcript') && job.output_statuses?.transcript !== 'success') {
    outputs.unshift({id:'transcript',label:'原文对白',status:job.output_statuses?.transcript || 'pending',text:''})
  }
  return outputs
}

export function cloudInsightToTxt(job = {}) {
  const sections = []
  if (job.requested_outputs?.includes('transcript')) {
    sections.push(job.output_statuses?.transcript === 'success'
      ? transcriptToTxt(job.transcript || {}).trimEnd()
      : `${t('视频对白')}\r\n${t('未完成（{status}）', { status: job.output_statuses?.transcript || 'pending' })}`)
  }
  sections.push(...visibleCloudOutputs(job).map(output => {
    const body = output.status === 'success' && output.text ? output.text : t('未完成（{status}）', { status: output.status })
    return `${t(output.label)}\r\n${body}`
  }))
  const limitations = Array.isArray(job.analysis?.limitations) ? job.analysis.limitations.filter(Boolean) : []
  if (limitations.length) sections.push(`${t('参考限制')}\r\n${limitations.map(item => `- ${item}`).join('\r\n')}`)
  return `${sections.join('\r\n\r\n')}\r\n`
}
