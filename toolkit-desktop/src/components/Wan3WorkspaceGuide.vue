<template>
  <div class="workspace-guide">
    <p>{{ $t("数字人 Wan 3.0 的 CYOK 模式需要北京业务空间 ID，以及属于同一业务空间的百炼 API Key。模型费用由你的阿里云账户支付。") }}</p>
    <p>{{ $t("控制台地址（可复制到浏览器）：") }}<span class="console-url selectable">https://bailian.console.aliyun.com/cn-beijing/model/settings/api-key</span></p>
    <ol>
      <li>{{ $t("打开阿里云百炼控制台并登录；如提示开通服务，先按控制台提示完成开通。") }}</li>
      <li>{{ $t("确认右上角地域为「华北2（北京）」，再打开顶部的业务空间下拉菜单。") }}</li>
      <li>{{ $t("在下拉菜单中复制「业务空间 ID」。不要复制「API Host」或「API Key」填到业务空间 ID 栏。") }}</li>
      <li>{{ $t("确认你的百炼 API Key 属于同一业务空间，并已获得 Wan 3.0 及所选配音模型的使用权限；返回本页，将 Key 和业务空间 ID 分别填入对应栏，再点「保存到本地」。") }}</li>
    </ol>
    <figure>
      <el-image ref="workspaceImage" :src="workspaceShot" :preview-src-list="[workspaceShot]" fit="contain"
        :alt="$t(&quot;阿里云百炼北京业务空间菜单示例，业务空间 ID 和 API Host 已遮盖；点击放大&quot;)" />
      <button type="button" class="preview-button" :aria-label="$t(&quot;放大查看示例图&quot;)" @click="workspaceImage?.showPreview()">{{ $t("放大查看示例图") }}</button>
      <figcaption>{{ $t("控制台示例：业务空间 ID 已遮盖。点击图片放大；实际页面以阿里云控制台为准。") }}</figcaption>
    </figure>
  </div>
</template>

<script setup>
import { ref } from 'vue'
const workspaceShot = ''
const workspaceImage = ref(null)
</script>

<style scoped>
.workspace-guide { color: var(--color-text-secondary); font-size: var(--font-body); line-height: 1.7; }
.workspace-guide p { margin: 0 0 var(--space-md); }
.workspace-guide ol { padding-left: 1.5em; margin: 0 0 var(--space-md); }
.workspace-guide li { margin-bottom: var(--space-sm); }
.workspace-guide figure { margin: 0; padding: var(--space-sm); background: #f8f9fc; border-radius: var(--radius-m); }
.workspace-guide .el-image { display: block; width: 100%; cursor: zoom-in; }
.workspace-guide figcaption { margin-top: var(--space-sm); color: var(--color-text-tertiary); font-size: var(--font-meta); }
.console-url { display: inline-block; overflow-wrap: anywhere; color: var(--color-text-brand); user-select: text; }
.preview-button { margin-top: var(--space-sm); border: 0; background: transparent; color: var(--color-text-brand); font: inherit; font-weight: 600; cursor: pointer; min-height: 44px; padding: 0 8px; }
.preview-button:focus-visible { outline: 2px solid #6941c6; outline-offset: 2px; border-radius: 4px; }
</style>
