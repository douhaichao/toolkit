// Local edits retain their original CAS baseline. Keys contain no bearer credentials.
export function createTemplateDraftStore(storage, scope, ownerId, projectId) {
  const prefix = `toolkit.templates.drafts.v1:${encodeURIComponent(JSON.stringify([scope, ownerId, projectId]))}:`
  let warning = ''
  return {
    load(id) {
      try {
        if (!storage) throw Error('storage unavailable')
        const value = JSON.parse(storage.getItem(prefix + id) || 'null')
        if (value && (value.base?.id !== id || value.base?.projectId !== projectId || !value.draft?.layout || !Number.isSafeInteger(value.projectRev))) throw Error('invalid draft')
        return value
      } catch { warning = '无法读取本机版式草稿，请保留当前编辑内容。'; return null }
    },
    save(id, value) {
      try { if (!storage) throw Error('storage unavailable'); storage.setItem(prefix + id, JSON.stringify(value)); warning = '' }
      catch { warning = '本机无法保存版式草稿（存储不可用或额度不足），请复制编辑内容后再离开。' }
    },
    clear(id) {
      try { if (!storage) throw Error('storage unavailable'); storage.removeItem(prefix + id); warning = '' }
      catch { warning = '无法清除本机旧草稿，下次打开请核对服务端最新版本。' }
    },
    warning() { return warning },
  }
}
