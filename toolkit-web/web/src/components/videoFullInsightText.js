import { t } from '../i18n/index.js'
import { transcriptToTxt } from './videoTranscriptText.js'

export const fullOutputLabels = {
  transcript:'原文对白', prompt:'视频生成提示词', storyboard:'分镜分析',
  ocr:'画面文字', creative_plan:'创作方案',
}

const fieldLabels = {
  shot_id:'镜头', scene:'场景', subjects:'主体', character_id:'人物',
  actions:'动作', expressions:'表情', interactions:'互动', observation:'观察',
  camera:'镜头语言', framing:'景别', angle:'角度', movement:'运动', lighting:'光线',
  boundary_precision:'边界精度', limitations:'限制说明', title:'标题', hook:'开场',
  outline:'大纲', text:'文本', start_ms:'开始时间（毫秒）', end_ms:'结束时间（毫秒）',
}

const rows = value => Array.isArray(value) ? value.filter(item => item && typeof item === 'object') : []

export function selectedFullOutputs(job = {}) {
  if (Array.isArray(job.requested_outputs) && job.requested_outputs.length) return job.requested_outputs
  const outputs = []
  if (job.transcript && (job.transcript.full_text || job.transcript.text || job.transcript.segments?.length)) outputs.push('transcript')
  if (job.analysis?.prompt_text || job.analysis?.prompt_bundle?.overall?.text) outputs.push('prompt')
  if (job.analysis?.storyboard_text || job.visual_evidence?.summary || job.visual_evidence?.shots?.length) outputs.push('storyboard')
  if (job.ocr?.segments?.length || job.ocr?.no_text) outputs.push('ocr')
  if (job.analysis?.topic_ideas?.length) outputs.push('creative_plan')
  return outputs
}

export const isSelectedFullReport = job =>
  job?.legacy_full_report === false && Array.isArray(job?.requested_outputs) && job.requested_outputs.length > 0

export function normalizeFullTranscript(job = {}) {
  const value = job.transcript || {}
  return {...value,full_text:String(value.full_text || value.text || ''),segments:rows(value.segments),outcome:value.outcome || 'success'}
}

export function fullOutputStatus(job, output) {
  return job?.output_statuses?.[output] || (selectedFullOutputs(job).includes(output) ? 'success' : 'not_requested')
}

export function fullPromptText(job = {}) {
  return String(job.analysis?.prompt_text || job.analysis?.prompt_bundle?.overall?.text || '')
}

export const fullStoryboardShots = job => rows(job?.visual_evidence?.shots)
export const fullOcrSegments = job => rows(job?.ocr?.segments)
export const fullTopicIdeas = job => rows(job?.analysis?.topic_ideas)

function naturalValue(value, indent = '') {
  if (value == null || value === '') return ''
  if (Array.isArray(value)) return value.map(item => typeof item === 'object' ? naturalValue(item, `${indent}  `) : `${indent}- ${item}`).filter(Boolean).join('\n')
  if (typeof value !== 'object') return String(value)
  return Object.entries(value).map(([key,item]) => {
    const body = naturalValue(item, `${indent}  `)
    if (!body) return ''
    const label = fieldLabels[key] ? t(fieldLabels[key]) : key
    return typeof item === 'object' ? `${indent}${label}：\n${body}` : `${indent}${label}：${body}`
  }).filter(Boolean).join('\n')
}

export function fullShotText(shot = {}, index = 0) {
  const title = t('镜头 {index}', { index: shot.shot_id || index + 1 })
  const body = Object.fromEntries(Object.entries(shot).filter(([key]) => key !== 'shot_id'))
  return `${title}\n${naturalValue(body)}`.trim()
}

export function fullIdeaText(idea = {}, index = 0) {
  const title = idea.title || t('创意 {index}', { index: index + 1 })
  const body = Object.fromEntries(Object.entries(idea).filter(([key]) => key !== 'title'))
  return `${title}\n${naturalValue(body)}`.trim()
}

const statusText = status => t(({failed:'未完成（阶段失败）',blocked:'依赖阶段未完成',pending:'等待处理',running:'正在处理',not_requested:'未选择'})[status] || '结果状态未知，尚未完成')

function outputText(job, output) {
  if (fullOutputStatus(job,output) !== 'success') return statusText(fullOutputStatus(job,output))
  if (output === 'transcript') return transcriptToTxt(normalizeFullTranscript(job)).split(/\r?\n/).slice(2).join('\n').trim()
  if (output === 'prompt') return fullPromptText(job) || t('暂无提示词文本')
  if (output === 'storyboard') {
    const pieces = [job.analysis?.storyboard_text,job.visual_evidence?.summary,...fullStoryboardShots(job).map(fullShotText)].filter(Boolean)
    return pieces.join('\n\n') || t('暂无分镜文本')
  }
  if (output === 'ocr') return fullOcrSegments(job).map(row => row.text).filter(Boolean).join('\n') || t('未识别到画面文字')
  if (output === 'creative_plan') return fullTopicIdeas(job).map(fullIdeaText).join('\n\n') || t('暂无创作方案')
  return ''
}

export function fullInsightToTxt(job = {}) {
  if (!isSelectedFullReport(job)) {
    return [t('历史视频理解报告'),job.analysis?.positioning,job.analysis?.summary,fullPromptText(job)].filter(Boolean).join('\r\n\r\n')
  }
  return selectedFullOutputs(job).map(output => `${fullOutputLabels[output] ? t(fullOutputLabels[output]) : output}\r\n${outputText(job,output)}`).join('\r\n\r\n')
}
