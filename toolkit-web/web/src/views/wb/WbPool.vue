<script setup>
// 爆款工作台 · 发现/素材页：双 Tab —— 「今日热点」（数据商榜单 + 一键引用）｜「我的素材」（导入 + 多选去创作）。
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from '../../i18n/messages.js'
import { Flame, Newspaper, FolderOpen, Plus, Sparkles, Trash2, FileText, Loader, Quote } from '../../icons/index.js'
import api, { apiErr } from '../../api'
import { useUser } from '../../store'
import WbImportDialog from './WbImportDialog.vue'

const router = useRouter()
const store = useUser()

const PLATFORMS = [
  { key: '', label: '全部平台' }, { key: 'news', label: '热点引用' },
  { key: 'wxvideo', label: '视频号' }, { key: 'xhs', label: '小红书' },
  { key: 'douyin', label: '抖音' }, { key: 'bilibili', label: 'B站' },
  { key: 'kuaishou', label: '快手' }, { key: 'manual', label: '手动粘贴' },
]
const PLAT_NAME = Object.fromEntries(PLATFORMS.map(p => [p.key, p.label]))
// 筛选下拉的平台选项：合规下线视频号，不再作为可选来源（历史素材仍靠 PLAT_NAME 正常显示名称）。
const filterPlatforms = computed(() => PLATFORMS.filter(p => p.key !== 'wxvideo'))

const tab = ref('mine')
const hotEnabled = ref(false)
const hotItems = ref([])
const hotLoading = ref(false)

const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 12
const platform = ref('')
const keyword = ref('')
const loading = ref(false)
const importVisible = ref(false)

// 多选（跨分页保持；sessionStorage 带去创作台）
const selected = ref(new Set(JSON.parse(sessionStorage.getItem('wb_selected') || '[]')))
const selCount = computed(() => selected.value.size)
function toggleSel(it) {
  const s = new Set(selected.value)
  s.has(it.id) ? s.delete(it.id) : s.add(it.id)
  if (s.size > 10) { ElMessage.warning('一次最多选 10 条素材'); return }
  selected.value = s
  sessionStorage.setItem('wb_selected', JSON.stringify([...s]))
}
function goCreate(ids) {
  sessionStorage.setItem('wb_selected', JSON.stringify(ids || [...selected.value]))
  router.push('/console/wb/create')
}

async function loadHot() {
  hotLoading.value = true
  try {
    const r = (await api.get('/api/wb/hot')).data
    hotEnabled.value = !!r.enabled
    hotItems.value = r.items || []
  } catch (e) { /* 静默：热点不可用不阻塞素材页 */ } finally { hotLoading.value = false }
}

async function loadItems() {
  loading.value = true
  try {
    const r = (await api.get('/api/wb/items', { params: { platform: platform.value, keyword: keyword.value, page: page.value, page_size: pageSize } })).data
    items.value = r.items
    total.value = r.total
  } catch (e) { ElMessage.error(apiErr(e, '加载失败')) } finally { loading.value = false }
}

async function quoteHot(h) {
  try {
    const r = (await api.post('/api/wb/hot/quote', { title: h.title, summary: h.summary, source: h.source, url: h.url || '' })).data
    ElMessage.success('已引用为素材')
    goCreate([r.item.id])
  } catch (e) { ElMessage.error(apiErr(e, '引用失败')) }
}

async function extractText(it) {
  try {
    await api.post(`/api/wb/items/${it.id}/extract-text`)
    it.text_status = 'extracting'
    ElMessage.success('已开始提取文案')
  } catch (e) { ElMessage.error(apiErr(e, '提取失败')) }
}

