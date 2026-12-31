<template>
  <!-- 会员状态未拉取完：先转圈，避免 SVIP 用户看到一闪而过的“需开通”误判 -->
  <div v-if="!user.membershipLoaded" class="dl-gate-loading" v-loading="true"
    :element-loading-text="$t(&quot;正在校验会员状态…&quot;)" />

  <!-- 非会员：整个全能下载工作台的唯一门禁（VIP 起放行） -->
  <div v-else-if="!allowed" class="dl-gate">
    <div class="dl-gate-card">
      <div class="dl-gate-ic"><LockKeyhole :size="30" /></div>
      <h2 class="dl-gate-title">{{ $t("全能下载工作台 · 会员专属") }}</h2>
      <p class="dl-gate-sub">
        {{ $t("抖音、快手、小红书、B站的批量采集与下载，以及各平台登录 Cookie 管理， 开通") }} <b>VIP</b> {{ $t("即可在本机使用。") }}
      </p>
      <div class="dl-gate-plats">
        <span v-for="p in plats" :key="p" class="dl-gate-chip">{{ $t(p) }}</span>
      </div>
      <div class="dl-gate-actions">
        <el-button type="primary" size="large" @click="user.openSubscribe('plans')">
          <template #icon><Crown :size="20" /></template>{{ $t("开通 / 升级会员") }}
        </el-button>
        <el-button size="large" :loading="refreshing" @click="refresh">{{ $t("已开通？刷新状态") }}</el-button>
      </div>
      <p class="dl-gate-hint">{{ $t("会员由管理员在后台开通；开通后点「刷新状态」即可解锁。") }}</p>
    </div>
  </div>

  <!-- VIP / SVIP：放行 -->
  <slot v-else />
</template>

<script setup>
// 工作台整体门禁：VIP 起放行（2026-08 从「仅 SVIP」放开）。
// 微信公众号/视频号另有一道逐 view 的限制（navCatalog.isDlSvipOnlyView()，由 DlHub /
// DlEmbed 各自拦），但**任何面向用户的文案都不提它** —— 对没权限的人整个隐藏即可。
import { computed, ref } from 'vue'
import { LockKeyhole, Crown } from '../icons/index.js'
import { useUser } from '../store'

const user = useUser()
const allowed = computed(() => user.userLevel === 'vip' || user.userLevel === 'svip')
const plats = ['抖音', '快手', '小红书', 'B站', '公共服务']

const refreshing = ref(false)
async function refresh() {
  if (refreshing.value) return
  refreshing.value = true
  try { await Promise.all([user.loadMe(), user.loadMembership()]) } catch (_) { /* 网络异常保持原状 */ }
  refreshing.value = false
}
</script>

<style scoped>
.dl-gate-loading { height: 100%; min-height: 360px; }
.dl-gate { display: flex; align-items: center; justify-content: center; min-height: calc(100vh - 96px); padding: var(--space-2xl); }
.dl-gate-card {
  max-width: 560px; text-align: center;
  background: var(--color-fill-white, #fff);
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg); padding: 40px 36px;
  box-shadow: 0 8px 28px rgba(31, 45, 80, .08);
}
.dl-gate-ic {
  width: 64px; height: 64px; border-radius: var(--radius-lg); margin: 0 auto 18px;
  display: flex; align-items: center; justify-content: center;
  background: var(--grad-primary); color: #fff; box-shadow: var(--grad-shadow);
}
.dl-gate-title { font-size: 20px; font-weight: 700; color: var(--color-text-primary); margin: 0 0 10px; }
.dl-gate-sub { font-size: var(--font-meta); line-height: 1.7; color: var(--color-text-secondary); margin: 0 0 18px; }
.dl-gate-sub b { color: var(--color-text-brand); }
.dl-gate-plats { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; margin-bottom: 24px; }
.dl-gate-chip {
  font-size: var(--font-label); padding: 4px 12px; border-radius: var(--radius-pill);
  background: #eff4ff; color: var(--color-text-brand); border: 1px solid #dbe4ff;
}
.dl-gate-actions { display: flex; gap: 12px; justify-content: center; flex-wrap: wrap; }
.dl-gate-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); margin: 16px 0 0; }
</style>
