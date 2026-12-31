// 提示词里的 `@图N` 引用。口径与后端 app/tools/digital_human/shots.py 的 MENTION 一致：
// N 是附件在本次列表里的顺序（从 1 开始），服务端只认这个顺序。
export const MENTION = /@图(\d{1,3})/g
// 被移出列表的附件，其引用改成这个标记——不能悄悄删掉，也不能让它误指向别的图
export const REMOVED_MENTION = '@图?'
export const mentionText = n => `@图${n}`

export function insertMention(text, cursor, n) {
  const source = String(text || '')
  const at = Number.isInteger(cursor) ? Math.max(0, Math.min(cursor, source.length)) : source.length
  const token = mentionText(n)
  return { text: source.slice(0, at) + token + source.slice(at), cursor: at + token.length }
}

// 附件顺序从 before 变成 after（元素是附件 id）。用一次替换完成全部改写，
// 不会出现「先把 2 改成 3、再把 3 改成 4」的链式错位；移出的附件改成 REMOVED_MENTION。
export function remapMentions(text, before, after) {
  const position = new Map(after.map((id, i) => [id, i + 1]))
  return String(text || '').replace(MENTION, (token, n) => {
    const id = before[Number(n) - 1]
    if (id === undefined) return token // 本来就越界的引用原样保留，交给 invalidMentions 报出来
    return position.has(id) ? mentionText(position.get(id)) : REMOVED_MENTION
  })
}

export function invalidMentions(text, count) {
  const source = String(text || '')
  const bad = [...source.matchAll(MENTION)].filter(m => Number(m[1]) < 1 || Number(m[1]) > count).map(m => m[0])
  if (source.includes(REMOVED_MENTION)) bad.push(REMOVED_MENTION)
  return [...new Set(bad)]
}
