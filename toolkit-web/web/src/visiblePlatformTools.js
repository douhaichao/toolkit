// /api/tools is identity-scoped, but an already-loaded list must also react to
// an SVIP downgrade before the next API refresh.
export function visiblePlatformTools(tools, userLevel) {
  return tools.filter(tool => tool.id !== 'video-download' || userLevel === 'svip')
}
