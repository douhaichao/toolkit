export const SCHEMA_VERSION=1
export const MAX_PAGES=8
export function clone(value){return JSON.parse(JSON.stringify(value))}
export function movePage(layout,index,delta){const next=clone(layout),target=index+delta;if(target<0||target>=next.pages.length)return next;const [page]=next.pages.splice(index,1);next.pages.splice(target,0,page);return next}
export function removePage(layout,index){if(layout.pages.length<=1)throw new Error('至少保留一页');const next=clone(layout);next.pages.splice(index,1);return next}
export function addPage(layout,index=0){if(layout.recipeId!=='text-cards'||layout.pages.length>=MAX_PAGES)throw new Error('此配方不能再添加页面');const next=clone(layout),page=clone(next.pages[index]);page.id='page_'+String(globalThis.crypto?.randomUUID?.()||Date.now()).replaceAll('-','').slice(0,24);for(const e of page.elements)if(e.type==='text'&&e.role!=='label')e.text='';next.pages.push(page);return next}
export function layoutIssues(layout){const issues=[];if(layout.schemaVersion!==1)return ['未知版式版本，不能编辑'];if(!layout.pages?.length||layout.pages.length>8)issues.push('页面数量应为 1 至 8');for(const p of layout.pages||[])for(const e of p.elements||[]){if(!['text','image','logo'].includes(e.type))issues.push(`${p.id}/${e.id}：不支持的元素`);if(e.x<0||e.y<0||e.width<16||e.height<16||e.x+e.width>layout.width||e.y+e.height>layout.height)issues.push(`${p.id}/${e.id}：区域超出画布`)}return issues}
