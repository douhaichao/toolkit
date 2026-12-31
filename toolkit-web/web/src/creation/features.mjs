// Paused by default. Opt in explicitly when resuming development; saved records remain intact.
export function isCreationEnabled(value=import.meta.env?.VITE_CREATION_PROJECTS){return ['1','true'].includes(String(value??'').trim().toLowerCase())}
export const creationEnabled=isCreationEnabled()
