<script setup>
import { t as uiText } from '../i18n/index.js'

import { useRoute, useRouter } from 'vue-router'
import { useUser } from '../store'
import { creationClient } from '../creationClient'
import { getBaseUrl } from '../config'
import { prepareProjectPublish } from '../creation/output-access'
import { ElMessage } from '../i18n/messages.js'
import { invoke } from '@tauri-apps/api/core'
import { open } from '@tauri-apps/plugin-dialog'
import { createLocalAssetRegistry } from '../creation/local-assets.mjs'
import { lookupGuidedAttemptTool } from '../../../toolkit-web/web/src/creation/guided-generation.mjs'
import ProjectExecutionPanel from '../creation/ProjectExecutionPanel.vue'
import CreationWorkspace from '../../../toolkit-web/web/src/creation/CreationWorkspace.vue'
const route = useRoute(), router = useRouter(), user = useUser()
function navigate({ tool, projectId, docId, scriptVersionId, attemptId, assetRef, reportRef }) {
  if (tool === 'projects') return router.push(projectId ? `/projects/${projectId}` : '/projects')
  let path = { insights: '/video-insights', human: '/digital-human' }[tool]
  if (attemptId) {
    const originalTool = lookupGuidedAttemptTool(localStorage, { scope: getBaseUrl(), ownerId: user.me?.id, projectId, attemptId })
    path = { 'digital-human': '/digital-human', 'video-rewrite': '/rewrite', 'media-tools': '/media-tools', 'image-editor': '/image-editor' }[originalTool]
    if (!path) return ElMessage.warning(uiText("当前设备没有这次生成的原始检查点。请在原账号、原服务地址和原设备核实；不会重新生成。"))
  }
  if (path) router.push({ path, query: { creationProject: projectId, ...(reportRef ? { creationReport: JSON.stringify(reportRef) } : {}), ...(assetRef ? { creationAsset: JSON.stringify(assetRef) } : {}), ...(attemptId ? { creationAttempt: attemptId } : {}), ...(docId ? { scriptDoc: docId, scriptVersion: scriptVersionId } : {}) } })
}
async function importLocal(options) {
  const ownerId = user.me?.id
  const registry = createLocalAssetRegistry(localStorage, ownerId, undefined, getBaseUrl())
  const paths = await open({ multiple: true, directory: false, title: uiText("选择创作素材"), filters: [{ name: uiText("视频、音频与图片"), extensions: ['mp4','mov','mkv','webm','avi','mp3','wav','m4a','aac','flac','ogg','png','jpg','jpeg','webp','gif'] }] })
  if (!paths || ownerId !== user.me?.id) return []
  const assets = []
  for (const path of Array.isArray(paths) ? paths : [paths]) {
    const file = await invoke('creation_inspect_file', { path })
    if (ownerId !== user.me?.id) return []
    assets.push(registry.remember(file, options))
  }
  return assets
}
async function publish(bundle) {
  try { if (await prepareProjectPublish(bundle)) await router.push('/publish') }
  catch (e) { ElMessage.error(e.message || uiText("发布文件准备失败")) }
}
</script>
<template><CreationWorkspace :initial-tab="route.query?.creationTab" :client="creationClient" :owner-id="user.me?.id" :project-id="Number(route.params.projectId) || 0" client-kind="desktop" :storage-scope="getBaseUrl()" :import-local="importLocal" @navigate="navigate" @publish="publish"><template #execution="{project, changed}"><ProjectExecutionPanel :key="`${getBaseUrl()}-${user.me?.id}-${project.id}`" :project="project" :owner-id="user.me?.id" @changed="changed" /></template></CreationWorkspace></template>
