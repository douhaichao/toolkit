import { createTemplatesClient } from './creationTemplates/client.mjs'
import { createVariantClient } from './contentVariants/api.js'
import api from './api'
import { createCreationClient } from './creation/client.mjs'
import { createObservationClient } from './creation/observation-client.mjs'
import { createOutputClient } from './creation/output-client.mjs'
import { attachOutputFiles } from './creation/output-access'
export const creationRequest = async (method, url, data, params) => (await api.request({ method, url, data, params })).data
export const outputClient = attachOutputFiles(createOutputClient(creationRequest, { scopeKey: location.origin }))
export const variantClient = createVariantClient(creationRequest, { outputClient, scopeKey: location.origin })
export const creationClient = { ...createCreationClient(creationRequest), observation: createObservationClient(creationRequest), outputs: outputClient, templates: createTemplatesClient(creationRequest), variants: variantClient }
variantClient.openProcessing = async ({projectId,outputRevisionId,index,variantId,mediaKind}) => {
  const path = { video: '/console/ai/media-tools', image: '/console/ai/image-process' }[mediaKind]
  if (!path || !Number.isSafeInteger(Number(projectId)) || Number(projectId) < 1 || !Number.isSafeInteger(Number(outputRevisionId)) || Number(outputRevisionId) < 1 || !Number.isSafeInteger(Number(index)) || Number(index) < 0) throw Error('请明确选择可处理的实际图片或视频版本')
  const router = (await import('./router')).default
  return router.push({path, query:{creationProject:String(projectId),sourceOutput:String(outputRevisionId),sourceIndex:String(index),...(variantId?{creationVariant:String(variantId)}:{})}})
}
