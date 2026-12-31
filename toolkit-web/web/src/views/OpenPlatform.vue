<script setup>
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { locale } from '../i18n/index.js'
import { createLocaleRequestGuard } from '../i18n/metadata-request.mjs'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { Copy, Plus, KeyRound, Crown, Sparkles, CircleCheck, ShieldAlert } from '../icons/index.js'
import api, { apiErr } from '../api'
import { useUser } from '../store'


// 开放平台三档（2026-09-26 用户批准）：游客只看文档；会员（VIP/SVIP）建密钥、调接口；
// 视频号解析与下载在开放平台对会员（VIP/SVIP）开放（2026-10-02）。页面显隐只是体验，放行一律以服务端为准。
const props = defineProps({ publicOnly: Boolean })
const store = useUser()
const router = useRouter()
const keys = ref([])
const tools = ref([])
const creating = ref(false)
const loaded = ref(false)
const canUseApi = computed(() => !props.publicOnly && store.canOpenapi)

const toolMetadata = createLocaleRequestGuard(() => locale.value)
async function loadToolMetadata() {
  const request = toolMetadata.begin()
  try {
    const { data } = await api.get('/api/tools', { params: { scope: 'openapi' } })
    if (!request.isCurrent()) return
    tools.value = (data.tools || []).filter(item => item.id !== 'video-download')
  } catch (_) {}
}
watch(locale, loadToolMetadata)
onUnmounted(() => toolMetadata.dispose())

async function load() {
  if (!props.publicOnly) { try { if (!store.me) await store.loadMe() } catch (e) {} }
  if (!props.publicOnly) { try { keys.value = (await api.get('/api/apikeys')).data.rows || [] } catch (e) {} }
  // 页面不描述受限平台；授权后的 Skill 通过服务端工具列表与 hosts 识别。
  await loadToolMetadata()
  loaded.value = true
}
onMounted(load)
function goVip() { router.push(props.publicOnly ? '/login?redirect=%2Fconsole%2Fopen' : '/console/membership?buy=all') }

async function createKey() {
  creating.value = true
  try {
    const { value } = await ElMessageBox.prompt('给密钥起个名字（便于区分用途）', '新建 API 密钥', {
      inputValue: '默认密钥', confirmButtonText: '创建', cancelButtonText: '取消',
    })
    await api.post('/api/apikeys', { name: value || '默认密钥' })
    ElMessage.success('已创建'); load()
  } catch (e) { if (e !== 'cancel') ElMessage.error(apiErr(e, '创建失败')) }
  finally { creating.value = false }
}

async function revoke(k) {
  try {
    await ElMessageBox.confirm(`确定吊销密钥「${k.name}」？调用方将立即失效。`, '吊销密钥', { type: 'warning' })
    await api.delete('/api/apikeys/' + k.id)
    ElMessage.success('已吊销'); load()
  } catch (e) { if (e !== 'cancel') ElMessage.error(apiErr(e, '吊销失败')) }
}

async function copy(text) {
  try { await navigator.clipboard.writeText(text); ElMessage.success('已复制') }
  catch (e) { ElMessage.warning('复制失败，请手动选择') }
}



const base = location.origin
const curlExample = `# 单条：传 url
curl -X POST ${base}/openapi/v1/douyin/resolve \\
  -H "X-Api-Key: <你的Key>" \\
  -H "X-Api-Secret: <你的Secret>" \\
  -H "Content-Type: application/json" \\
  -d '{"url":"<分享链接>"}'

# 批量：传 urls 数组（单次最多 20 条），返回 {"results":[...]}
curl -X POST ${base}/openapi/v1/douyin/resolve \\
  -H "X-Api-Key: <你的Key>" -H "X-Api-Secret: <你的Secret>" \\
  -H "Content-Type: application/json" \\
  -d '{"urls":["<链接1>","<链接2>"]}'`

const curlTranscribe = `# 单条：传 url
curl -X POST ${base}/openapi/v1/transcribe \\
  -H "X-Api-Key: <你的Key>" \\
  -H "X-Api-Secret: <你的Secret>" \\
  -H "Content-Type: application/json" \\
  -d '{"url":"<视频地址，如 resolve 返回的 download_url>"}'

# 批量：传 urls 数组（单次最多 20 条），返回 {"results":[...]}
curl -X POST ${base}/openapi/v1/transcribe \\
  -H "X-Api-Key: <你的Key>" -H "X-Api-Secret: <你的Secret>" \\
  -H "Content-Type: application/json" \\
  -d '{"urls":["<视频地址1>","<视频地址2>"]}'`

