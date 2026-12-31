<script setup>
import { computed } from 'vue';
import { orderedShots, shotTitle, promptNotes } from '../video-insights/prompt-text.js';
const props=defineProps({ draft:Object, modified:Boolean });
defineEmits(['copy','copy-all','save','reset']);
const shots=computed(()=>orderedShots(props.draft));
const notes=computed(()=>promptNotes(props.draft));
</script>
<template>
  <section class="prompt-result" :aria-label="$t(&quot;生成提示词&quot;)">
    <h2>{{ $t("视频生成提示词") }}</h2>
    <template v-if="draft">
      <p class="hint">{{ $t("可编辑后直接复制给视频生成 AI。修改为当前页面草稿，原报告保持不变。") }}</p>
      <div class="prompt-actions"><el-tag v-if="modified" type="warning">{{ $t("已编辑草稿") }}</el-tag><el-button @click="$emit('copy-all')">{{ $t("复制全部") }}</el-button><el-button @click="$emit('save')">{{ $t("保存 TXT") }}</el-button><el-button text @click="$emit('reset')">{{ $t("恢复原文") }}</el-button></div>
      <h3>{{ $t("整体生成提示词") }}</h3>
      <el-input v-model="draft.overall.text" :aria-label="$t(&quot;整体生成提示词&quot;)" type="textarea" :autosize="{minRows:6,maxRows:24}" />
      <el-button text @click="$emit('copy',draft.overall.text)">{{ $t("复制整体") }}</el-button>
      <h3 v-if="shots.length">{{ $t("分镜提示词") }}</h3>
      <article v-for="(shot,i) in shots" :key="shot.shot_id" class="prompt-shot">
        <h4>{{ shotTitle(shot,i) }}</h4>
        <el-input v-model="shot.text" :aria-label="$t(&quot;镜头 {p0} 提示词&quot;, { p0: i+1 })" type="textarea" :autosize="{minRows:3,maxRows:18}" />
        <el-button text @click="$emit('copy',shot.text)">{{ $t("复制此镜头") }}</el-button>
      </article>
      <section v-if="notes.length"><h3>{{ $t("补充说明") }}</h3><p v-for="note in notes" :key="note">{{ note }}</p></section>
    </template>
    <el-empty v-else :description="$t(&quot;此报告尚无生成提示词；处理中请稍候，历史报告可展开分析依据查看已有内容。&quot;)" />
  </section>
</template>
<style scoped>
.prompt-result{min-width:0;line-height:1.7}.prompt-result h2{font-size:var(--font-section-title);font-weight:700;line-height:var(--line-section-title)}.prompt-result h3{font-size:var(--font-card-title);margin:24px 0 12px; font-weight:600; }.prompt-result h4{font-size:var(--font-label); font-weight:600;}.prompt-actions{display:flex;gap:8px;flex-wrap:wrap}.prompt-actions .el-button{margin-left:0}.hint{font-size: var(--font-meta);color:var(--color-text-secondary)}.prompt-shot{border-top:1px solid var(--color-border-secondary,#e5e7eb);margin-top:16px;padding-top:8px}p{overflow-wrap:anywhere}
</style>
