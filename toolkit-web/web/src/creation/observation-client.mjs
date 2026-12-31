const BASE = '/api/v1/content-observation'
export const OBSERVATION_PLATFORMS = [
  { id: 'douyin', label: '抖音' }, { id: 'xiaohongshu', label: '小红书' },
  { id: 'bilibili', label: 'B站' }, { id: 'kuaishou', label: '快手' },
]
export function createObservationClient(request) {
  async function call(method, path, body, query) {
    const response = await request(method, BASE + path, body, query)
    if (response?.code !== 0) throw new Error(response?.message || '观察服务返回异常，请保留输入后重试。')
    return response.data
  }
  return {
    metrics: () => call('GET', '/metrics'),
    template: () => call('GET', '/template'),
    listObservations: (id, query) => call('GET', `/projects/${id}/observations`, undefined, query),
    saveObservation: (id, body) => call('POST', `/projects/${id}/observations`, body),
    correctObservation: (id, body) => call('PATCH', `/observations/${id}`, body),
    observationHistory: id => call('GET', `/observations/${id}/history`),
    exportObservations: id => call('GET', `/projects/${id}/export`),
    previewImport: (id, body) => call('POST', `/projects/${id}/imports/preview`, body),
    importRows: (id, body) => call('POST', `/projects/${id}/imports`, body),
    listImports: id => call('GET', `/projects/${id}/imports`),
    getReview: id => call('GET', `/projects/${id}/review`),
    saveReview: (id, body) => call('PUT', `/projects/${id}/review`, body),
    reviewHistory: id => call('GET', `/projects/${id}/review/history`),
    derivationSources:id=>call('GET', `/projects/${id}/derive/sources`),
    scriptVersions:(id,docId)=>call('GET', `/projects/${id}/derive/scripts/${docId}/versions`),
    origin:id=>call('GET', `/projects/${id}/origin`),
    previewDerive: (id, body) => call('POST', `/projects/${id}/derive/preview`, body),
    derive: (id, body) => call('POST', `/projects/${id}/derive`, body),
    operation: id => call('GET', `/operations/${encodeURIComponent(id)}`),
  }
}
export function displayValue(row) {
  return row.valueState === 'reported' ? String(row.value) : row.valueState === 'unavailable' ? '不可获取' : '未获取'
}
export function comparisonGroups(rows) {
  const groups = new Map()
  for (const row of rows) {
    const duration = row.statisticKind === 'interval' ? new Date(row.windowEnd) - new Date(row.windowStart) : null
    const key = JSON.stringify([row.platform, row.subjectScope, row.subjectRef, row.metricKey, row.definitionVersion, row.unit, row.statisticKind, duration])
    if (!groups.has(key)) groups.set(key, { key, rows: [] })
    groups.get(key).rows.push(row)
  }
  return [...groups.values()].map(group => ({ ...group, rows: [...group.rows].sort((a, b) => new Date(a.observedAt) - new Date(b.observedAt)) }))
}
export function contentIdFromUrl(platform, value) {
  const routes = {
    douyin: ['douyin.com', /^\/video\/(\d{5,30})\/?$/],
    xiaohongshu: ['xiaohongshu.com', /^\/(?:explore|discovery\/item)\/([a-fA-F0-9]{24})\/?$/],
    bilibili: ['bilibili.com', /^\/video\/(BV[A-Za-z0-9]{10}|av\d+)\/?$/],
    kuaishou: ['kuaishou.com', /^\/short-video\/([A-Za-z0-9_-]{5,80})\/?$/],
  }
  try {
    const url = new URL(value), [host, pattern] = routes[platform]
    if (url.protocol !== 'https:' || ![host, `www.${host}`].includes(url.hostname) || url.username || url.password || url.port) return ''
    return url.pathname.match(pattern)?.[1] || ''
  } catch { return '' }
}
export function createIntentStore(storage, ownerId, projectId) {
  const key = `toolkit.observation.intents.v1:${encodeURIComponent(ownerId)}:${projectId}`
  let entries = {}, warning=''
  try { entries = JSON.parse(storage?.getItem(key) || '{}') } catch { entries = {} }
  function persist() { try { if(!storage)throw Error('unavailable');storage.setItem(key, JSON.stringify(entries));warning='' } catch { warning='浏览器无法持久保存原请求，本页仍可恢复；请确认操作结果后再关闭页面。' } }
  return {
    begin(kind, payload) {
      const serialized = JSON.stringify(payload)
      const saved = entries[kind]
      if (saved) {
        if (saved.serialized !== serialized) throw new Error('上次操作结果尚未确认，请先恢复原请求；当前输入仍保留。')
        return structuredClone(saved.body)
      }
      const operationId = globalThis.crypto?.randomUUID?.() || `obs_${Date.now()}_${Math.random().toString(36).slice(2)}`
      const body = { ...JSON.parse(serialized), operationId }
      entries[kind] = { kind, serialized, body }
      persist()
      return structuredClone(body)
    },
    complete(kind) { delete entries[kind]; persist() },
    pending() { return structuredClone(Object.values(entries)) },
    warning(){return warning},
  }
}

export function createObservationDraftStore(storage,ownerId,projectId){
  const key=`toolkit.observation.draft.v1:${encodeURIComponent(ownerId)}:${projectId}`
  let warning=''
  return {read(){try{const value=JSON.parse(storage?.getItem(key)||'null');return value&&typeof value==='object'?value:null}catch{warning='当前浏览器无法恢复本地草稿。';return null}},save(value){try{if(!storage)throw Error('unavailable');storage.setItem(key,JSON.stringify(value));warning=''}catch{warning='浏览器无法持久保存草稿，请先完成保存或复制重要文字，再关闭页面。'}},warning(){return warning}}
}
