// 本地语音转写（在用户本机的 WebView 里跑 Whisper，不占服务器）。
// 流程：取视频字节 → Web Audio 解码 + 混单声道 + 重采样到 16kHz → 交给 Worker 跑 Whisper。

let worker = null
function getWorker() {
  if (!worker) {
    worker = new Worker(new URL('./asrWorker.js', import.meta.url), { type: 'module' })
  }
  return worker
}

// 把任意音频/视频字节解码成 16kHz 单声道 Float32Array（Whisper 要求）。
async function decodeTo16kMono(url) {
  const resp = await fetch(url)
  if (!resp.ok) throw new Error('读取视频失败：HTTP ' + resp.status)
  const buf = await resp.arrayBuffer()
  const Ctx = window.AudioContext || window.webkitAudioContext
  if (!Ctx) throw new Error('当前环境不支持音频解码（AudioContext 不可用）')
  const ctx = new Ctx()
  let decoded
  try {
    decoded = await ctx.decodeAudioData(buf)
  } catch (e) {
    ctx.close()
    throw new Error('无法解码该视频的音轨（格式不支持？建议用 mp4/mov）')
  }
  const len = decoded.length
  const numCh = decoded.numberOfChannels
  // 混成单声道
  const mono = new Float32Array(len)
  for (let c = 0; c < numCh; c++) {
    const ch = decoded.getChannelData(c)
    for (let i = 0; i < len; i++) mono[i] += ch[i] / numCh
  }
  const target = 16000
  if (decoded.sampleRate === target) { ctx.close(); return mono }
  // 重采样到 16kHz（OfflineAudioContext 渲染）
  const outLen = Math.max(1, Math.round(len * target / decoded.sampleRate))
  const offline = new OfflineAudioContext(1, outLen, target)
  const b = offline.createBuffer(1, len, decoded.sampleRate)
  b.copyToChannel(mono, 0)
  const src = offline.createBufferSource()
  src.buffer = b
  src.connect(offline.destination)
  src.start()
  const rendered = await offline.startRendering()
  ctx.close()
  return rendered.getChannelData(0)
}

// 转写：url=可取到视频字节的地址（如带 token 的预览 blob URL）。
// onProgress(msg) 回报阶段文案；options.model / options.language 可选。
export async function transcribe(url, onProgress, options = {}) {
  const { model = 'Xenova/whisper-base', language = 'chinese' } = options
  onProgress && onProgress('正在准备音频…')
  const audio = await decodeTo16kMono(url)
  const w = getWorker()
  return new Promise((resolve, reject) => {
    const handler = (ev) => {
      const d = ev.data || {}
      if (d.type === 'progress') {
        if (d.stage === 'download') onProgress && onProgress(`首次下载模型 ${d.pct}%…`)
        else if (d.stage === 'ready') onProgress && onProgress('模型就绪，开始转写…')
        else if (d.stage === 'transcribing') onProgress && onProgress('本机转写中…')
      } else if (d.type === 'result') {
        w.removeEventListener('message', handler)
        resolve(d.text || '')
      } else if (d.type === 'error') {
        w.removeEventListener('message', handler)
        reject(new Error(d.message || '本地转写失败'))
      }
    }
    w.addEventListener('message', handler)
    // 转移 buffer，避免大数组拷贝
    w.postMessage({ audio, model, language }, [audio.buffer])
  })
}
