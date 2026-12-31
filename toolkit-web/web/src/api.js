import axios from 'axios'
import { locale, localePath, t as translate } from './i18n/index.js'
import { stripSiteLocale } from './site/localePaths.mjs'

const api = axios.create({ baseURL: '' })

api.interceptors.request.use((cfg) => {
  // Only requests explicitly scoped by digital-human execution carry this guard.
  // A prior task must never veto another session's login or unrelated requests.
  cfg.assertExecution?.()
  cfg.headers['Accept-Language'] = locale.value
  const t = localStorage.getItem('tk')
  if (t) cfg.headers.Authorization = 'Bearer ' + t
  return cfg
})

api.interceptors.response.use(
  (r) => r,
  (err) => {
    try { err.config?.assertExecution?.() }
    catch (identityError) { return Promise.reject(identityError) }
    if (err.response && err.response.status === 401) {
      localStorage.removeItem('tk')
      if (stripSiteLocale(location.pathname) !== '/login') location.href = localePath('/login')
    }
    return Promise.reject(err)
  }
)

export function apiErr(err, fallback = '请求失败') {
  return translate((err && err.response && err.response.data && err.response.data.detail) || fallback)
}

export default api
