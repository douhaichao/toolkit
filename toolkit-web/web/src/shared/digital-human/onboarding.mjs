export const DIGITAL_HUMAN_TOUR_VERSION = 1

export const digitalHumanTourKey = owner =>
  owner ? `tk_dh_tour_v${DIGITAL_HUMAN_TOUR_VERSION}_${encodeURIComponent(owner)}` : ''

export function shouldStartDigitalHumanTour(storage, owner) {
  const key = digitalHumanTourKey(owner)
  return !!key && storage.getItem(key) !== 'done'
}

export function completeDigitalHumanTour(storage, owner) {
  const key = digitalHumanTourKey(owner)
  if (key) storage.setItem(key, 'done')
}

export function resetDigitalHumanTour(storage, owner) {
  const key = digitalHumanTourKey(owner)
  if (key) storage.removeItem(key)
}
