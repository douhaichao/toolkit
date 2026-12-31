import { ElMessage as Message, ElMessageBox as MessageBox, ElNotification as Notification } from 'element-plus'
import { t, locale } from './index.js'

function options(value) {
  if (typeof value === 'string') return t(value)
  if (!value || typeof value !== 'object' || value.__v_isVNode) return value
  const result = { ...value }
  for (const key of ['message', 'title', 'confirmButtonText', 'cancelButtonText', 'inputPlaceholder', 'inputErrorMessage']) {
    if (typeof result[key] === 'string') result[key] = t(result[key])
  }
  return result
}
function messageService(service) {
  const wrapped = (...args) => service(options(args[0]), ...args.slice(1))
  for (const type of ['success', 'warning', 'info', 'error', 'primary']) {
    wrapped[type] = (...args) => service[type](options(args[0]), ...args.slice(1))
  }
  wrapped.closeAll = (...args) => service.closeAll(...args)
  return wrapped
}
export const ElMessage = messageService(Message)
export const ElNotification = messageService(Notification)
export const ElMessageBox = (...args) => MessageBox(options(args[0]), ...args.slice(1))
for (const method of ['confirm', 'alert', 'prompt']) {
  ElMessageBox[method] = (message, title, opts) => {
    const defaults = locale.value === 'en' ? { confirmButtonText: 'OK', cancelButtonText: 'Cancel' } : { confirmButtonText: '确定', cancelButtonText: '取消' }
    if (title && typeof title === 'object') return MessageBox[method](t(message), { ...defaults, ...options(title) })
    return MessageBox[method](t(message), title ? t(title) : (locale.value === 'en' ? 'Notice' : '提示'), { ...defaults, ...options(opts) })
  }
}
ElMessageBox.close = (...args) => MessageBox.close(...args)
