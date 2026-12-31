import { confirmedDigitalHumanIdentity } from './identity.js'

// Intentionally process-memory only. Legacy browser credentials have no verified
// owner, so this adapter never reads, migrates, modifies or deletes them.
export function createWan3CredentialSession(identity = confirmedDigitalHumanIdentity) {
  const entries = new Map()
  const current = () => {
    const value = identity()
    if (!value?.confirmed || !value.token || !value.owner || !value.owner.split('|').at(-1)) throw Error('正在确认账号身份，请稍后配置数字人凭据')
    return value
  }
  const configure = ({ apiKey = '', workspaceId = '' }, expected = current()) => {
    const active = current()
    if (active.owner !== expected.owner || active.token !== expected.token) throw Error('账号身份已变化，请重新填写数字人凭据')
    const previous = entries.get(active.owner) || {}
    const next = { apiKey: apiKey.trim() || previous.apiKey, workspaceId: workspaceId.trim() || previous.workspaceId }
    if (!next.apiKey) throw Error('请为当前账号填写 Wan3 北京百炼 API Key')
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(next.workspaceId || '')) throw Error('北京业务空间 ID 仅支持 1–64 位字母、数字、下划线或短横线')
    entries.set(active.owner, next)
  }
  const read = () => {
    const value = entries.get(current().owner)
    if (!value) throw Error('请在模型设置为当前账号配置 Wan3 Key 和北京业务空间；重启应用后需重新填写，不会使用旧全局凭据')
    return { ...value }
  }
  const status = () => {
    const active = identity()
    if (!active?.confirmed || !active.token) return { configured: false, key_mask: '', workspace_mask: '' }
    const value = entries.get(active.owner)
    const mask = text => text?.length > 8 ? `****${text.slice(-4)}` : '****'
    return value ? { configured: true, key_mask: mask(value.apiKey), workspace_mask: mask(value.workspaceId) }
      : { configured: false, key_mask: '', workspace_mask: '' }
  }
  return { configure, read, status }
}

export const wan3CredentialSession = createWan3CredentialSession()
