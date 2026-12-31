export const platformCapabilities = Object.freeze({
  douyin: { adapterLimitsVersion: 'desktop-publish-adapter-1', name: '抖音', prepare: true, mediaKinds: ['video', 'image', 'image_set'], maxImages: 35 },
  xiaohongshu: { adapterLimitsVersion: 'desktop-publish-adapter-1', name: '小红书', prepare: true, mediaKinds: ['video', 'image', 'image_set'], maxImages: 18 },
  bilibili: { adapterLimitsVersion: 'desktop-publish-adapter-1', name: 'B站', prepare: false, mediaKinds: ['video'], maxImages: 0, reason: '视频适配待真实创作者页校准' },
  kuaishou: { adapterLimitsVersion: 'desktop-publish-adapter-1', name: '快手', prepare: false, mediaKinds: ['video'], maxImages: 0, reason: '视频适配待真实创作者页校准' },
})
export function validateMedia(platform, files, expectedKind) {
  const cfg = platformCapabilities[platform]
  if (!cfg) throw new Error('不支持的平台')
  if (!files?.length) throw new Error('请选择实际产物')
  const videos = files.filter(f => /\.(mp4|mov|m4v|webm|avi|mkv)$/i.test(f))
  const images = files.filter(f => /\.(jpe?g|png|webp|bmp|heic)$/i.test(f))
  if (videos.length + images.length !== files.length) throw new Error('不支持此媒体类型（音频不能直接发布）')
  if (videos.length && images.length) throw new Error('不能混合图片和视频，请重新选择')
  if (videos.length > 1) throw new Error('一篇仅允许一个视频')
  if (images.length > cfg.maxImages) throw new Error(`当前本机适配器最多处理 ${cfg.maxImages} 张图；平台限制仍需另行核实`)
  const kind = videos.length ? 'video' : images.length === 1 ? 'image' : 'image_set'
  if (expectedKind && expectedKind !== kind) throw new Error('产物媒体类型与文件不一致')
  return kind
}
// Delivery packages and resolved paths are JSON metadata. Detach nested Vue
// proxies as well as the outer object before retaining a frozen request.
const cloneMetadata = value => JSON.parse(JSON.stringify(value))
export function freezeDelivery(pack, output) {
  if (!pack?.packageRevisionId || !pack.projectId || pack.outputRevisionId !== output?.outputRevisionId) throw new Error('交付包与产物版本不一致')
  if (!output.outputAssetRefs?.length) throw new Error('缺少实际有序产物，不能以来源素材代替')
  return cloneMetadata({ ...pack, mediaKind: output.mediaKind, outputAssetRefs: output.outputAssetRefs })
}
export function receiptCanInteract(r) {
  return Boolean(r?.verifiedAt && r.ownerPlatformUid && r.platformContentId && r.canonicalUrl
    && ['manual', 'adapter'].includes(r.source) && r.visibility === 'visible')
}
export const stateLabels = { prepared: '已冻结，待准备', awaiting_confirmation: '待确认', submitting: '提交中', unknown: '结果未知，请只读核实', accepted: '平台已接收', failed: '未提交失败', cancelled: '已停止未发生动作' }

export function deliveryRequest(bundle, resolvedAssets, platformAccountId, mode = 'prepare_then_confirm') {
  const pack = bundle.deliveryPackage
  const frozen = freezeDelivery(pack, bundle.outputRevision)
  const identity = ref => JSON.stringify(['namespace', 'id', 'version', 'storage_scope', 'device_ref'].map(k => ref?.[k] ?? ''))
  const files = frozen.outputAssetRefs.map(reference => {
    const candidates = resolvedAssets.filter(asset => identity(asset.reference) === identity(reference))
    if (candidates.length !== 1 || !candidates[0].path) throw new Error('产物缺少唯一的本机引用解析')
    return candidates[0].path
  })
  validateMedia(pack.platform, files, frozen.mediaKind)
  return { platform: pack.platform, platformAccountId, mode, files, title: pack.title, body: pack.body, tags: [...pack.tags], aiLabel: false,
    deliveryPackage: cloneMetadata(pack), outputRevision: cloneMetadata(bundle.outputRevision), resolvedAssets: cloneMetadata(resolvedAssets) }
}
