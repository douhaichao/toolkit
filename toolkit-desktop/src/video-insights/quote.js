import { depthLabel } from './depth.js';
import { t } from '../i18n/index.js';
const labels = {
  visual: '画面与动作分析', asr: '对白识别',
  ocr: '画面文字识别', analysis: '分析与提示词生成',
};
const valid = value => typeof value === 'number' && Number.isFinite(value) && value >= 0;
const money = value => valid(value) ? `¥${value.toFixed(2)}` : t('待确认');

export function quoteLines(quote, local) {
  const attachment = quote.attachment_max ?? quote.attachment_max_total;
  if (local) return [
    t('分析深度：{depth}', { depth: t(quote.analysis_depth_label || depthLabel(quote.analysis_depth)) }),
    t('平台附件费用上限：{amount}', { amount: money(attachment) }),
    t('模型调用由你的百炼账户另行计费，不包含在上述金额中，实际费用以百炼账单为准。'),
    t('确认后开始媒体准备及本机分析；供应商调用可能在客户端退出后继续计费。'),
  ];
  const lines = [t('分析深度：{depth}', { depth: t(quote.analysis_depth_label || depthLabel(quote.analysis_depth)) }), t('模型费用上限：{amount}', { amount: money(quote.max_total) })];
  for (const row of Array.isArray(quote.stages) ? quote.stages : []) {
    lines.push(t('{stage}：最多 {amount}', { stage: t(labels[row.stage] || '其他分析阶段'), amount: money(row.max_cost ?? row.hold) }));
  }
  lines.push(t('附件费用上限：{amount}（按附件额度规则结算）', { amount: money(attachment) }));
  if (valid(quote.max_total) && valid(attachment))
    lines.push(t('本次平台费用合计上限：{amount}', { amount: money(quote.max_total + attachment) }));
  lines.push(t('以上为费用上限，并非最终扣款；模型阶段按实际用量结算，多余预扣退回。'));
  lines.push(t('失败阶段退回未结算预扣，已成功阶段仍计费。点击“确认并开始”后才创建分析任务。'));
  return lines;
}
