export function insightHistoryTimestamp(value) {
  if (!value) return null
  const text = String(value).trim().replace(' ','T')
  // Older server rows omit the timezone but still store UTC.
  const timestamp = Date.parse(/[zZ]|[+-]\d{2}:?\d{2}$/.test(text) ? text : `${text}Z`)
  return Number.isFinite(timestamp) ? timestamp : null
}

export function insightHistoryPage(jobs, requestedPage = 1) {
  const recent = [...jobs].sort((a,b) => (
    (insightHistoryTimestamp(b.created_at) ?? -Infinity) - (insightHistoryTimestamp(a.created_at) ?? -Infinity)
    || String(b.id).localeCompare(String(a.id),'en',{numeric:true})
  )).slice(0,30)
  const pageCount = Math.max(1,Math.ceil(recent.length / 10))
  const page = Math.min(pageCount,Math.max(1,Math.trunc(Number(requestedPage)) || 1))
  return {rows:recent.slice((page - 1) * 10,page * 10),page,pageCount,total:recent.length}
}
