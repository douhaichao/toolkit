const KEY = 'xiats.creation.files.v1'
const mediaKind = name => /\.(png|jpe?g|webp|gif)$/i.test(name) ? 'image' : /\.(mp3|wav|m4a|aac|flac|ogg)$/i.test(name) ? 'audio' : /\.(mp4|m4v|mov|mkv|webm|avi)$/i.test(name) ? 'video' : null

export function createLocalAssetRegistry(storage, ownerId, uuid = () => crypto.randomUUID(), scope = '') {
  if (!/^[1-9]\d*$/.test(String(ownerId))) throw new Error('请先登录后选择素材。')
  const key = `${KEY}.${scope ? encodeURIComponent(scope) + '.' : ''}${ownerId}`
  function read() {
    const value = storage.getItem(key)
    if (!value) return { schema: 1, deviceRef: uuid(), files: {} }
    const state = JSON.parse(value)
    if (state.schema !== 1 || !state.deviceRef || !state.files) throw new Error('本机素材索引格式不兼容，请保留原文件。')
    return state
  }
  function exact(reference, entry) {
    return reference && entry && ['namespace', 'id', 'version', 'storage_scope', 'device_ref'].every(key => reference[key] === entry.reference[key])
  }
  return {
    deviceRef() { const state=read(); storage.setItem(key, JSON.stringify(state)); return state.deviceRef },
    rememberOutput(file) { return this.remember(file, { output: true, purpose: 'production' }) },
    remember(file, extra = {}) {
      const kind = mediaKind(file.name)
      if (!kind || !/^sha256:[0-9a-f]{64}$/.test(file.fingerprint) || !file.path || file.size <= 0) throw new Error('无法识别所选文件的类型或内容指纹。')
      const state = read(), hash = file.fingerprint.slice(7)
      const reference = { namespace: extra.output ? 'local_output' : 'local_media', id: `${extra.output ? 'output-' : ''}sha256-${hash}`, version: hash, storage_scope: 'local', device_ref: state.deviceRef }
      state.files[reference.id] = { reference, path: file.path, size: file.size, name: file.name, fingerprint: file.fingerprint, kind }
      storage.setItem(key, JSON.stringify(state))
      return { reference, name: file.name, kind, fingerprint: file.fingerprint, purpose: extra.purpose || 'reference', usage_note: extra.usage_note || '' }
    },
    resolve(reference) {
      const state = read(), entry = state.files[reference?.id]
      if (!exact(reference, entry)) throw new Error('此素材需在原设备重新定位，并核对同一份文件。')
      return { ...entry }
    },
    async verify(reference, inspect) {
      const entry = this.resolve(reference), actual = await inspect(entry.path)
      if (actual.fingerprint !== entry.fingerprint) throw new Error('文件内容已改变，请登记为新版本；原记录不会覆盖。')
      return { ...entry, size: actual.size }
    },
  }
}
