<template>
  <div class="guide">
    <p class="intro">
      {{ $t(g.intro) }}
      {{ $t("下图为示意，实际控制台界面以官方为准。") }}
    </p>

    <!-- 步骤 1：进入 API Key 页面 -->
    <section class="card c-green">
      <header class="card-head">
        <div class="tile"><LogIn :size="22" /></div>
        <div class="head-txt">
          <div class="step-no">{{ $t("第 1 步") }}</div>
          <h3 class="step-title">{{ $t('登录后进入「{page}」页面', { page: g.navLabel }) }}</h3>
        </div>
      </header>
      <p class="desc" v-html="g.step1Desc"></p>

      <p class="desc">请核对所选服务商和项目，再打开凭据管理页。 / Check the provider and project before opening key management.</p>

    </section>

    <!-- 步骤 2：创建 API Key -->
    <section class="card c-blue">
      <header class="card-head">
        <div class="tile"><KeyRound :size="22" /></div>
        <div class="head-txt">
          <div class="step-no">{{ $t("第 2 步") }}</div>
          <h3 class="step-title">{{ $t("创建 API Key") }}</h3>
        </div>
      </header>
      <p class="desc" v-html="g.step2Desc"></p>

      <p class="desc">按需设置权限与预算，密钥只保存在自己的受信设备上。 / Limit permissions and spending. Keep the key on a trusted device.</p>

    </section>

    <!-- 步骤 3：复制密钥并填入本页 -->
    <section class="card c-purple">
      <header class="card-head">
        <div class="tile"><ClipboardCheck :size="22" /></div>
        <div class="head-txt">
          <div class="step-no">{{ $t("第 3 步") }}</div>
          <h3 class="step-title">{{ $t("复制密钥，填进本页输入框") }}</h3>
        </div>
      </header>
      <p class="desc">
        {{ $t("复制生成的") }} <span class="mono">sk-</span> {{ $t("开头密钥（") }}<b>{{ $t("只显示一次，请先复制保存") }}</b>{{ $t("），\r\n        粘贴到本页「") }}{{ $t(g.label) }}{{ $t("」输入框，点「保存到本地」即可。") }}
      </p>

    </section>

    <div class="links">
      <div class="links-title"><ExternalLink :size="20" /> {{ $t("常用入口（复制到浏览器打开）") }}</div>
      <div class="link-row"><span>{{ $t(g.label) }} · {{ $t(g.navLabel) }}</span><span class="mono selectable">{{ g.url }}</span></div>

    </div>
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

import { computed } from 'vue'
import { LogIn, KeyRound, ClipboardCheck, ExternalLink } from '../icons/index.js'

const props = defineProps({ platform: { type: String, required: true } })

const GUIDES = computed(() => ({
  deepseek: {
    label: 'DeepSeek',
    navLabel: 'API keys',
    url: 'https://platform.deepseek.com/api_keys',
    intro: translate("文案优化用你自己的 DeepSeek 账号（费用走你的 Key）。按下面 3 步在 DeepSeek 开放平台拿到 API Key，填进本页即可。"),
    step1Desc: translate("打开 <span class=\"mono\">platform.deepseek.com</span> 并登录，点左侧的「<b>API keys</b>」。"),
    step2Desc: translate("点「<b>创建 API key</b>」→ 弹窗里填个名称（如 <span class=\"mono\">toolkit</span>）→ 点「<b>创建</b>」。"),
  },
  qwen: {
    label: translate("阿里百炼"),
    navLabel: 'API Key',
    url: 'https://bailian.console.aliyun.com/cn-beijing/model/settings/api-key',
    intro: translate("CYOK 模式下，文案优化、AI 短视频与图像生成、数字人 Wan 3.0 及其参考配音使用你自己的阿里百炼 Key，模型费用走你的阿里云账户。数字人另需同一华北2（北京）业务空间 ID。按下面 3 步创建 API Key，填进本页即可。"),
    step1Desc: translate("打开阿里云百炼控制台并登录，确认地域为「<b>华北2（北京）</b>」，进入「<b>API Key</b>」页面；如提示开通，先按控制台提示完成。"),
    step2Desc: translate("点「<b>创建 API Key</b>」，选择与你填写的北京业务空间 ID 相同的业务空间；按实际模型所需权限配置后确认。"),
  },
}))

const provider = computed(() => props.platform === 'qwen' ? 'qwen' : 'deepseek')
const g = computed(() => GUIDES.value[provider.value])
</script>

<style scoped>
.guide { font-size: var(--font-meta); color: var(--color-text-secondary); }
.intro { line-height: 1.75; margin: 0 0 var(--space-md); color: var(--color-text-tertiary); }
.intro b { color: var(--color-text-primary); font-weight: 600; }

