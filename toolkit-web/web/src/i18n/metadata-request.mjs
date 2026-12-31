// Locale changes can race both initial loading and subsequent refreshes.
// A response may update display metadata only while its request and locale are current.
export function createLocaleRequestGuard(readLocale) {
  let sequence = 0
  let disposed = false
  return {
    begin() {
      const ticket = ++sequence
      const language = readLocale()
      return { isCurrent: () => !disposed && ticket === sequence && language === readLocale() }
    },
    dispose() { disposed = true; sequence++ },
  }
}
