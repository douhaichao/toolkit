<template>
  <div class="guide">
    <p class="intro">
      {{ $t("合成用你自己的火山方舟账号（费用走你的 Key）。按下面 4 步在") }}
      <b>{{ $t("火山引擎 · 火山方舟控制台") }}</b> {{ $t("拿到配置，填进「合成设置」即可开始。\r\n      下图为示意，实际控制台界面以火山官方为准。") }}
    </p>

    <!-- 步骤 1：开通模型 -->
    <section class="card c-green">
      <header class="card-head">
        <div class="tile"><PackageCheck :size="22" /></div>
        <div class="head-txt">
          <div class="step-no">{{ $t("第 1 步") }}</div>
          <h3 class="step-title">{{ $t("开通视频生成 / 数字人模型") }}</h3>
        </div>
      </header>
      <p class="desc">{{ $t("左侧进入「开通管理」，找到所需模型，点「开通」（部分模型需实名/授权）。") }}</p>
      <p class="desc">确认服务地区和计费规则。 / Check the region and pricing.</p>

    </section>

    <!-- 步骤 2：创建 API Key -->
    <section class="card c-blue">
      <header class="card-head">
        <div class="tile"><KeyRound :size="22" /></div>
        <div class="head-txt">
          <div class="step-no">{{ $t("第 2 步") }}</div>
          <h3 class="step-title">{{ $t("创建 API Key（ark- 开头的密钥）") }}</h3>
        </div>
      </header>
      <p class="desc">{{ $t("进入「API Key 管理」→ 点「创建 API Key」→ 复制生成的") }} <span class="mono">ark-</span> {{ $t("密钥。") }}</p>
      <p class="desc">按项目创建凭据并限制权限。 / Scope credentials to the project.</p>

    </section>

    <!-- 步骤 3：获取模型 / 接入点 id -->
    <section class="card c-purple">
      <header class="card-head">
        <div class="tile"><Boxes :size="22" /></div>
        <div class="head-txt">
          <div class="step-no">{{ $t("第 3 步") }}</div>
          <h3 class="step-title">{{ $t("获取「模型 / 接入点 id」") }}</h3>
        </div>
      </header>
      <p class="desc">{{ $t("到「在线推理」创建推理接入点，复制") }} <span class="mono">ep-</span> {{ $t("开头的接入点 ID（或直接用模型的 Model ID）。") }}</p>
      <p class="desc">确认所选端点与项目匹配。 / Verify the endpoint belongs to this project.</p>

    </section>

    <!-- 步骤 4：填进桌面端 -->
    <section class="card c-orange">
      <header class="card-head">
        <div class="tile"><SlidersHorizontal :size="22" /></div>
        <div class="head-txt">
          <div class="step-no">{{ $t("第 4 步") }}</div>
          <h3 class="step-title">{{ $t("填进桌面端「合成设置」") }}</h3>
        </div>
      </header>
      <p class="desc">{{ $t("把上面拿到的内容对号入座，保存即可开始合成：") }}</p>

    </section>

    <div class="links">
      <div class="links-title"><ExternalLink :size="20" /> {{ $t("常用入口（复制到浏览器打开）") }}</div>
      <div class="link-row"><span>{{ $t("火山方舟控制台") }}</span><span class="mono selectable">https://console.volcengine.com/ark</span></div>
      <div class="link-row"><span>{{ $t("API Key 管理") }}</span><span class="mono selectable">https://console.volcengine.com/ark/region:ark+cn-beijing/apiKey</span></div>
    </div>
  </div>
</template>

<script setup>
// 图文引导：教用户去火山方舟控制台获取 Key / 模型 id / Base URL。

import { PackageCheck, KeyRound, Boxes, SlidersHorizontal, ExternalLink } from '../icons/index.js'
</script>

<style scoped>
.guide { font-size: var(--font-meta); color: var(--color-text-secondary); }
.intro { line-height: 1.75; margin: 0 0 var(--space-xl); color: var(--color-text-tertiary); }
.intro b { color: var(--color-text-primary); font-weight: 600; }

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
.c-orange { background: linear-gradient(135deg, #fff7ed, #ffedd5); }
.c-orange .tile { background: linear-gradient(135deg, #fb923c, #ea580c); box-shadow: 0 8px 16px rgba(249, 115, 22, .3); }
.c-orange .step-no { color: #ea580c; }

/* 第 4 步表单示意 */
.form-mock {
  background: rgba(255, 255, 255, 0.75); border-radius: 14px; padding: var(--space-md) var(--space-lg);
  border: 1px solid rgba(255, 255, 255, 0.9);
}
.frow { display: flex; align-items: center; gap: var(--space-md); padding: var(--space-sm) 0; }
.frow + .frow { border-top: 1px solid rgba(16, 24, 40, 0.06); }
.flabel { width: 150px; flex-shrink: 0; color: var(--color-text-tertiary); font-size: var(--font-label); }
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
