<script setup>
// 「全能下载工作台」网页端引导页 —— **只有 UI，没有功能**。
//
// 为什么网页端做不了：整套采集/下载跑在用户本机的后端组件里（浏览器自动化 + 抓包 +
// 各平台登录 Cookie），Cookie 与下载文件都只落在本机。浏览器页面既起不了这个组件，
// 也不该把用户的平台 Cookie 传到服务器，所以网页端只展示能力、引导装桌面端。
//
// 微信生态仅对当前有效 SVIP 展示，所有卡片仍明确标识桌面端能力。
import { computed } from 'vue'
import { useUser } from '../store'
import { useVerifiedSvip } from '../shared/useVerifiedSvip.mjs'
import { ElMessage } from '../i18n/messages.js'
import { DownloadCloud, MonitorSmartphone, ShieldCheck, HardDrive, Zap, Info } from '../icons/index.js'
import { downloadWorkbenchGroups } from '../dlCatalog'
import { platformLogoFor } from '../platformLogos'
import { DESKTOP_DL_WORKBENCH_DOWNLOADS as downloads } from '../desktopDownloads'
const { allowed: isSvip } = useVerifiedSvip(useUser())
const groups = computed(() => downloadWorkbenchGroups(isSvip.value))

// 卡片一律点不动。用 button + 提示而不是 disabled：disabled 拿不到点击事件，
// 用户点了毫无反应会以为页面坏了，而不是「这里本来就要去桌面端」。
function hint(name) {
  ElMessage.info(`「${name}」需要在桌面客户端中使用，请先下载安装`)
}

const WHY = [
  { icon: HardDrive, title: '全程在你本机运行', color: 'green',
    desc: '采集与下载由本机组件完成，文件直接落到你自己选的目录，不经过服务器中转。' },
  { icon: ShieldCheck, title: '登录 Cookie 只存本机', color: 'blue',
    desc: '各平台的登录态保存在你自己的电脑上，不上传、不托管，账号安全由你掌控。' },
  { icon: Zap, title: '批量任务不受浏览器限制', color: 'purple',
    desc: '长时间批量采集、断点续传、并发下载，浏览器标签页做不到，桌面端可以。' },
]
</script>

<template>
  <div>
    <h2 class="page-title">{{ $t("全能下载工作台") }}</h2>

    <!-- 引导卡：本页唯一的主按钮（下载 Windows 版），其余为次级 -->
    <section class="lead vivid-card vc-blue">
      <span class="vtile lead-ic vt-blue"><DownloadCloud :size="32" weight="fill" /></span>
      <div class="lead-body">
        <h3 class="lead-title">{{ $t("这项功能在桌面客户端里使用") }}</h3>
        <p class="lead-desc">{{ $t(" 抖音 / 快手 / 小红书 / B站 的批量采集与下载，全程在你本机运行。 网页端仅展示功能范围，下载安装桌面客户端后即可使用。 ") }}</p>
        <div class="lead-actions">
          <a v-for="d in downloads" :key="d.key" :href="d.url" download class="dl-btn"
             :class="{ primary: d.primary }">
            <component :is="d.icon" :size="16" /> {{ $t(d.label) }}
          </a>
        </div>
        <p class="lead-hint">
          <MonitorSmartphone :size="13" />{{ $t(" 支持 Windows 与 macOS；Mac 安装包仅支持 Apple M 系列芯片。 开通 VIP 即可使用。 ") }}</p>
      </div>
    </section>

    <!-- 为什么只能在桌面端 -->
    <section class="why">
      <div v-for="w in WHY" :key="w.title" class="why-item vivid-card" :class="'vc-' + w.color">
        <span class="vtile why-ic" :class="'vt-' + w.color"><component :is="w.icon" :size="32" weight="fill" /></span>
        <div>
          <div class="why-title">{{ $t(w.title) }}</div>
          <div class="why-desc">{{ $t(w.desc) }}</div>
        </div>
      </div>
    </section>

    <!-- 功能一览：展示用，点击只提示去桌面端 -->
    <section v-for="g in groups" :key="g.key" class="grp">
      <div class="grp-head">
        <h3 class="grp-name">{{ $t(g.name) }}</h3>
        <span class="grp-desc">{{ $t(g.desc) }}</span>
      </div>
      <div class="grid">
        <button v-for="t in g.tools" :key="t.name" type="button"
                class="tool vivid-card" :class="'vc-' + t.color" @click="hint(t.name)">
          <span class="vtile tile" :class="t.platform ? 'platform-tile' : 'vt-' + t.color"><img v-if="t.platform" :src="platformLogoFor(t.platform)" alt="" /><component v-else :is="t.icon" :size="32" weight="fill" /></span>
          <span class="t-head">
            <span class="t-name">{{ $t(t.name) }}</span>
            <span class="t-badge">{{ $t("桌面端") }}</span>
          </span>
          <span class="t-desc">{{ $t(t.desc) }}</span>
        </button>
      </div>
    </section>
    <p class="platform-credit">{{ $t("快手标志图片来源：快手网站（kuaishou.com）") }}</p>

    <!-- 免责声明：与桌面端 DlHub.vue 同一份文案，改一处要同步另一处 -->
    <footer class="disclaimer">
      <span class="dc-ic"><Info :size="15" /></span>
      <div>
        <div class="dc-title">{{ $t("免责声明") }}</div>
        <p class="dc-body">{{ $t(" 本批量下载功能仅供采集你本人在各平台账号内的数据使用（如你自己发布的内容、你自己账号下的数据）， 不得用于采集他人内容，不得作为商业软件对外提供或用于任何商业用途。 使用者应自行遵守各平台的用户协议及相关法律法规，因违规使用产生的一切后果由使用者自行承担。 ") }}</p>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.page-title { margin: 0 0 16px; }

