// 平台 SK 消耗上报（事前记账 + 风控放行）：凡是动用「平台内置 Key」的功能（在线语音识别 /
// TTS 配音 / 声音复刻 / 对口型合成），发起云调用前必须先过这里——服务端记一笔账并判定放行；
// 被风控限制 / 超每日上限时返回 denied，本模块抛错（携带原因），业务层不得再调云。
// BYOK 功能（文生视频等，用户自己的 Key）不经此处。
//
// 容错：上报接口网络异常（后端挂了/断网）时放行不阻塞——这些功能本身要联网调阿里云，
// 真断网后续调用自会失败；上报只在「后端明确说不行」（allowed=false）时拦截。

import { api } from './api'

// feature: asr_cloud | tts | voice_enroll | retalk（与后端 sk_usage.FEATURES 对齐）
// units: 用量（asr_cloud/retalk=秒，tts=字符数，voice_enroll=次）
export async function reportSkUsage({ feature, model = '', units = 0, note = '' }) {
  let r
  try {
    r = await api.post('/api/sk-usage/report', { feature, model, units: Number(units) || 0, note })
  } catch (_) {
    return   // 上报通道异常：放行（见文件头注释）
  }
  if (r && r.allowed === false) {
    throw new Error(r.reason || '平台 AI 能力使用受限，请联系客服')
  }
}
