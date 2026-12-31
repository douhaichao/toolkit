import { promptText } from "../../../contracts/video-insights/prompt-text.mjs";
export function makePromptDraft(report) {
  if (report.schema_version !== 2 || !report.prompt_bundle) throw new Error('此报告版本暂不支持提示词编辑，请更新客户端')
  return JSON.parse(JSON.stringify(report.prompt_bundle))
}
const pick = (value, keys) => Object.fromEntries(keys.filter(k => value[k] !== undefined).map(k => [k, value[k]]))
export function serializePromptExport(report, draft, format) {
  const prompts = { overall: pick(draft.overall, ['text','evidence_ids','creative_additions']),
    shots: draft.shots.map(s => pick(s, ['shot_id','start_ms','end_ms','text','evidence_ids','dialogue_segment_ids','creative_additions','limitations'])),
    negative_prompt: draft.negative_prompt || null }
  const value = { schema_version: 2, language: draft.language, prompts,
    evidence: (report.evidence || []).map(e => pick(e, ['evidence_id','source','start_ms','end_ms','text','precision'])),
    limitations: draft.limitations || [], modified: JSON.stringify(draft) !== JSON.stringify(report.prompt_bundle) }
  if (format === 'json') return JSON.stringify(value, null, 2)
  if (format !== 'txt') throw new Error('不支持的导出格式')
  return promptText(draft)
}
