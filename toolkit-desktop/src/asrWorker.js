// 本地语音转写 Worker：在 WebView 里用 transformers.js 跑 Whisper（不占服务器）。
// 主线程负责把视频音频解码成 16kHz 单声道 Float32Array 传进来；这里只做模型加载 + 推理。
import { pipeline, env } from '@huggingface/transformers'
// ONNX Runtime 的 wasm 引擎随应用打包：transformers.js 默认从 cdn.jsdelivr.net 取，国内直连常连不上。
import ortWasmUrl from '../node_modules/@huggingface/transformers/dist/ort-wasm-simd-threaded.jsep.wasm?url'
import ortMjsUrl from '../node_modules/@huggingface/transformers/dist/ort-wasm-simd-threaded.jsep.mjs?url'

// 只用远程模型（首次下载后浏览器缓存，之后离线）。
env.allowLocalModels = false

// 模型来源按顺序尝试：先魔搭 ModelScope（国内可直连、带 CORS，托管同名 Xenova 仓库，分支叫 master），
// 不通再回落 huggingface.co。不要用 hf-mirror：它对 resolve 路径 308 跳回 huggingface.co。
const MODEL_HOSTS = [
  { name: '魔搭 ModelScope', remoteHost: 'https://www.modelscope.cn/models/', remotePathTemplate: '{model}/resolve/master/' },
  { name: 'HuggingFace', remoteHost: 'https://huggingface.co/', remotePathTemplate: '{model}/resolve/{revision}/' },
]

// Tauri WebView 默认非「跨域隔离」，没有 SharedArrayBuffer——强制单线程 ORT（用非线程版 wasm），
// 否则多线程 wasm 会因缺 SharedArrayBuffer 报错（下载成功、一到推理就崩）。
try {
  env.backends.onnx.wasm.numThreads = 1
  env.backends.onnx.wasm.proxy = false
  env.backends.onnx.wasm.wasmPaths = { wasm: ortWasmUrl, mjs: ortMjsUrl }
} catch (_) { /* 某些版本结构不同，忽略即可 */ }

let transcriber = null
let loadedModel = ''

async function getTranscriber(model) {
  if (transcriber && loadedModel === model) return transcriber
  const failures = []
  for (const host of MODEL_HOSTS) {
    env.remoteHost = host.remoteHost
    env.remotePathTemplate = host.remotePathTemplate
    try {
      transcriber = await pipeline('automatic-speech-recognition', model, {
        // 首次会下载模型分片；把进度回报主线程
        progress_callback: (p) => {
          if (p.status === 'progress') {
            self.postMessage({ type: 'progress', stage: 'download',
              file: p.file || '', pct: Math.round(p.progress || 0) })
          } else if (p.status === 'ready') {
            self.postMessage({ type: 'progress', stage: 'ready' })
          }
        },
      })
      loadedModel = model
      return transcriber
    } catch (e) {
      failures.push(`${host.name}：${String((e && e.message) || e)}`)
    }
  }
  throw new Error(failures.join('；'))
}

self.onmessage = async (ev) => {
  const { audio, model, language } = ev.data
  // 1) 加载/下载模型（首次联网从 huggingface.co 下，之后缓存）
  let t
  try {
    t = await getTranscriber(model || 'Xenova/whisper-base')
  } catch (e) {
    const raw = String((e && e.message) || e)
    self.postMessage({
      type: 'error',
      message: '识别模型下载失败（魔搭 ModelScope 与 HuggingFace 都连不上），请检查网络后重试。原始错误：' + raw,
    })
    return
  }
  // 2) 转写
  try {
    self.postMessage({ type: 'progress', stage: 'transcribing' })
    const out = await t(audio, {
      chunk_length_s: 30,          // 长音频分块，降内存
      stride_length_s: 5,
      task: 'transcribe',
      language: language || undefined,   // 指定语种（如 chinese）更准；留空自动检测
      return_timestamps: false,
    })
    const text = (Array.isArray(out) ? out.map((o) => o.text).join('') : out.text) || ''
    self.postMessage({ type: 'result', text: text.trim() })
  } catch (e) {
    self.postMessage({ type: 'error', message: '转写失败：' + String((e && e.message) || e) })
  }
}
