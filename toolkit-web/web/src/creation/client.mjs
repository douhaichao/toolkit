const BASE = '/api/v1/creation'
const REFERENCE_FIELDS = ['namespace', 'id', 'version', 'storage_scope', 'device_ref', 'kind', 'status']

export function cleanReference(reference) {
  if (!reference) return null
  return Object.fromEntries(REFERENCE_FIELDS.filter(key => reference[key] !== undefined).map(key => [key, reference[key]]))
}

function cleanProject(body) {
  const result = { ...body }
  if (body.references) result.references = body.references.map(cleanReference)
  if ('selected_ref' in body) result.selected_ref = cleanReference(body.selected_ref)
  return result
}

export function creationError(error, fallback = '保存失败，请保留当前内容后重试。') {
  const detail = error?.response?.data?.detail ?? error?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map(row => row.msg || '请检查输入内容').join('；')
  if (detail?.code === 'revision_conflict') return '这份内容已在其他位置更新。你的编辑仍保留，请重新载入后合并或另存。'
  if (detail?.message) return detail.message
  if (error?.status === 409 || error?.response?.status === 409) return '记录已经更新，或这次操作与上次保存内容不同。请核实原记录后重试。'
  return error?.message || fallback
}

// request returns an HTTP body, never an Axios response. Both client adapters
// retain their existing authentication/transport and normalize at this boundary.
export function createCreationClient(request) {
  async function call(method, path, body, query) {
    const response = await request(method, path, body, query)
    if (response?.code !== 0) throw new Error(response?.message || '服务返回了无法识别的结果，请刷新后重试。')
    return response.data
  }
  return {
    listProjects: query => call('GET', `${BASE}/projects`, undefined, query),
    getProjectActivity: id => call('GET', `${BASE}/projects/${id}/activity`),
    getProject: id => call('GET', `${BASE}/projects/${id}`),
    createProject: body => call('POST', `${BASE}/projects`, cleanProject(body)),
    getProjectOperation: id => call('GET', `${BASE}/operations/${encodeURIComponent(id)}`),
    updateProject: (id, body) => call('PATCH', `${BASE}/projects/${id}`, cleanProject(body)),
    archiveProject: (id, rev, archived = true) => call('POST', `${BASE}/projects/${id}/${archived ? 'archive' : 'restore'}`, { expected_rev: rev }),
    listAssets: query => call('GET', `${BASE}/assets`, undefined, query),
    registerAsset: body => call('POST', `${BASE}/assets`, { ...body, reference: cleanReference(body.reference) }),
    updateAsset: (id, body) => call('PATCH', `${BASE}/assets/${id}`, body),
    assetImpact: id => call('GET', `${BASE}/assets/${id}/impact`),
    async listExistingAssets(source = 'dh_asset') {
      const paths = { dh_asset: '/api/dh/assets', media_asset: '/api/video-rewrite/assets', voice_profile: '/api/voice-library' }
      if (!paths[source]) throw new Error('未知素材来源')
      const body = await request('GET', paths[source], undefined, { limit: 100 })
      return (body.rows || []).map(row => ({ ...row, namespace: source, name: row.name || row.filename || '未命名素材' }))
    },
    listScripts: (projectId, options = {}) => call('GET', '/api/v1/script/docs', undefined, { projectId, limit: 100, ...options }),
    importScript: body => call('POST', '/api/v1/script/imports', body),
    listLegacyScriptSources: (namespace, options = {}) => call('GET', '/api/v1/script/legacy-sources', undefined, { namespace, ...options }),
    previewLegacyScriptSource: (namespace, id) => call('GET', `/api/v1/script/legacy-sources/${encodeURIComponent(namespace)}/${id}`),
    getScript: id => call('GET', `/api/v1/script/docs/${id}`),
    getScriptVersion: (projectId, docId, versionId) => call('GET', `/api/v1/script/versions/${versionId}`, undefined, { projectId, docId }),
    createScript: body => call('POST', '/api/v1/script/docs', body),
    listScriptVersions: id => call('GET', `/api/v1/script/docs/${id}/versions`, undefined, { limit: 100 }),
    saveScriptVersion: (id, body) => call('POST', `/api/v1/script/docs/${id}/versions`, body),
    selectScriptVersion: (id, body) => call('POST', `/api/v1/script/docs/${id}/select`, body),
    archiveScript: (id, body) => call('POST', `/api/v1/script/docs/${id}/archive`, body),
    getScriptOperation: id => call('GET', `/api/v1/script/operations/${encodeURIComponent(id)}`),
  }
}

export const PLATFORM_CHOICES = [
  { id: 'xiaohongshu', label: '小红书' }, { id: 'douyin', label: '抖音' },
  { id: 'bilibili', label: 'B站' }, { id: 'kuaishou', label: '快手' },
]

export const REFERENCE_LABELS = {
  gen_history: '生成历史', edit_project: '剪辑工程', ad_project: '广告工程',
  media_asset: '视频素材', dh_asset: '数字人素材', voice_profile: '音色',
  creation_template_asset: '版式图片', analysis_correction: '校对记录', analysis_candidate: '改编候选', creation_asset: '素材目录', video_insight: '视频理解', local_media: '本机素材',
  local_generation: '本机生成', local_insight: '本机分析', local_output: '本机成片', local_receipt: '本机发布记录',
}

export const AVAILABILITY_LABELS = {
  available: '可用', changed: '来源版本已变化', missing: '原记录不可访问', expired: '已过期',
  device_required: '需在原设备核对', archived: '已归档', version_changed: '来源版本已变更',
}
