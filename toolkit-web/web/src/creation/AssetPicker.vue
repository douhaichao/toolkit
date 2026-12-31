<script setup>
import { ref, watch } from 'vue'
import { ElMessageBox } from '../i18n/messages.js'
import { creationError, AVAILABILITY_LABELS } from './client.mjs'
const props = defineProps({ client: Object, ownerId: [Number, String], project: Object, importLocal: Function })
const emit = defineEmits(['changed'])
const assets = ref([]), existing = ref([]), busy = ref(false), error = ref(''), showSources = ref(false)
const chosen = ref([]), purpose = ref('reference'), usage = ref(''), search = ref(''), filterKind = ref(''), showArchived = ref(false), sourceKind = ref('dh_asset')
let epoch = 0
async function load() {
  const ticket = ++epoch; assets.value = []; existing.value = []; chosen.value = []; error.value = ''
  if (!props.ownerId) return
  busy.value = true
  try { const data = await props.client.listAssets({ limit: 100, name: search.value, kind: filterKind.value, archived: showArchived.value }); if (ticket === epoch) assets.value = data.rows }
  catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
watch(() => [props.ownerId, props.project?.id], load, { immediate: true })
async function sources() {
  const ticket = epoch; busy.value = true; error.value = ''
  try { const rows = await props.client.listExistingAssets(sourceKind.value); if (ticket === epoch) { existing.value = rows; showSources.value = true } }
  catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
function kind(row) { return row.namespace === 'voice_profile' ? 'voice' : /image|photo|portrait|product/.test(row.kind) ? 'image' : /voice|audio/.test(row.kind) ? 'audio' : 'video' }
async function register(row) {
  const ticket = epoch; busy.value = true; error.value = ''
  try {
    await props.client.registerAsset({ reference: { namespace: row.namespace, id: String(row.id), version: '1', storage_scope: 'cloud' }, name: row.name || '未命名素材', kind: kind(row), purpose: purpose.value, usage_note: usage.value })
    if (ticket === epoch) await load()
  } catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
async function local() {
  const ticket = epoch; busy.value = true; error.value = ''
  try {
    const selected = await props.importLocal({ purpose: purpose.value, usage_note: usage.value })
    if (ticket !== epoch) return
    for (const asset of selected || []) { if (ticket !== epoch) return; await props.client.registerAsset(asset) }
    if (ticket === epoch) await load()
  } catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
async function attach() {
  const ticket = epoch; busy.value = true; error.value = ''
  try {
    const refs = [...props.project.references]
    for (const id of chosen.value) {
      const asset = assets.value.find(row => row.id === id)
      const reference = { namespace: 'creation_asset', id: String(id), version: String(asset.version), storage_scope: 'cloud', kind: asset.kind }
      if (!refs.some(row => row.namespace === reference.namespace && row.id === reference.id && row.version === reference.version)) refs.push(reference)
    }
    const project = await props.client.updateProject(props.project.id, { expected_rev: props.project.rev, references: refs })
    if (ticket === epoch) { chosen.value = []; emit('changed', project) }
  } catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
async function archiveAsset(asset) {
  const ticket = epoch; error.value = ''
  try {
    const impact = await props.client.assetImpact(asset.id)
    if (ticket !== epoch) return
    const names = impact.projects.map(row => row.title).join('、')
    await ElMessageBox.confirm(`${asset.archived_at ? '恢复此素材的目录记录。' : '归档后不再用于新的选择，历史记录仍保留。'}${names ? '\n关联作品：' + names : '\n目前没有作品关联。'}\n原始文件不会删除；永久删除请到原素材工具核对依赖后操作。`, asset.archived_at ? '恢复素材' : '归档素材', { type: 'info' })
    if (ticket !== epoch) return
    busy.value = true
    await props.client.updateAsset(asset.id, { expected_rev: asset.rev, archived: !asset.archived_at })
    if (ticket === epoch) await load()
  } catch (e) { if (ticket === epoch && e !== 'cancel' && e !== 'close') error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
</script>

<template>
  <section class="creation-card">
    <div class="creation-section-heading"><div><h2>{{ $t("选择创作素材") }}</h2><p>{{ $t("仅关联你选择的素材，原文件仍保留在原位置。") }}</p></div><el-button :loading="busy" @click="load">{{ $t("刷新") }}</el-button></div>
    <el-alert v-if="error" :title="$t(error)" type="error" :closable="false" show-icon />
    <div class="creation-toolbar">
      <el-select v-model="sourceKind" :aria-label="$t(&quot;原素材来源&quot;)" style="width:170px"><el-option value="dh_asset" :label="$t(&quot;数字人素材台&quot;)" /><el-option value="media_asset" :label="$t(&quot;视频二创素材&quot;)" /><el-option value="voice_profile" :label="$t(&quot;我的音色库&quot;)" /></el-select><el-button @click="sources" :disabled="busy">{{ $t("查看并登记") }}</el-button>
      <el-button v-if="importLocal" @click="local" :disabled="busy">{{ $t("选择本机文件") }}</el-button>
      <el-select v-model="purpose" :aria-label="$t(&quot;新登记素材的用途&quot;)" style="width:150px"><el-option value="reference" :label="$t(&quot;参考资料&quot;)" /><el-option value="production" :label="$t(&quot;用于成片&quot;)" /></el-select>
    </div>
    <el-input v-model="usage" :placeholder="$t(&quot;素材使用说明（可选）&quot;)" maxlength="2000" :aria-label="$t(&quot;素材使用说明&quot;)" />
    <div v-if="showSources" class="creation-source-list">
      <p class="creation-muted">{{ $t("以下是当前账号素材台的真实记录；登记不会复制文件或再次生成。") }}</p>
      <el-empty v-if="!existing.length" :description="$t(&quot;素材台还没有可登记的素材&quot;)" :image-size="48" />
      <div v-for="row in existing" :key="row.id" class="creation-record"><span>{{ row.name || $t("未命名素材") }} <small>{{ $t(row.kind) }}</small></span><el-button size="small" :disabled="busy" @click="register(row)">{{ $t("登记") }}</el-button></div>
    </div>
    <el-empty v-if="!busy && !assets.length" :description="$t(&quot;还没有登记素材，可从素材台或本机文件开始&quot;)" :image-size="64" />
    <div class="creation-toolbar"><el-input v-model="search" :placeholder="$t(&quot;按名称查找素材&quot;)" :aria-label="$t(&quot;素材名称筛选&quot;)" style="width:220px" @keyup.enter="load" /><el-select v-model="filterKind" clearable :placeholder="$t(&quot;所有类型&quot;)" :aria-label="$t(&quot;素材类型筛选&quot;)" style="width:130px" @change="load"><el-option v-for="item in [{id:'video',name:'视频'},{id:'image',name:'图片'},{id:'audio',name:'音频'},{id:'voice',name:'音色'}]" :key="item.id" :value="item.id" :label="item.name" /></el-select><el-checkbox v-model="showArchived" @change="load">{{ $t("已归档") }}</el-checkbox><el-button @click="load">{{ $t("查找") }}</el-button></div>
    <el-checkbox-group v-model="chosen" class="creation-asset-list">
      <div v-for="asset in assets" :key="asset.id" class="creation-asset-row">
        <el-checkbox :value="asset.id" :disabled="['missing','expired','changed','version_changed','archived'].includes(asset.availability) || !!project.archived_at || !!asset.archived_at"><span>{{ asset.name }}</span></el-checkbox>
        <small>{{ $t(asset.reference.storage_scope === 'local' ? '本机文件 · 原设备核对' : '云端素材') }}<template v-if="asset.expires_at">{{ $t(" · 来源链接有效期 ") }}{{ $t(asset.expires_at) }}</template></small><el-button link :disabled="busy" @click.prevent="archiveAsset(asset)">{{ $t(asset.archived_at ? '恢复目录记录' : '归档与影响') }}</el-button>
        <small>{{ $t(asset.kind) }} · {{ $t(AVAILABILITY_LABELS[asset.availability] || '需在原工具核对') }} · {{ $t(asset.purpose === 'production' ? '用于成片' : '参考资料') }}</small>
      </div>
    </el-checkbox-group>
    <el-button v-if="assets.length" type="primary" :disabled="!chosen.length || busy || !!project.archived_at" @click="attach">{{ $t("关联所选 ") }}{{ $t(chosen.length || '') }}{{ $t(" 项") }}</el-button>
  </section>
</template>
