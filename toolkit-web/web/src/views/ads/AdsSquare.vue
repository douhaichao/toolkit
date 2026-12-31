<script setup>
// 作品广场：像信息流一样刷别人做的广告片，点开即看。
// 这里的每条都经过作者本人授权 + 运营审核；作者能在自己的作品页随时撤回。
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from '../../i18n/messages.js'
import OssImage from '../../shared/media/OssImage.vue'
import {
  Play, Heart, Eye, Sparkles, RefreshCw, Loader, Flame, Clock, Award, Wand2,
} from '../../icons/index.js'
import { apiErr } from '../../api'
import { scFeed, scItem, scLike, fmtDuration } from '../../showcaseApi'
import { adsIndustries } from '../../adsApi'

const router = useRouter()
const items = ref([])
const industries = ref([])
const activeIndustry = ref(0)
const sort = ref('latest')
const loading = ref(false)
const total = ref(0)

// 播放弹窗
const playing = ref(null)
const playingPoster = ref('')
watch(() => playing.value?.cover_url, () => { playingPoster.value = '' }, { flush: 'sync' })
const playDlg = ref(false)
const liking = ref(false)

const SORTS = [
  { value: 'latest', label: '最新', icon: Clock },
  { value: 'hot', label: '最热', icon: Flame },
  { value: 'featured', label: '精选', icon: Award },
]

const industryTabs = computed(() => [{ id: 0, name: '全部' }, ...industries.value])

async function load() {
  loading.value = true
  try {
    const r = await scFeed({
      industry_id: activeIndustry.value || 0,
      sort: sort.value,
      limit: 24,
    })
    items.value = r.items || []
    total.value = r.total || 0
  } catch (e) {
    ElMessage.error(apiErr(e, '广场加载失败'))
  } finally { loading.value = false }
}

async function open(it) {
  playDlg.value = true
  playing.value = it
  try {
    const r = await scItem(it.id)      // 顺带记一次播放量
    playing.value = r.item
  } catch (e) { /* 详情拿不到就用列表数据播，不打断观看 */ }
}

async function toggleLike() {
  if (!playing.value || liking.value) return
  liking.value = true
  try {
    const r = await scLike(playing.value.id)
    playing.value.likes = r.likes
    const inList = items.value.find(x => x.id === playing.value.id)
    if (inList) inList.likes = r.likes
  } catch (e) {
    ElMessage.warning(apiErr(e, '需要登录后才能点赞'))
  } finally { liking.value = false }
}

// 看到喜欢的 → 直接用同款样板去做自己的
function imitate() {
  const tid = playing.value?.template_id
  playDlg.value = false
  router.push({ path: '/console/ads/create', query: tid ? { template: String(tid) } : {} })
}

onMounted(async () => {
  try { industries.value = await adsIndustries() } catch (e) { /* 未登录也能看广场 */ }
  load()
})
</script>

