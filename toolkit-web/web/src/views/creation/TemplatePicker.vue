<template>
  <section class="ct-card" :aria-label="$t(&quot;选择模板&quot;)">
    <h3>{{ $t("选择一个模板开始") }}</h3><p class="ct-help">{{ $t("从喜欢的风格开始，修改文字、颜色和图片，做成自己的作品。下方为示例效果，图片需换成你自己的素材。") }}</p>
    <p v-if="!recipes.length" class="ct-notice">{{ $t(unavailableReason || '模板暂不可用，请稍后刷新。') }}</p>
    <div class="ct-recipe-grid"><article v-for="recipe in recipes" :key="recipe.id" class="ct-recipe">
      <div class="ct-recipe-cover"><img v-if="samples[recipe.id]" :src="samples[recipe.id]" :alt="$t(recipe.name + '模板示例')" />
      <p v-else class="ct-help">{{ $t("样例图片暂未载入") }}</p>
      </div>
      <p class="ct-recipe-category">{{ $t(recipe.category) }}</p>
      <h4>{{ $t(recipe.name) }}</h4><p class="ct-recipe-description">{{ $t(recipe.description) }}</p><p class="ct-help">{{ $t(recipe.samplePages.length) }}{{ $t(" 页示例 · 文字可编辑") }}<span v-if="recipe.id === 'image-title'">{{ $t(" · 需选择 1 张图片") }}</span></p>
      <button type="button" :disabled="disabled" @click="$emit('choose', { recipeId: recipe.id, name: recipe.name })">{{ $t("使用模板") }}</button>
    </article></div>
    <h4>{{ $t("我的私有模板") }}</h4><p v-if="!templates.length" class="ct-help">{{ $t("保存一份版式后，可另存为私有模板。") }}</p>
    <ul class="ct-record-list"><li v-for="item in templates" :key="item.id"><span>{{ item.name }}{{ $t(" · 修订 ") }}{{ $t(item.revision) }} {{ $t(item.archived ? '（已归档）' : '') }}</span><div class="ct-actions"><button type="button" :disabled="disabled || item.archived" @click="$emit('choose', { templateRevisionId: item.revisionId, name: item.name })">{{ $t("创建独立版式") }}</button><button type="button" :disabled="disabled" @click="$emit('archive',item)">{{ $t(item.archived ? '恢复模板' : '归档模板') }}</button></div></li></ul>
  </section>
</template>
<script setup>
defineProps({recipes:{type:Array,default:()=>[]},templates:{type:Array,default:()=>[]},samples:{type:Object,default:()=>({})},disabled:Boolean,unavailableReason:String})
defineEmits(['choose','archive'])
</script>
