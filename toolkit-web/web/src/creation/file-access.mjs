import { canonicalJson, hashBytes } from './generation-attempts.mjs'

const equalReference = (a, b) => canonicalJson(a) === canonicalJson(b)
export function outputFilePath(asset, output, bundle) {
  const projectId = output.projectId || bundle?.deliveryPackage.projectId
  if (!Number.isSafeInteger(projectId) || projectId < 1) throw Error('缺少规范作品编号')
  if (bundle?.coverAsset === asset) return `/api/v1/creation/projects/${projectId}/delivery-packages/${bundle.deliveryPackage.packageRevisionId}/cover-file`
  const index = output.outputAssetRefs.findIndex(reference => equalReference(reference, asset.reference))
  if (index < 0) throw Error('文件不属于此输出版本')
  return `/api/v1/creation/projects/${projectId}/outputs/${output.outputRevisionId}/files/${index}`
}

export function createFileAccess({ readCloud, readLocal, identity, beginExport }) {
  async function resolve(asset, output, bundle, download) {
    const owner = identity()
    if (!owner) throw Error('请先登录')
    const evidence = output.assets?.find(row => equalReference(row.reference, asset.reference)) || (bundle?.coverAsset === asset ? asset : null)
    const reference = evidence?.sourceReference?.storage_scope === 'local' ? evidence.sourceReference : asset.reference
    const file = reference.storage_scope === 'local'
      ? await readLocal?.(reference, asset.fingerprint)
      : await readCloud(outputFilePath(asset, output, bundle), download)
    if (owner !== identity()) throw Error('账号或服务已变化，请重新打开作品')
    if (!file?.bytes) throw Error('请在原设备重新定位输出文件')
    if (await hashBytes(file.bytes) !== asset.fingerprint) throw Error('实际文件与保存的输出版本不一致')
    return { ...file, mediaKind: asset.mediaKind }
  }
  return {
    async previewAsset(asset, output) {
      const file = await resolve(asset, output, null, false)
      return { url: URL.createObjectURL(new Blob([file.bytes], { type: file.mime || 'application/octet-stream' })), fingerprint: asset.fingerprint }
    },
    async exportBundle(bundle, exporter) {
      const owner = identity()
      const destination = await beginExport(bundle)
      if (!destination || owner !== identity()) throw Error('导出已取消或账号已变化')
      return exporter(bundle, {
        authorize: async () => owner === identity(),
        resolve: asset => resolve(asset, bundle.outputRevision, bundle, true),
        write: async (name, bytes) => {
          if (owner !== identity()) throw Error('账号已变化，导出已停止')
          return destination.write(name, bytes)
        },
      })
    },
    resolve,
  }
}

export function extensionFromMime(mime) {
  return ({ 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'video/mp4': 'mp4', 'video/quicktime': 'mov', 'video/webm': 'webm', 'audio/mpeg': 'mp3', 'audio/wav': 'wav', 'audio/x-wav': 'wav', 'audio/mp4': 'm4a' })[mime.split(';')[0]] || 'bin'
}
