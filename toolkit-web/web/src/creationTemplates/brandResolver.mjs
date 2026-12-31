export const STYLE_FIELDS=['background','titleColor','bodyColor','accentColor','fontId','titleSize','bodySize','logoRef']
export function resolveBrand(defaults,brand={},overrides={}){const result={...defaults};for(const layer of [brand,overrides])for(const key of STYLE_FIELDS)if(key in layer&&(layer[key]!==null||key==='logoRef'))result[key]=layer[key];return result}
export function brandDiff(before,after){return STYLE_FIELDS.filter(key=>JSON.stringify(before[key])!==JSON.stringify(after[key])).map(field=>({field,before:before[field],after:after[field]}))}
export const STYLE_LABELS={background:'背景色',titleColor:'标题色',bodyColor:'正文色',accentColor:'强调色',fontId:'字体',titleSize:'标题字号',bodySize:'正文字号',logoRef:'频道 Logo',subtitle:'字幕样式',voiceRef:'声音选择'}
