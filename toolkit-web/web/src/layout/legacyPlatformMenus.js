// Legacy /app navigation; the active /console workspace uses the API tool list.
// Keep the video-channel route invisible unless the server-confirmed level is SVIP.
export function legacyPlatformMenus(level, action) {
  return [
    ...(level === 'svip' ? [{ path: '/app/tool/video-download', title: '视频号' + action, platform: 'video-download' }] : []),
    { path: '/app/tool/xhs', title: '小红书' + action, platform: 'xhs' },
    { path: '/app/tool/douyin', title: '抖音' + action, platform: 'douyin' },
    { path: '/app/tool/bilibili', title: 'B站' + action, platform: 'bilibili' },
    { path: '/app/tool/kuaishou', title: '快手' + action, platform: 'kuaishou' },
  ]
}
