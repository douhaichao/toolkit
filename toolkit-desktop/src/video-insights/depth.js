import { outputStages } from './outputs.js';
export const analysisDepths = [
  { id: 'quick', label: '快速', description: '减少采样与输出篇幅，适合先看概要，通常耗时较短。' },
  { id: 'standard', label: '标准', description: '平衡采样数量与输出篇幅，适合日常分析。' },
  { id: 'deep', label: '深入', description: '增加采样与输出篇幅，适合细看镜头，通常耗时与费用更高。' },
];
const presets = {
  quick: { visualModel:'qwen-vl-plus', analysisModel:'qwen-turbo', maxFrames:4, ocrFrames:2, visualMaxEdge:768, ocrMaxEdge:1280, visualMaxTokens:3000, analysisMaxTokens:2500 },
  standard: { visualModel:'qwen-vl-plus', analysisModel:'qwen-turbo', maxFrames:8, ocrFrames:4, visualMaxEdge:768, ocrMaxEdge:1280, visualMaxTokens:4500, analysisMaxTokens:3500 },
  deep: { visualModel:'qwen-vl-max', analysisModel:'qwen-plus', maxFrames:14, ocrFrames:6, visualMaxEdge:960, ocrMaxEdge:1280, visualMaxTokens:7000, analysisMaxTokens:5000 },
};
export function depthPreset(depth = 'standard') {
  if (!presets[depth]) throw Error('不支持的分析深度，请重新选择');
  return { ...presets[depth] };
}
export function frameBudget(config, purpose = 'visual') {
  if (purpose === 'ocr')
    return { maxFrames: config.ocrFrames ?? 4, maxEdge: config.ocrMaxEdge ?? 1280 };
  return { maxFrames: config.maxFrames ?? 8, maxEdge: config.visualMaxEdge ?? 768 };
}
export function cyokRequiredModels(depth = 'standard', outputs) {
  const preset = depthPreset(depth);
  const stages = outputStages(outputs);
  return [
    ...((stages.includes('visual') || stages.includes('ocr')) ? [{ id: preset.visualModel, purpose: '关键帧画面理解 / 画面文字' }] : []),
    ...(stages.includes('asr') ? [{ id: 'fun-asr', purpose: '视频对白识别' }] : []),
    ...(stages.includes('analysis') ? [{ id: preset.analysisModel, purpose: '提示词 / 创作方案' }] : []),
  ];
}
export const depthLabel = depth => analysisDepths.find(x => x.id === (depth || 'standard'))?.label || depth;
