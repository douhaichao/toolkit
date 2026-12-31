<script setup>
defineProps({ guided: Object })
const emit=defineEmits(['asset'])
</script>
<template>
  <section v-if="guided.active.value" class="guided-generation">
    <div class="guided-heading"><strong>{{ $t("作品创作接力") }}</strong><el-button @click="guided.back">{{ $t("返回作品，继续交付") }}</el-button></div>
    <p v-if="guided.context.value">{{ guided.context.value.project.title }}{{ $t(" · 脚本版本 ") }}{{ $t(guided.context.value.selection.versionId) }}</p>
    <p role="status">{{ $t(guided.status.value) }}</p>
    <el-alert v-if="guided.error.value" :title="$t(guided.error.value)" type="warning" :closable="false" show-icon />
    <p class="guided-note">{{ $t("生成前保存输入和报价。结果未知时只查询原任务；部分产物不会视作完整成片。本机证据保留原设备限制。") }}</p>
    <div v-if="guided.dirty.value" class="guided-actions"><span>{{ $t("正文尚未保存为脚本版本") }}</span><el-button :disabled="guided.busy.value || !!guided.row.value" @click="guided.saveScript">{{ $t("将修改保存为新脚本版本") }}</el-button></div>
    <template v-if="guided.row.value">
      <p v-if="guided.row.value.input?.scriptVersion">{{ $t("原尝试使用脚本版本 ") }}{{ $t(guided.row.value.input.scriptVersion.versionId) }}{{ $t("，保留 ") }}{{ $t(guided.row.value.input.assetRefs.length) }}{{ $t(" 项素材引用。") }}</p>
      <p v-if="guided.row.value.quoteSnapshot" class="guided-note"><template v-if="guided.row.value.quoteSnapshot.mode==='official'"><template v-if="Number.isFinite(guided.row.value.quoteSnapshot.amount)">{{ $t("当时预估 ¥") }}{{ $t(guided.row.value.quoteSnapshot.amount.toFixed(2)) }}；</template><template v-else>{{ $t("当时未确定预估金额；") }}</template>{{ $t("实际费用待核实，以原服务账单为准。") }}</template><template v-else>{{ $t("由供应商外部计费，金额未知，请在供应商账单核实。") }}</template></p>
      <div class="guided-actions">
        <el-button :loading="guided.busy.value" :disabled="guided.row.value.remoteOnly" @click="guided.recover">{{ $t("只读核实原任务") }}</el-button>
        <el-button v-if="(['succeeded','partial'].includes(guided.row.value.state) || guided.row.value.partialEvidence) && !guided.row.value.output" :loading="guided.busy.value" :disabled="guided.row.value.remoteOnly" @click="guided.save">{{ $t("保存真实产物到作品") }}</el-button>
        <el-button :disabled="guided.busy.value" @click="guided.newAttempt">{{ $t("准备新的生成尝试") }}</el-button>
      </div>
      <template v-if="guided.row.value.result">
        <audio v-if="guided.row.value.mediaKind==='audio'" :src="guided.row.value.result" controls :aria-label="$t(&quot;已完成配音预览&quot;)" />
        <video v-else :src="guided.row.value.result" controls preload="metadata" :aria-label="$t(&quot;原任务结果预览&quot;)" />
        <p class="guided-note">{{ $t("供应商临时结果预览。保存成功后可回作品查看和导出确切文件。") }}</p>
      </template>
      <p v-if="guided.row.value.output">{{ $t("产物版本 ") }}{{ $t(guided.row.value.output.outputRevisionId) }}{{ $t(" 已登记，可返回作品准备交付。") }}</p>
    </template>
    <details v-else-if="guided.assets.value.length"><summary>{{ $t("选择作品已关联的素材") }}</summary>
      <div v-for="asset in guided.assets.value" :key="asset.id" class="guided-heading"><span>{{ asset.name }} · {{ $t(asset.kind) }}</span><el-button :disabled="guided.busy.value || !!asset.archived_at || !['available','device_required'].includes(asset.availability)" @click="emit('asset',asset)">{{ $t("用于本次制作") }}</el-button></div>
    </details>
  </section>
</template>
<style scoped>
.guided-generation{background:#fff;border:1px solid #ded5ef;border-radius:12px;padding:18px;margin:0 0 18px;color:#0e1318}.guided-heading,.guided-actions{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.guided-heading strong{font-size:18px;font-weight:600}.guided-generation video{max-width:100%;max-height:280px;border-radius:8px;margin-top:12px}.guided-generation audio{max-width:100%;margin-top:12px}.guided-generation p{line-height:1.6;margin:8px 0}.guided-note{color:#686b70;font-size:14px}.guided-actions{justify-content:flex-start;margin-top:12px}.guided-heading{margin:6px 0}
</style>
