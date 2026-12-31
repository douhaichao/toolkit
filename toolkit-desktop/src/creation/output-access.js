import { t } from '../i18n/index.js'
import { canonicalJson } from '../../../toolkit-web/web/src/creation/generation-attempts.mjs'
import { fetch } from '@tauri-apps/plugin-http'
import { invoke } from '@tauri-apps/api/core'
import { open } from '@tauri-apps/plugin-dialog'
import { useUser } from '../store'
import { getBaseUrl, getToken } from '../config'
import { createLocalAssetRegistry } from './local-assets.mjs'
import { createFileAccess, extensionFromMime } from '../../../toolkit-web/web/src/creation/file-access.mjs'
import { exportDeliveryFiles } from '../../../toolkit-web/web/src/creation/output-client.mjs'
import { stagePublishDelivery } from '../publish/client'

const identity = () => useUser().me?.id && getToken() ? `${getBaseUrl()}|${useUser().me.id}|${getToken()}` : ''
const access = createFileAccess({
  identity,
  async readCloud(path, download) {
    const res = await fetch(`${getBaseUrl()}${path}?download=${download}`, { headers: { Authorization: `Bearer ${getToken()}` } })
    if (!res.ok) { let detail; try { detail = (await res.json()).detail } catch {} throw Error(typeof detail === 'string' ? detail : `文件读取失败 (${res.status})`) }
    const mime = res.headers.get('content-type') || 'application/octet-stream'
    return { bytes: new Uint8Array(await res.arrayBuffer()), mime, extension: extensionFromMime(mime) }
  },
  async readLocal(reference, expectedFingerprint) {
    const registry = createLocalAssetRegistry(localStorage, useUser().me.id, undefined, getBaseUrl())
    if (registry.deviceRef() !== reference.device_ref) throw Error('此文件属于另一设备，请在原设备继续，或另行登记新文件版本')
    let file, bytes
    try {
      file = registry.resolve(reference)
      bytes = new Uint8Array(await invoke('creation_read_file', { path: file.path, fingerprint: file.fingerprint }))
    } catch {
      const owner = identity()
      const path = await open({ directory: false, multiple: false, title: t('重新定位原输出文件（将核对同一内容指纹）') })
      if (!path || owner !== identity()) throw Error('尚未定位原文件')
      const actual = await invoke('creation_inspect_file', { path })
      if (owner !== identity()) throw Error('账号已变化，请重新打开作品')
      if (actual.fingerprint !== expectedFingerprint) throw Error('内容不同，不能替换冻结版本；请另行登记为新产物')
      const remembered = registry.remember(actual, { output: reference.namespace === 'local_output' })
      if (remembered.reference.id !== reference.id) throw Error('文件来源标识不同，请回原工具核对')
      file = registry.resolve(reference)
      bytes = new Uint8Array(await invoke('creation_read_file', { path: file.path, fingerprint: file.fingerprint }))
    }
    const extension = file.name.split('.').pop().toLowerCase()
    const mime = ({ mp4: 'video/mp4', mov: 'video/quicktime', webm: 'video/webm', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp', mp3: 'audio/mpeg', wav: 'audio/wav', m4a: 'audio/mp4' })[extension]
    return { bytes, extension, mime, path: file.path }
  },
  async beginExport(bundle) {
    const parent = await open({ directory: true, multiple: false, title: t('选择交付文件导出目录') })
    if (!parent) return null
    const directory = await invoke('creation_export_directory', { parent, name: `xiats-${bundle.deliveryPackage.packageRevisionId}-${crypto.randomUUID()}` })
    return { async write(name, bytes) { await invoke('creation_write_file', { directory, name, data: Array.from(bytes) }); return { written: true } } }
  },
})
export function attachOutputFiles(client) {
  return { ...client, previewAsset: access.previewAsset, readProcessingSource: (asset, output) => access.resolve(asset, output, null, true), canExportFiles: true,
    async exportFiles(projectId, packageId) {
      const owner = identity()
      if (!owner) throw Error('请先登录')
      const bundle = await client.getDeliveryPackage(projectId, packageId)
      if (owner !== identity()) throw Error('账号或服务已变化，导出已停止')
      const manifest = await client.getExportManifest(projectId, packageId)
      if (owner !== identity()) throw Error('账号或服务已变化，导出已停止')
      if (Number(bundle.deliveryPackage?.projectId) !== Number(projectId) || Number(bundle.deliveryPackage?.packageRevisionId) !== Number(packageId) || manifest.outputRevisionId !== bundle.outputRevision?.outputRevisionId || canonicalJson(manifest.deliveryPackage) !== canonicalJson(bundle.deliveryPackage)) throw Error('导出清单与所选交付版本不一致')
      return access.exportBundle(bundle, exportDeliveryFiles)
    },
  }
}
export async function prepareProjectPublish(bundle) {
  const owner = identity()
  const expectedAuth = { apiBase: getBaseUrl(), token: getToken() }
  if (bundle.subtitleFile) throw Error('当前自动发布不上传外挂字幕，请导出后在平台上传，或明确新建不带字幕附件的交付包')
  if (bundle.coverAsset) throw Error('当前发布适配器尚不支持独立封面，请导出交付包后在平台上传')
  const parent = await open({ directory: true, multiple: false, title: t('选择发布所需媒体文件的本机保存位置') })
  if (!parent || owner !== identity()) return false
  const resolved = []
  // Read all actual files before staging; Rust checks the canonical package again.
  for (const asset of bundle.assets) resolved.push({ asset, file: await access.resolve(asset, bundle.outputRevision, bundle, true) })
  if (owner !== identity()) throw Error('账号已变化，请重新打开作品')
  const directory = await invoke('creation_export_directory', { parent, name: `xiats-publish-${bundle.deliveryPackage.packageRevisionId}-${crypto.randomUUID()}` })
  const paths = []
  for (let index = 0; index < resolved.length; index++) {
    if (owner !== identity()) throw Error('账号已变化，准备发布已停止')
    const { asset, file } = resolved[index]
    const path = await invoke('creation_write_file', { directory, name: `output-${index + 1}.${file.extension}`, data: Array.from(file.bytes) })
    paths.push({ reference: asset.reference, path })
  }
  if (owner !== identity()) throw Error('账号已变化，准备发布已停止')
  stagePublishDelivery(bundle, paths, expectedAuth)
  return true
}
