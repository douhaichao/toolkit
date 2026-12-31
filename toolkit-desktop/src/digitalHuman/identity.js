import { getBaseUrl, getToken } from '../config'
import { useUser } from '../store'

// A cached user id alone is not proof that the current token owns it.
export function confirmedDigitalHumanIdentity() {
  const user = useUser(), token = getToken(), apiOrigin = getBaseUrl(), proof = user.meSession
  const userId = user.me?.id
  if (!token || user.token !== token || userId == null || String(userId).trim() === ''
    || !proof || proof.token !== token || proof.apiOrigin !== apiOrigin || proof.userId !== userId) return null
  return { owner: `${apiOrigin}|${userId}`, token, confirmed: true }
}
