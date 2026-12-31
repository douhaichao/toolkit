// Installers are not distributed with the source.
export const DESKTOP_DOWNLOADS = []

// value 与后端应用版本白名单、客户端检查更新时上报的 platform 保持一致。
export const APP_VERSION_PLATFORMS = [
  { value: 'windows', label: 'Windows' },
  { value: 'mac-M', label: 'macOS' },
  { value: 'android', label: 'Android' },
]

// 桌面端安装包只有 Windows / Mac 两个平台带「素材采集」（Android 不含）。
export const DESKTOP_DL_WORKBENCH_DOWNLOADS = DESKTOP_DOWNLOADS.filter((d) => d.key !== 'android')
