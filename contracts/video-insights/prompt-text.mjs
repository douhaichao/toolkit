export const orderedShots = p => [...(p?.shots || [])].sort((a,b)=>a.start_ms-b.start_ms);
export const shotTitle = (s,i) => `镜头 ${i+1} · 约 ${s.start_ms/1000}–${s.end_ms/1000} 秒`;
export function promptNotes(p) {
  const notes = [...(p?.overall?.creative_additions || []).map(x=>`创作补充：${x}`)];
  orderedShots(p).forEach((s,i)=>{
    notes.push(...(s.creative_additions || []).map(x=>`镜头 ${i+1} 创作补充：${x}`));
    notes.push(...(s.limitations || []).map(x=>`镜头 ${i+1}：${x}`));
  });
  if(p?.negative_prompt) notes.push(`避免事项：${p.negative_prompt}`);
  return [...new Set([...notes,...(p?.limitations || [])].filter(x=>typeof x==='string' && x.trim()))];
}
export function promptText(p) {
  const parts = [];
  if(p?.overall?.text) parts.push(`整体生成提示词\n${p.overall.text}`);
  const shots=orderedShots(p);
  if(shots.length) parts.push('分镜提示词\n'+shots.map((s,i)=>`${shotTitle(s,i)}\n${s.text || ''}`).join('\n\n'));
  const notes=promptNotes(p);
  if(notes.length) parts.push('补充说明\n'+notes.join('\n'));
  return parts.join('\n\n');
}
