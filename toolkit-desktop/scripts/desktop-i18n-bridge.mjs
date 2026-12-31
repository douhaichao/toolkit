import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const webI18n = fileURLToPath(new URL('../../toolkit-web/web/src/i18n/', import.meta.url)).replaceAll('\\', '/')
const desktopI18n = fileURLToPath(new URL('../src/i18n/', import.meta.url)).replaceAll('\\', '/')

// Shared Web views run inside Desktop with Desktop's reactive locale and storage key.
// This is a build-time redirect: the standalone Web app and its preference are untouched.
export function desktopI18nBridge() {
  return {
    name: 'desktop-shared-web-i18n',
    enforce: 'pre',
    resolveId(source, importer) {
      if (!importer) return null
      const plainSource = source.split('?')[0]
      const resolved = (plainSource.startsWith('.')
        ? resolve(dirname(importer.split('?')[0]), plainSource)
        : plainSource.replace(/^\/@fs\//, '')).replaceAll('\\', '/')
      for (const module of ['index', 'messages']) {
        if (resolved === `${webI18n}${module}` || resolved === `${webI18n}${module}.js`) {
          return `${desktopI18n}${module}.js`
        }
      }
      return null
    },
  }
}
