// Tiny, bundled first-frame covers. The MP4 originals stay on OSS.
const video01 = ''
const video02 = ''
const video03 = ''
const video04 = ''
const video05 = ''

const videoPosters = Object.freeze({
  'video-01': video01,
  'video-02': video02,
  'video-03': video03,
  'video-04': video04,
  'video-05': video05,
})

export function presetPosterUrl(row) {
  if (row?.kind === 'actor' && row.version === 'v1') {
    return videoPosters[row.id] || row.poster_url || ''
  }
  return row?.poster_url || ''
}