async function removeItem(it) {
  try {
    await ElMessageBox.confirm(`删除素材「${(it.title || '').slice(0, 20)}」？已生成的创作不受影响。`, '删除素材',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch (_) { return }
  try {
    await api.delete(`/api/wb/items/${it.id}`)
    const s = new Set(selected.value); s.delete(it.id); selected.value = s
    sessionStorage.setItem('wb_selected', JSON.stringify([...s]))
    loadItems()
  } catch (e) { ElMessage.error(apiErr(e, '删除失败')) }
}

// 提取中的条目轮询刷新
let timer = null
function tick() {
  if (items.value.some(i => i.text_status === 'extracting')) loadItems()
}
onMounted(() => {
  loadItems(); loadHot()
  timer = setInterval(tick, 5000)
})
onUnmounted(() => clearInterval(timer))

function search() { page.value = 1; loadItems() }
const hotVisible = computed(() => hotEnabled.value || store.isAdmin)
const statusText = { extracting: '文案提取中', failed: '提取失败', done: '', none: '' }
const fmtHot = (n) => n >= 10000 ? (n / 10000).toFixed(0) + '万' : String(n || '')
</script>

<template>
  <div class="wb">
    <div class="head">
      <div class="h-icon"><Flame :size="32" weight="fill" /></div>
      <div>
        <h2 class="h-title">{{ $t("爆款工作台") }}</h2>
        <p class="h-sub">{{ $t("发现热点、导入爆款素材，AI 改写/仿写成多平台文案。") }}</p>
      </div>
      <div class="head-acts">
        <el-button plain @click="router.push('/console/wb/creations')"><FileText :size="14" style="margin-right:5px" />{{ $t("我的创作") }}</el-button>
        <el-button type="primary" @click="importVisible = true"><Plus :size="15" style="margin-right:5px" />{{ $t("导入素材") }}</el-button>
      </div>
    </div>

    <el-tabs v-model="tab">
      <el-tab-pane v-if="hotVisible" name="hot">
        <template #label><span class="tab-l"><Newspaper :size="20" :weight="tab === 'hot' ? 'fill' : 'regular'" />{{ $t(" 今日热点") }}</span></template>

        <el-alert v-if="!hotEnabled" type="info" :closable="false" show-icon :title="$t(&quot;今日热点未启用&quot;)"
          :description="$t(&quot;管理员可在 后台『系统设置 → 爆款工作台』配置数据商接口与 Key（联调可填 mock）后开启。&quot;)" />
        <template v-else>
          <div v-if="hotLoading" class="empty"><Loader :size="16" class="spin" />{{ $t(" 加载中…") }}</div>
          <div v-else class="hot-list">
            <div v-for="h in hotItems" :key="h.rank" class="hot-row">
              <span class="rank" :class="{ top: h.rank <= 3 }">{{ $t(h.rank) }}</span>
              <div class="hot-main">
                <div class="hot-title">{{ h.title }}</div>
                <div v-if="h.summary" class="hot-sub">{{ h.summary }}</div>
                <div class="hot-meta">
                  <span v-if="h.source">{{ $t(h.source) }}</span>
                  <span v-if="h.hot">{{ $t("热度 ") }}{{ $t(fmtHot(h.hot)) }}</span>
                </div>
              </div>
              <el-button size="small" plain type="primary" @click="quoteHot(h)">
                <Quote :size="13" style="margin-right:4px" />{{ $t("引用去创作 ") }}</el-button>
            </div>
            <div v-if="!hotItems.length" class="empty">{{ $t("暂无热点数据，稍后再来看看") }}</div>
          </div>
        </template>
      </el-tab-pane>

      <el-tab-pane name="mine">
        <template #label><span class="tab-l"><FolderOpen :size="20" :weight="tab === 'mine' ? 'fill' : 'regular'" />{{ $t(" 我的素材") }}</span></template>

        <div class="filters">
          <el-select v-model="platform" style="width:140px" @change="search">
            <el-option v-for="p in filterPlatforms" :key="p.key" :label="$t(p.label)" :value="p.key" />
          </el-select>
          <el-input v-model="keyword" :placeholder="$t(&quot;搜索标题…&quot;)" clearable style="width:240px"
            @keyup.enter="search" @clear="search" />
          <el-button plain @click="search">{{ $t("搜索") }}</el-button>
        </div>

        <div v-if="loading && !items.length" class="empty"><Loader :size="16" class="spin" />{{ $t(" 加载中…") }}</div>
        <div v-else-if="!items.length" class="empty">{{ $t(" 还没有素材——点右上角「导入素材」粘贴链接或文本，或去「今日热点」一键引用。 ") }}</div>
        <div v-else class="cards">
          <div v-for="it in items" :key="it.id" class="card item" :class="{ sel: selected.has(it.id) }"
            @click="toggleSel(it)">
            <div class="item-top">
              <el-checkbox :model-value="selected.has(it.id)" @click.stop @change="toggleSel(it)" />
              <span class="plat">{{ $t(PLAT_NAME[it.platform] || it.platform) }}</span>
              <span v-if="it.text_status === 'extracting'" class="badge run"><Loader :size="11" class="spin" />{{ $t(" 提取中") }}</span>
              <span v-else-if="it.text_status === 'failed'" class="badge err">{{ $t("提取失败") }}</span>
              <span v-else-if="it.content_text" class="badge ok">{{ $t("有文案") }}</span>
              <span v-else class="badge none">{{ $t("无文案") }}</span>
            </div>
            <div class="item-title" :title="it.title">{{ it.title }}</div>
            <div class="item-sub">
              <span v-if="it.author_name">@{{ it.author_name }}</span>
              <span>{{ $t((it.created_at || '').slice(0, 16).replace('T', ' ')) }}</span>
            </div>
            <div v-if="it.content_text" class="item-text">{{ it.content_text.slice(0, 80) }}</div>
            <div v-else-if="it.text_status === 'failed'" class="item-text err-t">{{ $t(it.text_error) }}</div>
            <div class="item-acts" @click.stop>
              <el-button v-if="it.source_url && !['news','manual'].includes(it.platform) && it.text_status !== 'extracting' && !it.content_text"
                size="small" plain @click="extractText(it)">{{ $t("提取文案") }}</el-button>
              <el-button size="small" plain @click="goCreate([it.id])">
                <Sparkles :size="13" style="margin-right:3px" />{{ $t("去创作 ") }}</el-button>
              <el-button size="small" text type="danger" :aria-label="$t(`删除素材：${it.title || $t('未命名素材')}`)" @click="removeItem(it)"><Trash2 :size="14" /></el-button>
            </div>
          </div>
        </div>

        <div v-if="total > pageSize" class="pager">
          <el-pagination layout="prev, pager, next" :total="total" :page-size="pageSize"
            v-model:current-page="page" @current-change="loadItems" />
        </div>
      </el-tab-pane>
    </el-tabs>

    <!-- 多选悬浮条 -->
    <transition name="slide-up">
      <div v-if="selCount" class="sel-bar">
        <span>{{ $t("已选 ") }}<b>{{ $t(selCount) }}</b>{{ $t(" 条素材") }}</span>
        <el-button text @click="selected = new Set(); sessionStorage.setItem('wb_selected', '[]')">{{ $t("清空") }}</el-button>
        <el-button type="primary" @click="goCreate()">
          <Sparkles :size="15" style="margin-right:5px" />{{ $t("去创作（") }}{{ $t(selCount) }}）
        </el-button>
      </div>
    </transition>

    <WbImportDialog v-model="importVisible" @imported="loadItems" />
  </div>
</template>

<style scoped>
.wb { padding: var(--space-xl, 24px) var(--space-2xl, 32px); max-width: 1100px; position: relative; }
.head { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  color: #fff; background: var(--color-category-insights);  flex: none; }
.h-title { font-size: var(--font-size-page-title); font-weight: 700; margin: 0; }
.h-sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin: 2px 0 0; }
.head-acts { margin-left: auto; display: flex; gap: 8px; }
.tab-l { display: inline-flex; align-items: center; gap: 5px; }

.hot-list { border: 1px solid var(--color-border, #E5E7EB); border-radius: 12px; background: var(--color-fill-white); overflow: hidden; }
.hot-row { display: flex; align-items: center; gap: 12px; padding: 12px 16px; border-bottom: 1px solid var(--color-border, #E5E7EB); }
.hot-row:last-child { border-bottom: none; }
.hot-row:hover { background: var(--color-bg-soft, #fafafa); }
.rank { width: 24px; text-align: center; font-weight: 600; color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; flex: none; }
.rank.top { color: #EA580C; }
.hot-main { flex: 1; min-width: 0; }
.hot-title { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.hot-sub { font-size: var(--font-size-meta); color: var(--color-text-secondary); margin-top: 2px; overflow: hidden;
  text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; }
.hot-meta { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-top: 2px; display: flex; gap: 10px; font-variant-numeric: tabular-nums; }

.filters { display: flex; gap: 8px; margin-bottom: 14px; }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 12px; }
.card.item { border: 1px solid var(--color-border, #E5E7EB); border-radius: 12px; background: var(--color-fill-white); padding: 14px;
  cursor: pointer; transition: border-color .15s, box-shadow .15s; }
.card.item:hover { box-shadow: 0 2px 8px rgba(16, 24, 40, .06); }
.card.item.sel { border-color: var(--color-primary, #2563EB); box-shadow: 0 0 0 1px var(--color-primary, #2563EB) inset; }
.item-top { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.plat { font-size: var(--font-size-meta); color: var(--color-text-secondary); background: var(--color-bg-soft, #f5f6f8);
  border-radius: 999px; padding: 1px 8px; }
.badge { font-size: var(--font-size-meta); border-radius: 999px; padding: 1px 8px; display: inline-flex; align-items: center; gap: 3px; }
.badge.ok { color: var(--color-success-normal); background: var(--color-success-bg); }
.badge.err { color: var(--color-error-normal); background: var(--color-error-bg); }
.badge.run { color: var(--color-info-normal); background: var(--color-info-bg); }
.badge.none { color: var(--color-text-tertiary); background: var(--color-bg-soft, #f5f6f8); }
.item-title { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); overflow: hidden;
  text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.item-sub { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-top: 4px; display: flex; gap: 10px; }
.item-text { font-size: var(--font-size-meta); color: var(--color-text-secondary); margin-top: 6px; overflow: hidden;
  text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.item-text.err-t { color: var(--color-error-normal); }
.item-acts { display: flex; justify-content: flex-end; gap: 4px; margin-top: 10px; }

.empty { padding: 48px 0; text-align: center; color: var(--color-text-tertiary); font-size: var(--font-size-meta);
  display: flex; align-items: center; justify-content: center; gap: 6px; }
.pager { display: flex; justify-content: center; margin-top: 16px; }

.sel-bar { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%); z-index: 20;
  display: flex; align-items: center; gap: 12px; background: var(--color-fill-white); border: 1px solid var(--color-border, #E5E7EB);
  border-radius: 999px; padding: 8px 10px 8px 18px; box-shadow: 0 6px 24px rgba(16, 24, 40, .12); font-size: var(--font-size-meta); }
.slide-up-enter-active, .slide-up-leave-active { transition: all .2s; }
.slide-up-enter-from, .slide-up-leave-to { opacity: 0; transform: translate(-50%, 12px); }
.spin { animation: wb-spin .9s linear infinite; }
@keyframes wb-spin { to { transform: rotate(360deg); } }
@media (max-width: 768px) {
  .wb { padding: 0; }
  .head { flex-wrap: wrap; }
  .head > div:nth-child(2) { flex: 1; min-width: 160px; }
  .head-acts { width: 100%; margin-left: 0; flex-wrap: wrap; }
  .filters { flex-wrap: wrap; }
  .cards { grid-template-columns: minmax(0, 1fr); }
  .sel-bar { width: calc(100% - 24px); box-sizing: border-box; flex-wrap: wrap; justify-content: center; border-radius: var(--radius-lg); bottom: max(12px, env(safe-area-inset-bottom)); }
}
</style>
