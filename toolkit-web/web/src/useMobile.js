import { ref, onMounted, onUnmounted } from 'vue'

// 移动端断点判断（<=768px，对齐 Fika 规范 4.4 与 theme.css 全局媒体查询）
export function useIsMobile(breakpoint = 768) {
  const isMobile = ref(window.innerWidth <= breakpoint)
  const onResize = () => { isMobile.value = window.innerWidth <= breakpoint }
  onMounted(() => window.addEventListener('resize', onResize))
  onUnmounted(() => window.removeEventListener('resize', onResize))
  return isMobile
}
