<script setup>
import { computed, ref, watch } from 'vue'
import { ossImageUrl } from './ossImageUrl.mjs'

const props = defineProps({ src: String })
const emit = defineEmits(['load', 'error'])
const useOriginal = ref(false)
const displaySrc = computed(() => useOriginal.value ? props.src : ossImageUrl(props.src))
watch(() => props.src, () => { useOriginal.value = false }, { flush: 'sync' })

function onError(event) {
  if (!useOriginal.value && displaySrc.value !== props.src) {
    useOriginal.value = true
    return
  }
  emit('error', event)
}
</script>

<template>
  <img :src="displaySrc" decoding="async" @load="emit('load', $event)" @error="onError" />
</template>
