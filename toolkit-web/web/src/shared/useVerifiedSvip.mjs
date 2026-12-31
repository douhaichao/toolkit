import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'

// Badges/cached membership are not authority: require /me's session-bound proof.
// Execution and download endpoints independently recheck live rights.
export function useVerifiedSvip(store, {
  token = () => localStorage.getItem('tk'), origin = () => location.origin,
} = {}) {
  const failed = ref(false)
  let disposed = false, timer
  const allowed = computed(() => {
    const proof = store.meSession
    return !failed.value && !!token() && store.me?.user_level === 'svip'
      && proof?.token === token() && proof?.apiOrigin === origin()
      && proof?.userId === store.me?.id
  })
  async function refresh() {
    try { await store.loadMe(); if (!disposed) failed.value = false }
    catch { if (!disposed) failed.value = true }
    return !disposed && allowed.value
  }
  function reset() { failed.value = true; refresh() }
  // Stores version concurrent /me calls; accept the newer verified response.
  watch(() => store.meSession, proof => { if (proof) failed.value = false })
  onMounted(() => {
    refresh(); timer = setInterval(refresh, 30000)
    window.addEventListener('focus', refresh)
    window.addEventListener('tk-api-origin-changed', reset)
    window.addEventListener('storage', reset)
  })
  onBeforeUnmount(() => {
    disposed = true; clearInterval(timer)
    window.removeEventListener('focus', refresh)
    window.removeEventListener('tk-api-origin-changed', reset)
    window.removeEventListener('storage', reset)
  })
  return { allowed, refresh }
}
