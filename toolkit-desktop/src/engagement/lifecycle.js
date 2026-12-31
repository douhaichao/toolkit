// Separate lifecycle orchestration from platform I/O so account-switch races can be tested.
export function createEngagementSession({ getIdentity, invoke, configure, reset }) {
  let generation = 0
  let owner = null
  let pending = null
  let stopping = Promise.resolve()
  const identityKey = identity => JSON.stringify([identity.apiBase, identity.token])

  function revoke() {
    generation++
    owner = null
    pending = null
    reset()
    stopping = stopping.catch(() => {}).then(() => invoke('engagement_stop_sidecar'))
    return stopping
  }

  function ensure() {
    const identity = getIdentity()
    if (!identity.token) return Promise.reject(new Error('请先登录 Toolkit'))
    const key = identityKey(identity)
    if (owner !== null && owner !== key) revoke().catch(() => {})
    owner = key
    if (pending) return pending
    const current = generation
    function checkCurrent() {
      if (generation !== current || identityKey(getIdentity()) !== key) {
        throw new Error('互动会话已失效，请重新进入工作台')
      }
    }
    const work = (async () => {
      await stopping
      checkCurrent()
      const info = await invoke('engagement_ensure_sidecar', identity)
      checkCurrent()
      if (!info?.ready || !info.baseUrl || !info.sessionToken) throw new Error('互动服务尚未就绪')
      configure(info)
      return info
    })()
    pending = work
    work.finally(() => { if (pending === work) pending = null }).catch(() => {})
    return work
  }

  return { ensure, revoke }
}
