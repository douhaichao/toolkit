import { orderedShots } from '../../../contracts/video-insights/prompt-text.mjs'
import { t } from '../i18n/index.js'

export { orderedShots }
export const shotTitle = (shot, index) => t('镜头 {index} · 约 {start}–{end} 秒', {
  index: index + 1, start: shot.start_ms / 1000, end: shot.end_ms / 1000,
})

// Only the report's headings are localized. Generated text stays verbatim.
export function promptNotes(prompt) {
  const notes = (prompt?.overall?.creative_additions || []).map(text => t('创作补充：{text}', { text }))
  orderedShots(prompt).forEach((shot, index) => {
    notes.push(...(shot.creative_additions || []).map(text => t('镜头 {index} 创作补充：{text}', { index: index + 1, text })))
    notes.push(...(shot.limitations || []).map(text => t('镜头 {index}：{text}', { index: index + 1, text })))
  })
  if (prompt?.negative_prompt) notes.push(t('避免事项：{text}', { text: prompt.negative_prompt }))
  return [...new Set([...notes, ...(prompt?.limitations || [])].filter(text => typeof text === 'string' && text.trim()))]
}

export function promptText(prompt) {
  const parts = []
  if (prompt?.overall?.text) parts.push(`${t('整体生成提示词')}\n${prompt.overall.text}`)
  const shots = orderedShots(prompt)
  if (shots.length) parts.push(`${t('分镜提示词')}\n${shots.map((shot, index) => `${shotTitle(shot, index)}\n${shot.text || ''}`).join('\n\n')}`)
  const notes = promptNotes(prompt)
  if (notes.length) parts.push(`${t('补充说明')}\n${notes.join('\n')}`)
  return parts.join('\n\n')
}