<template>
  <div class="square">
    <div class="head">
      <div class="h-icon"><Play :size="32" weight="fill" /></div>
      <div class="h-txt">
        <h2 class="h-title">{{ $t("作品广场") }}</h2>
        <p class="h-sub">{{ $t("看看别人用这套工具做出的广告片 —— 点开就能看，喜欢哪条就用同款样板做自己的。") }}</p>
      </div>
      <el-button plain @click="load"><RefreshCw :size="14" /></el-button>
    </div>

    <div class="filters">
      <el-radio-group v-model="sort" @change="load">
        <el-radio-button v-for="s in SORTS" :key="s.value" :value="s.value">
          <component :is="s.icon" :size="13" style="margin-right:4px;vertical-align:-2px" />{{ $t(s.label) }}
        </el-radio-button>
      </el-radio-group>
      <span class="sp" />
      <span class="count" v-if="total">{{ $t("共 ") }}{{ $t(total) }}{{ $t(" 条作品") }}</span>
    </div>

    <el-tabs v-model="activeIndustry" @tab-change="load">
      <el-tab-pane v-for="i in industryTabs" :key="i.id" :label="i.name" :name="i.id" />
    </el-tabs>

    <div v-if="loading && !items.length" class="empty"><Loader :size="16" class="spin" />{{ $t(" 加载中…") }}</div>
    <div v-else-if="!items.length" class="empty">
      <p>{{ $t("这个分类还没有公开作品。") }}</p>
      <p class="hint">{{ $t("你做好的片子可以在「我的工程」里发布到广场 —— 别人看片时会看到是你做的，等于给自己的店铺免费曝光。") }}</p>
    </div>

    <!-- 竖屏卡片墙，贴合短视频观感 -->
    <div v-else class="wall">
      <div v-for="it in items" :key="it.id" class="card" @click="open(it)">
        <div class="poster">
          <OssImage v-if="it.cover_url" :src="it.cover_url" class="poster-image" alt="" loading="lazy" />
          <video v-if="!it.cover_url" class="poster-v" :src="it.video_url" muted preload="metadata" />
          <span class="play"><Play :size="22" /></span>
          <span class="dur">{{ $t(fmtDuration(it.duration)) }}</span>
          <span v-if="it.featured" class="badge"><Award :size="11" />{{ $t(" 精选") }}</span>
        </div>
        <div class="meta">
          <div class="t" :title="it.title">{{ it.title }}</div>
          <div class="sub">
            <span class="author">{{ it.author }}</span>
            <span class="stat"><Eye :size="11" /> {{ $t(it.views) }}</span>
            <span class="stat"><Heart :size="11" /> {{ $t(it.likes) }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 播放弹窗 -->
    <el-dialog v-model="playDlg" width="420px" align-center :show-close="true"
      class="play-dlg" @closed="playing = null">
      <template #header>
        <span class="dlg-title">{{ playing?.title || $t("作品") }}</span>
      </template>
      <OssImage v-if="playing?.cover_url" :key="playing.cover_url" :src="playing.cover_url" hidden style="display: none" alt=""
        @load="playingPoster = $event.target.currentSrc" />
      <video v-if="playing" :src="playing.video_url" :poster="playingPoster"
        controls autoplay playsinline class="player" />
      <p v-if="playing?.description" class="desc">{{ playing.description }}</p>
      <div class="dlg-meta" v-if="playing">
        <span>{{ playing.author }}</span>
        <span><Eye :size="12" /> {{ $t(playing.views) }}</span>
        <span><Heart :size="12" /> {{ $t(playing.likes) }}</span>
      </div>
      <template #footer>
        <el-button plain :loading="liking" @click="toggleLike">
          <Heart :size="14" style="margin-right:4px" />{{ $t("点赞 ") }}</el-button>
        <el-button type="primary" @click="imitate">
          <Wand2 :size="14" style="margin-right:4px" />{{ $t("用同款样板做一条 ") }}</el-button>
      </template>
    </el-dialog>

    <p class="legal">{{ $t("广场作品均由作者本人授权公开展示，版权归创作者所有；如需下架请到「我的工程」撤回。") }}</p>
  </div>
</template>

<style scoped>
.square { max-width: 1120px; margin: 0 auto; }
.head { display: flex; align-items: center; gap: 14px; margin-bottom: 16px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  background: var(--color-category-video); color: #fff;  flex: none; }
.h-txt { flex: 1; min-width: 0; }
.h-title { margin: 0; font-size: var(--font-size-page-title); font-weight: 600; }
.h-sub { margin: 2px 0 0; color: var(--el-text-color-secondary); font-size: var(--font-size-body); }

.filters { display: flex; align-items: center; gap: 12px; margin-bottom: 4px; }
.sp { flex: 1; }
.count { font-size: var(--font-size-meta); color: var(--el-text-color-secondary); font-variant-numeric: tabular-nums; }

/* 竖屏卡片墙：贴合短视频观感 */
.wall { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 16px; }
.card { cursor: pointer; border-radius: 12px; overflow: hidden; background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter); transition: transform .15s, box-shadow .15s; }
.card:hover { transform: translateY(-2px); box-shadow: 0 6px 18px rgba(16,24,40,.10); }
.poster { position: relative; overflow: hidden; aspect-ratio: 9 / 16; background: #111;
  display: flex; align-items: center; justify-content: center; }
.poster-image { position: absolute; inset: 0; z-index: 0; width: 100%; height: 100%;
  object-fit: cover; pointer-events: none; }
.poster-v { width: 100%; height: 100%; object-fit: cover; }
.play { position: absolute; z-index: 1; width: 44px; height: 44px; border-radius: 50%; color: #fff;
  background: rgba(0,0,0,.45); display: flex; align-items: center; justify-content: center; }
.dur { position: absolute; z-index: 1; right: 8px; bottom: 8px; font-size: var(--font-size-meta); color: #fff;
  background: rgba(0,0,0,.6); padding: 1px 6px; border-radius: 8px; font-variant-numeric: tabular-nums; }
.badge { position: absolute; z-index: 1; left: 8px; top: 8px; font-size: var(--font-size-meta); color: #fff; display: inline-flex;
  align-items: center; gap: 3px; background: linear-gradient(135deg,#f59e0b,#d97706);
  padding: 2px 7px; border-radius: 8px; }
.meta { padding: 10px 12px 12px; }
.t { font-size: var(--font-size-meta); font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sub { display: flex; align-items: center; gap: 10px; margin-top: 6px; font-size: var(--font-size-body);
  color: var(--el-text-color-secondary); }
.sub .stat { display: inline-flex; align-items: center; gap: 3px; font-variant-numeric: tabular-nums; }
.author { max-width: 76px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.player { width: 100%; max-height: 62vh; border-radius: 10px; background: #000; display: block; }
.dlg-title { font-size: var(--font-size-body); font-weight: 600; }
.desc { margin: 10px 0 0; font-size: var(--font-size-body); color: var(--el-text-color-regular); }
.dlg-meta { display: flex; gap: 14px; margin-top: 10px; font-size: var(--font-size-meta); color: var(--el-text-color-secondary); }
.dlg-meta span { display: inline-flex; align-items: center; gap: 4px; }

.empty { padding: 56px 0; text-align: center; color: var(--el-text-color-secondary); font-size: var(--font-size-meta); }
.empty .hint { margin-top: 8px; font-size: var(--font-size-meta); color: var(--el-text-color-placeholder); }
.spin { animation: spin 1s linear infinite; vertical-align: -3px; }
@keyframes spin { to { transform: rotate(360deg); } }
.legal { margin-top: 28px; font-size: var(--font-size-meta); color: var(--el-text-color-placeholder); }

@media (max-width: 768px) {
  .wall { grid-template-columns: repeat(2, 1fr); gap: 12px; }
}
</style>