/* 引导卡 */
.lead { display: flex; gap: 16px; padding: 22px 24px; border-radius: var(--radius-lg); margin-bottom: 20px; }
.lead-ic { width: 56px; height: 56px; border-radius: 50%; color: #fff; flex: none; }
.lead-body { min-width: 0; }
.lead-title { font-size: var(--font-size-card-title); font-weight: 600; margin: 0 0 6px; color: var(--color-text-primary); }
.lead-desc { font-size: var(--font-size-body); line-height: 1.7; color: var(--color-text-secondary); margin: 0 0 14px; max-width: 720px; }
.lead-actions { display: flex; flex-wrap: wrap; gap: 10px; }
.dl-btn {
  display: inline-flex; align-items: center; gap: 6px; cursor: pointer;
  height: 38px; padding: 0 16px; border-radius: var(--radius-m);
  font-size: var(--font-size-meta); font-weight: 600; text-decoration: none;
  border: 1px solid var(--color-border-primary);
  background: var(--color-fill-white, #fff); color: var(--color-text-primary);
  transition: border-color .15s, transform .15s;
}
.dl-btn:hover { border-color: rgba(199, 210, 254, .6); transform: translateY(-1px); }
/* 每屏唯一的主渐变按钮（DESIGN-SYSTEM 4.x） */
.dl-btn.primary { background: var(--grad-primary); color: #fff; border-color: transparent; box-shadow: var(--grad-shadow); }
.lead-hint {
  display: flex; align-items: flex-start; gap: 6px;
  font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-tertiary); margin: 12px 0 0;
}
.lead-hint svg { flex: none; margin-top: 2px; }

/* 为什么只能在桌面端 */
.why { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 12px; margin-bottom: 26px; }
.why-item { display: flex; gap: 12px; padding: 16px; border-radius: var(--radius-lg); }
.why-ic { width: 56px; height: 56px; border-radius: 50%; color: #fff; flex: none; }
.why-title { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-primary); }
.why-desc { font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-secondary); margin-top: 3px; }

/* 功能一览 */
.grp { margin-bottom: 26px; }
.grp-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
.grp-name { font-size: var(--font-size-section-title); font-weight: 700; margin: 0; line-height: 1.2; padding-left: 10px; border-left: 3px solid #2563eb; }
.grp-desc { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }

.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 240px), 1fr)); gap: 12px; }
.tool {
  display: flex; flex-direction: column; align-items: flex-start;
  padding: 16px; text-align: left; font: inherit; cursor: pointer;
  border-radius: 16px; border: 1px solid var(--color-border-secondary);
  transition: transform .16s, box-shadow .16s;
}
.tool:hover { border-color: var(--color-card-hover-border); box-shadow: var(--shadow-bottom); }
.tile { width: 56px; height: 56px; border-radius: 50%; color: #fff; margin-bottom: 12px; }
.tile.platform-tile { background: transparent; border-radius: 12px; }
.tile.platform-tile img { width: 56px; height: 56px; object-fit: contain; }
.platform-credit { margin: 0 0 16px; color: var(--color-text-tertiary); font-size: 12px; }
.t-head { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.t-name { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.t-badge {
  font-size: var(--font-size-meta); font-weight: 600; line-height: 1; padding: 3px 7px;
  border-radius: var(--radius-pill);
  background: rgba(199, 210, 254, .12); color: var(--color-text-brand); border: 1px solid rgba(199, 210, 254, .3);
}
.t-desc { font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-secondary); margin-top: 4px; }

/* 免责声明 */
.disclaimer {
  display: flex; gap: 10px; padding: 14px 16px; margin-top: 8px;
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-lg);
  background: rgba(255, 255, 255, .03);
}
.dc-ic { color: var(--color-text-tertiary); flex: none; margin-top: 1px; }
.dc-title { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-secondary); margin-bottom: 4px; }
.dc-body { font-size: var(--font-size-meta); line-height: 1.75; color: var(--color-text-tertiary); margin: 0; }

@media (max-width: 768px) {
  .lead { flex-direction: column; gap: 12px; padding: 18px; }
}
</style>
