export const outputChoices = [
  {id:'transcript', label:'对白转写'}, {id:'prompt', label:'视频提示词'},
  {id:'storyboard', label:'分镜分析'}, {id:'ocr', label:'画面文字'},
  {id:'creative_plan', label:'创作方案'},
];
export function normalizeOutputs(outputs) {
  if (outputs == null) return null;
  if (!Array.isArray(outputs) || !outputs.length || outputs.some(id => !outputChoices.some(choice => choice.id === id)))
    throw Error('请至少选择一项有效的输出');
  return [...new Set(outputs)].sort();
}
export function outputStages(outputs, withOcr = false) {
  const selected = normalizeOutputs(outputs);
  if (!selected) return ['visual','asr', ...(withOcr ? ['ocr'] : []), 'analysis'];
  return ['visual','asr','ocr','analysis'].filter(stage => selected.some(output => ({
    transcript:['asr'], storyboard:['visual'], prompt:['visual','analysis'],
    ocr:['ocr'], creative_plan:['visual','analysis'],
  })[output].includes(stage)));
}
export function outputStatuses(outputs, stages, jobStatus = 'pending') {
  return Object.fromEntries(outputChoices.map(({id:output}) => {
    if (!(outputs || []).includes(output)) return [output, 'not_requested'];
    const states = outputStages([output]).map(stage => stages[stage]?.status || 'pending');
    let status = 'pending';
    if (states.every(state => state === 'success')) status = 'success';
    else if (states.includes('failed')) status = states.length > 1 && states[0] === 'failed' ? 'blocked' : 'failed';
    else if (states.includes('running')) status = 'running';
    else if (['success','partial_success','failed'].includes(jobStatus)) status = 'blocked';
    return [output, status];
  }));
}
export function requiresCyokKey(input) {
  if (input.requested_outputs == null) return true;
  return outputStages(input.requested_outputs).some(stage => stage !== 'asr' || input.artifact_manifest?.audio_state !== 'no_audio');
}
