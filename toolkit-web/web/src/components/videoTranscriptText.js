import { t } from '../i18n/index.js'
export function formatTimestamp(value) {
  const ms = Math.max(0, Number(value) || 0)
  const hours = Math.floor(ms / 3600000)
  const minutes = Math.floor(ms / 60000) % 60
  const seconds = Math.floor(ms / 1000) % 60
  const millis = Math.floor(ms % 1000)
  const clock = `${String(minutes).padStart(2,'0')}:${String(seconds).padStart(2,'0')}.${String(millis).padStart(3,'0')}`
  return hours ? `${String(hours).padStart(2,'0')}:${clock}` : clock
}

export function transcriptToTxt(result = {}) {
  const noSpeech = result.outcome === 'no_speech'
  const fullText = noSpeech ? t('未识别到清晰对白') : String(result.full_text || '')
  const rows = (result.segments || []).map(row =>
    `[${formatTimestamp(row.start_ms)} - ${formatTimestamp(row.end_ms)}] ${String(row.text || '').trim()}`,
  ).filter(Boolean)
  return `${t('视频对白')}\r\n\r\n${t('全文')}\r\n${fullText}\r\n\r\n${t('时间轴')}\r\n${rows.join('\r\n')}${rows.length ? '\r\n' : ''}`
}
