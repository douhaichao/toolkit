const PRESET_BASE = 'https://site.example.invalid/xiats/presets/dh/v1/video/'

function validate(row) {
  const number = /^video-(0[1-5])$/.exec(String(row?.id || ''))?.[1]
  if (!number || row.kind !== 'actor' || row.version !== 'v1') throw Error('预设编号或版本不可用')
  if (row.url !== `${PRESET_BASE}${number}.mp4`) throw Error('预设地址不可信')
  if (!Number.isSafeInteger(row.size) || row.size <= 0 || !/^[a-f0-9]{64}$/i.test(row.sha256 || '')) {
    throw Error('预设校验信息不完整')
  }
}

async function matches(path, row, invoke) {
  const file = await invoke('creation_inspect_file', { path })
  return Number(file.size) === row.size &&
    String(file.fingerprint || '').toLowerCase() === `sha256:${row.sha256.toLowerCase()}`
}

// Only a caller-confirmed video is downloaded. The existing CYOK path receives a
// verified local copy; media bytes never enter the installer or JavaScript IPC.
export async function cacheCuratedVideo(row, { appDataDir, join, invoke, nonce = () => `${Date.now()}` }) {
  validate(row)
  const dir = await join(await appDataDir(), 'dh-presets', row.version)
  const destination = await join(dir, `${row.id}.mp4`)
  try {
    if (await matches(destination, row, invoke)) return destination
  } catch (_) { /* absent or damaged cache; download a fresh copy */ }

  const temporary = await join(dir, `${row.id}-${nonce()}.part`)
  try {
    await invoke('download_file', { url: row.url, token: '', dest: temporary })
    if (!(await matches(temporary, row, invoke))) throw Error('预设视频校验失败，请重试')
    await invoke('copy_file', { src: temporary, dest: destination })
    if (!(await matches(destination, row, invoke))) throw Error('预设视频校验失败，请重试')
    return destination
  } catch (error) {
    try { await invoke('delete_media', { path: destination }) } catch (_) { /* no promoted file */ }
    throw error
  } finally {
    try { await invoke('delete_media', { path: temporary }) } catch (_) { /* no temp file */ }
  }
}
