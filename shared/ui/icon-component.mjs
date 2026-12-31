import { iconAliases, iconData } from './icon-data.mjs'

const weights = new Set(['regular', 'fill', 'duotone'])

/** Resolve controlled, build-time SVG data; user input is never inserted into SVG. */
export function resolveIcon(name, weight = 'regular') {
  const candidate = Object.hasOwn(iconAliases, name) ? iconAliases[name] : name
  const resolvedName = Object.hasOwn(iconData, candidate) ? candidate : 'question'
  const resolvedWeight = weights.has(weight) ? weight : 'regular'
  return { name: resolvedName, weight: resolvedWeight, body: iconData[resolvedName][resolvedWeight] }
}

/** Inject Vue's h from each application, keeping shared code framework-location independent. */
export function createIconComponent(h, defaultName = 'help') {
  return {
    name: `ToolkitIcon${defaultName}`,
    inheritAttrs: false,
    props: {
      name: { type: String, default: defaultName },
      size: { type: [Number, String], default: 20 },
      weight: { type: String, default: 'regular' },
      color: { type: String, default: undefined },
      // Compatibility only: Phosphor uses filled geometry, never change its stroke.
      strokeWidth: { type: [Number, String], default: undefined },
      absoluteStrokeWidth: { type: Boolean, default: false },
    },
    setup(props, { attrs }) {
      return () => {
        const icon = resolveIcon(props.name, props.weight)
        const label = attrs['aria-label'] || attrs.title
        const meaningful = Boolean(label || attrs['aria-labelledby'])
        return h('svg', {
          ...attrs,
          xmlns: 'http://www.w3.org/2000/svg',
          width: props.size,
          height: props.size,
          viewBox: '0 0 256 256',
          fill: props.color || 'currentColor',
          // The compatibility class preserves existing alignment/loader animation rules.
          class: ['tk-icon', 'phosphor-icon', 'lucide', attrs.class],
          style: [{ flexShrink: 0, verticalAlign: 'middle' }, attrs.style],
          'aria-label': label,
          'aria-hidden': meaningful ? undefined : (attrs['aria-hidden'] ?? 'true'),
          role: meaningful ? 'img' : attrs.role,
          focusable: 'false',
          'data-icon': icon.name,
          'data-weight': icon.weight,
          innerHTML: icon.body,
        })
      }
    },
  }
}
