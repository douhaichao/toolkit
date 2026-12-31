<template>
  <div class="page">
    <header class="page-head">
      <h2 class="title">{{ $t("音色库") }}</h2>
      <p class="subtitle">{{ $t("录一段或上传一段你的声音，起个名字复刻成专属音色。") }}<b>{{ $t("只需创建一次") }}</b>{{ $t("，之后在「数字人合成」里按名字选用即可，不用每次重录。") }}</p>
    </header>

    <el-card class="card" shadow="never">
      <VoiceManager />
    </el-card>

    <p class="foot">{{ $t("音色保存在阿里云百炼（内置 Key，无需配置）；录音/上传的音频会在本机留档。声音仅用于生成你自己的成片。") }}</p>
  </div>
</template>

<script setup>
import VoiceManager from '../components/VoiceManager.vue'
</script>

<style scoped>
.page { max-width: 760px; margin: 0 auto; padding: var(--space-xl); }
.page-head { margin-bottom: var(--space-lg); }
.title { margin: 0 0 4px; font-size: 20px; color: var(--color-text-primary); }
.subtitle { margin: 0; font-size: var(--font-body); line-height: 1.6; color: var(--color-text-tertiary);  font-weight: 400;}
.card { margin-bottom: var(--space-md); }
.foot { margin: 0; font-size: var(--font-meta); line-height: 1.6; color: var(--color-text-tertiary); }
</style>
