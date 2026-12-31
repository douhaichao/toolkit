import { canonicalJson } from './generation-attempts.mjs'
import api from '../api'
import { useUser } from '../store'
import { createFileAccess, extensionFromMime } from './file-access.mjs'
import { exportDeliveryFiles } from './output-client.mjs'

const identity = () => useUser().me?.id && localStorage.getItem('tk') ? `${location.origin}|${useUser().me.id}|${localStorage.getItem('tk')}` : ''
const access = createFileAccess({
  identity,
  async readCloud(path, download) {
    const res = await api.get(path, { params: { download }, responseType: 'arraybuffer' })
    const mime = res.headers['content-type'] || 'application/octet-stream'
    return { bytes: new Uint8Array(res.data), mime, extension: extensionFromMime(mime) }
  },
  async beginExport(bundle) {
    if (!window.showDirectoryPicker) throw Error('此浏览器不支持确认文件写入，请使用桌面端导出媒体文件')
    const parent = await window.showDirectoryPicker({ mode: 'readwrite' })
    const name = `xiats-${bundle.deliveryPackage.packageRevisionId}-${crypto.randomUUID()}`
    const directory = await parent.getDirectoryHandle(name, { create: true })
    return { async write(name, bytes) {
      const handle = await directory.getFileHandle(name, { create: true })
      const stream = await handle.createWritable(); await stream.write(bytes); await stream.close()
      return { written: true }
    } }
  },
})
export function attachOutputFiles(client) {
  return { ...client, previewAsset: access.previewAsset, readProcessingSource: (asset, output) => access.resolve(asset, output, null, true), canExportFiles: typeof window.showDirectoryPicker === 'function',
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