</script>

<template>
  <div>
    <div class="head">
      <div>
        <h2 class="page-title">{{ $t("开放平台") }}</h2>
        <p class="sub">{{ $t("用 API 密钥调用平台能力，权益、额度与网页端共用同一账号。") }}</p>
      </div>
      <el-button v-if="canUseApi" type="primary" :loading="creating" @click="createKey"><Plus :size="16" />{{ $t(" 新建密钥") }}</el-button>
    </div>

    <div v-if="publicOnly" class="upgrade">
      <span class="upgrade-ic"><KeyRound :size="22" /></span>
      <div class="upgrade-txt"><b>{{ $t("接口文档对所有人开放") }}</b><span>{{ $t("创建 API 密钥与调用接口需要有效 VIP／SVIP；登录后可管理自己的密钥，会员过期后调用暂停。") }}</span></div>
      <router-link :to="$localePath('/login?redirect=%2Fconsole%2Fopen')">{{ $t("管理密钥") }}</router-link>
    </div>
    <div v-if="loaded && !canUseApi && !publicOnly" class="upgrade">
      <span class="upgrade-ic"><Crown :size="22" /></span>
      <div class="upgrade-txt">
        <b>{{ $t("开通会员后即可创建密钥并调用接口") }}</b>
        <span>{{ $t("下方接口文档可先查看。会员有效期内可新建 API 密钥；会员过期后已有密钥暂停调用，续费即恢复。") }}</span>
      </div>
      <el-button type="primary" @click="goVip">{{ $t("开通会员") }}</el-button>
    </div>

    <el-card v-if="canUseApi || keys.length" class="panel">
      <template #header><b>{{ $t("我的密钥") }}</b></template>
      <el-table :data="keys" stripe>
        <el-table-column prop="name" :label="$t(&quot;名称&quot;)" min-width="120" />
        <el-table-column label="API Key" min-width="220">
          <template #default="{ row }">
            <span class="mono">{{ $t(row.key) }}</span>
            <el-button link @click="copy(row.key)"><Copy :size="14" /></el-button>
          </template>
        </el-table-column>
        <el-table-column label="API Secret" min-width="220">
          <template #default="{ row }">
            <span class="mono">{{ $t(row.secret.slice(0, 8)) }}••••••</span>
            <el-button link @click="copy(row.secret)"><Copy :size="14" /></el-button>
          </template>
        </el-table-column>
        <el-table-column :formatter="(_row, _column, value) => $t(value)" prop="calls" :label="$t(&quot;调用次数&quot;)" width="100" align="right" />
        <el-table-column :label="$t(&quot;状态&quot;)" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ $t(row.enabled ? '启用' : '停用') }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="$t(&quot;操作&quot;)" width="180">
          <template #default="{ row }">

            <el-button size="small" type="danger" link @click="revoke(row)">{{ $t("吊销") }}</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <div class="empty"><KeyRound :size="28" /><p>{{ $t("还没有密钥，点右上角「新建密钥」开始接入") }}</p></div>
        </template>
      </el-table>
    </el-card>

    <el-card class="panel" style="margin-top:16px">
      <template #header><b>{{ $t("接口文档") }}</b></template>
      <div class="doc">
        <p class="dt">{{ $t("可用工具") }}</p>
        <ul class="tools">
          <li v-for="t in tools" :key="t.id">
            <code>{{ $t(t.id) }}</code> — {{ $t(t.name) }}
            <el-tag size="small" effect="plain" :type="t.billing_mode === 'subscription' ? 'warning' : 'info'">
              {{ $t(t.billing_mode === 'subscription' ? '全平台VIP' : '按次') }}
            </el-tag>
          </li>
        </ul>

        <p class="dt">{{ $t("解析并导出（POST）") }}</p>
        <p class="path"><code>POST /openapi/v1/{tool_id}/resolve</code></p>
        <p class="hint">{{ $t("请求头带 ") }}<code>X-Api-Key</code> / <code>X-Api-Secret</code>{{ $t("，body 传 ") }}<code>{{ $t("{\"url\": \"分享链接\"}") }}</code>{{ $t("（单条） 或 ") }}<code>{{ $t("{\"urls\": [\"链接1\", \"链接2\"]}") }}</code>{{ $t("（批量，单次最多 20 条）；单条返回体含 ") }}<code>download_url</code>{{ $t("， 批量返回 ") }}<code>{{ $t("{\"results\": [{\"url\", \"ok\", \"download_url\" 或 \"error\"}]}") }}</code>{{ $t("。该接口需会员有效，逐条计费。") }}</p>

        <pre class="code">{{ $t(curlExample) }}<el-button class="cp" link @click="copy(curlExample)"><Copy :size="14" />{{ $t(" 复制") }}</el-button></pre>

        <p class="dt">{{ $t("提取文本（POST）") }}</p>
        <p class="path"><code>POST /openapi/v1/transcribe</code></p>
        <p class="hint">{{ $t("传 ") }}<code>{{ $t("{\"url\": \"视频地址\"}") }}</code>{{ $t("（单条）或 ") }}<code>{{ $t("{\"urls\": [\"地址1\", \"地址2\"]}") }}</code>{{ $t("（批量，单次最多 20 条）； 地址可用上面 ") }}<code>resolve</code>{{ $t(" 返回的 ") }}<code>download_url</code>{{ $t(" 或任意公网视频直链。平台在服务器侧转写语音， 单条返回 ") }}<code>{"text", "chars"}</code>{{ $t("，批量返回 ") }}<code>{{ $t("{\"results\": [{\"url\", \"ok\", \"text\"/\"chars\" 或 \"error\"}]}") }}</code>{{ $t("。仅产出文案、不提供视频文件。") }}</p>

        <pre class="code">{{ $t(curlTranscribe) }}<el-button class="cp" link @click="copy(curlTranscribe)"><Copy :size="14" />{{ $t(" 复制") }}</el-button></pre>

        <p class="dt">{{ $t("查询配额（GET）") }}</p>
        <p class="path"><code>GET /openapi/v1/tools</code>{{ $t(" — 返回各工具当前开通状态与剩余次数。") }}</p>
      </div>
    </el-card>


  </div>
