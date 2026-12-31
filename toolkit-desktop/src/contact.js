// 联系方式 —— 桌面端唯一一份口径，Home 的联系卡与「设置 · 关于」都读这里。
//
// 微信号与二维码要和网页端 `web/src/views/Home.vue` 的 WECHAT_ID / `/contact-wechat.png`
// 保持一致：二维码 `src/assets/contact-wechat.png` 与网页端 `web/public/contact-wechat.png`、
// 移动端 `assets/contact-wechat.png` **是同一个文件**（md5 d671ff98…）。换码要三端一起换，
// 别只换一处 —— 用户在哪个端扫到的都得是同一个客服。
const qrUrl = ''
const whatsAppQr = ''

export const WECHAT_ID = ''
export const CONTACT_EMAIL = ''
export const CONTACT_QR = qrUrl
export const WHATSAPP_QR = whatsAppQr

/**
 * 复制文本到剪贴板。Tauri 的 WebView 里 navigator.clipboard 可用（全站都这么复制），
 * 但无焦点/无权限时会抛，调用方据返回值决定提示成功还是「请手动复制」。
 */
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch (_) {
    return false
  }
}
