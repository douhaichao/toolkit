/** Display-only variant for our configured public OSS CDN. Never use for AI inputs or downloads. */
export function ossImageUrl(src) {
  if (typeof src !== 'string' || !src) return src
  let url
  try { url = new URL(src) } catch { return src }
  if (url.origin !== 'https://site.example.invalid' || url.username || url.password) return src
  // Signed URLs and existing OSS processing rules must retain their original path/query.
  if ([...url.searchParams.keys()].some((key) => key !== 'preset_retry')) return src
  if (url.pathname.endsWith('_webp.jpg') || !/\.(png|jpe?g|webp)$/i.test(url.pathname)) return src
  url.pathname += '_webp.jpg'
  return url.toString()
}
