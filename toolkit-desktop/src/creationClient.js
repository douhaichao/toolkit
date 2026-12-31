import { platformCapabilities } from './publish/contracts'
import { createTemplatesClient } from '../../toolkit-web/web/src/creationTemplates/client.mjs'
import { createVariantClient } from '../../toolkit-web/web/src/contentVariants/api.js'
import { api } from './api'
import { getBaseUrl } from './config'
import { createCreationClient } from '../../toolkit-web/web/src/creation/client.mjs'
import { createObservationClient } from '../../toolkit-web/web/src/creation/observation-client.mjs'
import { createOutputClient } from '../../toolkit-web/web/src/creation/output-client.mjs'
import { attachOutputFiles } from './creation/output-access'
export const creationRequest = (method, path, body, query) => method === 'GET' ? api.get(path, query) : api[method.toLowerCase()](path, body)
export const outputClient = attachOutputFiles(createOutputClient(creationRequest))
Object.defineProperty(outputClient, 'scopeKey', { get: getBaseUrl })
export const variantClient = createVariantClient(creationRequest, { outputClient, scopeKey: getBaseUrl(), publishCapabilities: async () => platformCapabilities })
export const creationClient = { ...createCreationClient(creationRequest), observation: createObservationClient(creationRequest), outputs: outputClient, templates: createTemplatesClient(creationRequest), variants: variantClient }
Object.defineProperty(variantClient, 'scopeKey', { get: getBaseUrl })

variantClient.openProcessing = async ({projectId,outputRevisionId,index,variantId,mediaKind}) => {
  const path = { video: '/media-tools', image: '/image-editor' }[mediaKind]
  if (!path || !Number.isSafeInteger(Number(projectId)) || Number(projectId) < 1 || !Number.isSafeInteger(Number(outputRevisionId)) || Number(outputRevisionId) < 1 || !Number.isSafeInteger(Number(index)) || Number(index) < 0) throw Error('请明确选择可处理的实际图片或视频版本')
  const router = (await import('./router')).default
  return router.push({path, query:{creationProject:String(projectId),sourceOutput:String(outputRevisionId),sourceIndex:String(index),...(variantId?{creationVariant:String(variantId)}:{})}})
}
