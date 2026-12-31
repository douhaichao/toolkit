<script setup>
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox, ElMessage } from '../i18n/messages.js'
import { useUser } from '../store'
import { creationClient } from '../creationClient'
import CreationWorkspace from '../creation/CreationWorkspace.vue'
import { lookupGuidedAttemptTool } from '../creation/guided-generation.mjs'
const route = useRoute(), router = useRouter(), user = useUser()
function navigate({ tool, projectId, docId, scriptVersionId, attemptId, assetRef, reportRef }) {
  if (tool === 'projects') return router.push(projectId ? `/console/projects/${projectId}` : '/console/projects')
  let path = { insights: '/console/ai/video-insights', human: '/console/ai/digital-human' }[tool]
  if (attemptId) {
    const originalTool = lookupGuidedAttemptTool(localStorage, { scope: location.origin, ownerId: user.me?.id, projectId, attemptId })
    path = { 'digital-human': '/console/ai/digital-human', 'media-tools': '/console/ai/media-tools', 'image-process': '/console/ai/image-process' }[originalTool]
    if (!path) return ElMessage.warning('当前浏览器没有可恢复的原始生成检查点。请在原账号、原服务地址和原设备核实；不会重新生成。')
  }
  if (path) router.push({ path, query: { creationProject: projectId, ...(reportRef ? { creationReport: JSON.stringify(reportRef) } : {}), ...(assetRef ? { creationAsset: JSON.stringify(assetRef) } : {}), ...(attemptId ? { creationAttempt: attemptId } : {}), ...(docId ? { scriptDoc: docId, scriptVersion: scriptVersionId } : {}) } })
}
function publish() {
  ElMessageBox.alert('请先核验并导出交付文件，再到对应平台的创作中心上传；如需本机预检和自动发布，请在桌面端打开同一作品。', '交付与发布', { confirmButtonText: '我知道了' })
}
</script>
<template><CreationWorkspace :initial-tab="route.query?.creationTab" :client="creationClient" :owner-id="user.me?.id" :project-id="Number(route.params.projectId) || 0" client-kind="web" @navigate="navigate" @publish="publish" /></template>
