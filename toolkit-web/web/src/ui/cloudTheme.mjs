// Keep the approved Web refresh separate from tools, administration and other clients.
export function usesCloudTheme(path) {
  const normalized = path.toLowerCase().replace(/^\/en(?=\/|$)/, '').replace(/\/+$/, '') || '/'
  return ['/', '/pricing', '/login', '/open-platform', '/console/open', '/console', '/console/video-insights'].includes(normalized)
    || /^\/console\/ai(?:\/|$)/.test(normalized)
}
