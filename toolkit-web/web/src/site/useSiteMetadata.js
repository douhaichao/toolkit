import { watchEffect } from 'vue'
import { useRoute } from 'vue-router'
import { locale, t } from '../i18n/index.js'
import { applySiteMetadata, getSiteMetadata } from './seo.mjs'

// The public route owns its metadata while mounted; changing language updates it immediately.
export function useSiteMetadata() {
  const route = useRoute()
  watchEffect(() => {
    if (typeof document === 'undefined') return
    // Catalog translation reads the reactive locale; route URLs determine canonical language.
    void locale.value
    applySiteMetadata(document, getSiteMetadata(route.path, t))
  })
}