</template>

<style scoped>
.head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 16px; flex-wrap: wrap; }
.page-title { margin: 0 0 4px; }
.sub { margin: 0; color: var(--color-text-tertiary); font-size: var(--font-size-body); }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.empty { text-align: center; color: var(--color-text-tertiary); padding: 24px 0; }
.empty p { margin: 8px 0 0; font-size: var(--font-size-meta); }
.doc .dt { font-weight: 600; color: var(--color-text-primary); margin: 16px 0 6px; }
.doc .dt:first-child { margin-top: 0; }
.doc .tools { margin: 0; padding-left: 18px; color: var(--color-text-secondary); line-height: 2; }
.doc .path code, .doc .hint code, .doc .tools code { background: var(--color-fill-primary); padding: 1px 6px; border-radius: 4px;
  font-family: ui-monospace, monospace; font-size: var(--font-size-meta); color: var(--color-text-primary); }
.doc .hint { color: var(--color-text-tertiary); font-size: var(--font-size-meta); line-height: 1.7; }
.code { position: relative; background: var(--primitive-gray-10, #0e1318); color: #e6e8ec; padding: 14px 16px;
  border-radius: var(--radius-m); font-family: ui-monospace, monospace; font-size: var(--font-size-meta); line-height: 1.6; overflow-x: auto; }
.code .cp { position: absolute; top: 8px; right: 10px; color: #cbd2dc; }
.upgrade { display: flex; align-items: center; gap: 16px; margin-bottom: 16px; padding: 20px 24px; border: 1px solid var(--color-border-secondary);
  border-radius: var(--radius-lg); background: var(--grad-page); }
.upgrade-ic { width: 48px; height: 48px; display: grid; place-items: center; flex: none; border-radius: 50%; background: var(--color-fill-white); color: var(--color-text-brand); }
.upgrade-txt { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
.upgrade-txt b { color: var(--color-text-primary); font-size: var(--font-size-card-title); font-weight: 600; }
.upgrade-txt span { color: var(--color-text-secondary); font-size: var(--font-size-meta); line-height: 1.6; }
.skill-status { display: flex; align-items: center; gap: 6px; margin: 0 0 12px; color: var(--color-text-primary); font-weight: 600; }
.skill-status svg { color: var(--el-color-success); flex: none; }
.skill-hint { margin: 0 0 12px; color: var(--color-text-secondary); font-size: var(--font-size-meta); line-height: 1.7; }
.skill-warn { display: flex; align-items: flex-start; gap: 6px; margin: 12px 0 0; color: var(--color-text-tertiary); font-size: var(--font-size-meta); line-height: 1.6; }
.skill-warn svg { color: var(--el-color-warning); flex: none; margin-top: 3px; }
@media (max-width: 640px) { .upgrade { flex-direction: column; align-items: flex-start; } }
</style>