.reg-callout {
  display: flex; align-items: center; gap: var(--space-md);
  padding: var(--space-md) var(--space-lg); margin: 0 0 var(--space-xl);
  border-radius: 14px; background: linear-gradient(135deg, #eff4ff 0%, #f5f0ff 100%);
  border: 1px solid var(--color-border-primary);
}
.reg-ic {
  width: 40px; height: 40px; border-radius: 12px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  background: var(--grad-primary); color: #fff; box-shadow: var(--grad-shadow);
}
.reg-txt { flex: 1; min-width: 0; }
.reg-title { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); }
.reg-desc { font-size: var(--font-body); color: var(--color-text-tertiary); margin-top: 2px;  font-weight: 400;}
.reg-btn {
  flex-shrink: 0; border: none; cursor: pointer;
  padding: 8px 16px; border-radius: var(--radius-pill);
  background: var(--grad-primary); color: #fff; font-size: var(--font-label); font-weight: 600;
  box-shadow: var(--grad-shadow); transition: filter .15s ease;
}
.reg-btn:hover { filter: brightness(1.06); }

.card {
  border-radius: 18px; padding: var(--space-xl); margin-bottom: var(--space-lg);
  border: 1px solid rgba(255, 255, 255, 0.6);
  box-shadow: 0 8px 24px rgba(16, 24, 40, 0.08), 0 1px 2px rgba(16, 24, 40, 0.04);
}
.card-head { display: flex; align-items: center; gap: var(--space-md); margin-bottom: var(--space-md); }
.tile {
  width: 48px; height: 48px; border-radius: 14px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center; color: #fff;
}
.step-no { font-size: var(--font-meta); font-weight: 600; letter-spacing: .3px; }
.step-title { font-size:var(--font-card-title); font-weight: 600; color: var(--color-text-primary); margin: 2px 0 0; }
.desc { line-height: 1.75; margin: 0 0 var(--space-md); color: var(--color-text-secondary); }
.desc :deep(b) { color: var(--color-text-primary); font-weight: 600; }
.shot { width: 100%; height: auto; display: block; border-radius: 14px; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--color-text-primary); }

/* 每张卡片的渐变底色 + 彩色渐变图标块（亮色渐变风格） */
.c-green  { background: linear-gradient(135deg, #f0fdf4, #dcfce7); }
.c-green  .tile { background: linear-gradient(135deg, #22c55e, #16a34a); box-shadow: 0 8px 16px rgba(34, 197, 94, .3); }
.c-green  .step-no { color: #16a34a; }
.c-blue   { background: linear-gradient(135deg, #eff6ff, #dbeafe); }
.c-blue   .tile { background: linear-gradient(135deg, #3b82f6, #2563eb); box-shadow: 0 8px 16px rgba(59, 130, 246, .3); }
.c-blue   .step-no { color: #2563eb; }
.c-purple { background: linear-gradient(135deg, #faf5ff, #f3e8ff); }
.c-purple .tile { background: linear-gradient(135deg, #a855f7, #7c3aed); box-shadow: 0 8px 16px rgba(168, 85, 247, .3); }
.c-purple .step-no { color: #7c3aed; }

/* 第 3 步表单示意 */
.form-mock {
  background: rgba(255, 255, 255, 0.75); border-radius: 14px; padding: var(--space-md) var(--space-lg);
  border: 1px solid rgba(255, 255, 255, 0.9);
}
.frow { display: flex; align-items: center; gap: var(--space-md); padding: var(--space-sm) 0; }
.flabel { width: 92px; flex-shrink: 0; color: var(--color-text-tertiary); font-size: var(--font-label); }
.finput {
  flex: 1; min-width: 0; background: #fff; border: 1px solid var(--color-border-secondary);
  border-radius: var(--radius-m); padding: 6px 10px; font-size: var(--font-meta);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.ftag {
  flex-shrink: 0; font-size: var(--font-meta); color: var(--color-text-brand); background: var(--primitive-light-brown-3);
  padding: 2px 8px; border-radius: var(--radius-pill);
}

.links { margin-top: var(--space-xl); padding: var(--space-lg); border-radius: 14px; background: var(--color-fill-primary); }
.links-title { display: flex; align-items: center; gap: 6px; font-weight: 600; color: var(--color-text-primary); margin-bottom: var(--space-md); }
.link-row { display: flex; justify-content: space-between; gap: var(--space-md); padding: 5px 0; }
.link-row > span:first-child { color: var(--color-text-tertiary); flex-shrink: 0; }
</style>
