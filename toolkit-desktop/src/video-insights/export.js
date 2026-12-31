import { promptText } from './prompt-text.js';
import { t } from '../i18n/index.js';
import { outputChoices } from './outputs.js';
// Reports are JSON contracts; JSON cloning also unwraps nested Vue proxies.
const cloneReportJson = (value) => JSON.parse(JSON.stringify(value));
export const promptDraft = (job) =>
  cloneReportJson(job.requested_outputs && !job.requested_outputs.includes('prompt') ? null : job.analysis?.prompt_bundle || null);
const pick = (value, keys) =>
  Object.fromEntries(
    keys.filter((k) => value?.[k] !== undefined).map((k) => [k, value[k]]),
  );
export function exportReport(job, draft, format = "json") {
  const analysis = pick(job.analysis, [
    "schema_version",
    "mode", "prompt_text", "storyboard_text", "limitations",
    "positioning",
    "summary",
    "hook",
    "structure",
    "visual_language",
    "audience",
    "why_it_works",
    "reusable_assets",
    "risks",
    "topic_ideas",
    "evidence",
    "prompt_bundle",
    "prompt_version",
    "analysis_goal",
  ]);
  if (draft) analysis.prompt_bundle = cloneReportJson(draft);
  const result = {
    schema_version: job.schema_version || 2,
    report_scope: job.report_scope,
    execution_mode: job.execution_mode,
    ...(job.requested_outputs ? {requested_outputs:job.requested_outputs, output_statuses:job.output_statuses} : {}),
    analysis,
    visual_evidence: pick(job.visual_evidence, [
      "schema_version",
      "summary",
      "coverage",
      "characters",
      "shots",
      "evidence",
    ]),
    transcript: pick(job.transcript, [
      "full_text",
      "duration_seconds",
      "segments",
      "audio_cues",
    ]),
    ocr: pick(job.ocr, ["segments", "limitations"]),
  };
  if (job.requested_outputs) {
    const status = id => job.output_statuses?.[id] || 'pending';
    const chosen = id => job.requested_outputs.includes(id) && status(id) === 'success';
    if (!chosen('prompt')) delete result.analysis.prompt_bundle;
    if (!chosen('prompt')) delete result.analysis.prompt_text;
    if (!chosen('storyboard')) delete result.analysis.storyboard_text;
    if (!chosen('creative_plan')) delete result.analysis.topic_ideas;
    if (!chosen('storyboard')) delete result.visual_evidence;
    if (!chosen('transcript')) delete result.transcript;
    if (!chosen('ocr')) delete result.ocr;
    if (format === 'txt') {
      const content = {
        transcript: () => job.transcript?.full_text || t('未识别到语音'),
        prompt: () => analysis.prompt_text || promptText(draft || analysis.prompt_bundle),
        storyboard: () => analysis.storyboard_text || (job.visual_evidence?.shots || []).map(shot => `${shot.start_ms / 1000}s (${t('近似')}) ${shot.scene}`).join('\n'),
        ocr: () => (job.ocr?.segments || []).map(segment => segment.text).join('\n') || t('未识别到画面文字'),
        creative_plan: () => (job.analysis?.topic_ideas || []).map(idea => [idea.title,idea.angle,idea.hook,...(idea.outline || [])].join('\n')).join('\n\n'),
      };
      const statusText = {failed:'未完成（阶段失败）',blocked:'依赖阶段未完成',pending:'等待处理',running:'正在处理',not_requested:'未选择'};
      return outputChoices.filter(({id}) => job.requested_outputs.includes(id)).map(({id,label}) =>
        `${t(label)}\n${status(id) === 'success' ? content[id]() : t(statusText[status(id)] || '结果状态未知，尚未完成')}`,
      ).join('\n\n');
    }
  }
  if (format === "txt") return promptText(draft || analysis.prompt_bundle);
  return JSON.stringify(result, null, 2);
}
