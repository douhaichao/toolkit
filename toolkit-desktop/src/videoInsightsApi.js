import { normalizeOutputs } from './video-insights/outputs.js';
const BASE = "/api/video-insights";
// Explicit wire allowlist: credentials and local paths never enter platform requests.
export function wireInput(input = {}) {
  const keys = [
    "task_kind",
    "requested_outputs",
    "artifact_session_id",
    "source_kind",
    "file_id",
    "platform",
    "url",
    "with_ocr",
    "analysis_goal",
    "analysis_depth",
    "prompt_language",
    "quote_id",
    "request_id",
    "media_quote_id",
  ];
  return Object.fromEntries(
    keys.filter((k) => input[k] !== undefined).map((k) => [k, k === 'requested_outputs' ? normalizeOutputs(input[k]) : input[k]]),
  );
}

// Media preparation resolves a source before Desktop chooses/uploads artifacts.
// Its existing contract has no analysis outputs or model settings.
export function wireMediaInput(input = {}) {
  const keys = ['source_kind','file_id','platform','url','media_quote_id','request_id'];
  return {
    ...Object.fromEntries(keys.filter(key => input[key] !== undefined).map(key => [key,input[key]])),
    task_kind: 'full_prompt_legacy',
    execution_mode: 'official',
    origin_client: 'desktop',
  };
}
export function createInsightsApi(api) {
  const body = (input) => ({
    ...wireInput(input),
    execution_mode: "official",
    origin_client: "desktop",
  });
  return {
    capabilities: () => api.get(`${BASE}/capabilities`),
    quote: (input) => api.post(`${BASE}/quotes`, body(input)),
    start: (input) => api.post(`${BASE}/jobs`, body(input)),
    get: (id) => api.get(`${BASE}/jobs/${encodeURIComponent(id)}`),
    list: () => api.get(`${BASE}/jobs?limit=30`),
    retry: (id, input) =>
      api.post(`${BASE}/jobs/${encodeURIComponent(id)}/retry`, body(input)),
    mediaQuote: (input) => api.post(`${BASE}/media-quotes`, wireMediaInput(input)),
    prepare: (input) =>
      api.post(`${BASE}/media-preparations`, wireMediaInput(input)),
    prepared: (id) =>
      api.get(`${BASE}/media-preparations/${encodeURIComponent(id)}`),
    createArtifactSession: (input) =>
      api.post(`${BASE}/artifact-sessions`, input),
    completeArtifactSession: (id) =>
      api.post(`${BASE}/artifact-sessions/${encodeURIComponent(id)}/complete`, {}),
    artifactAsrSource: (id) =>
      api.post(`${BASE}/artifact-sessions/${encodeURIComponent(id)}/asr-source`, {}),
    cancelArtifactSession: (id) =>
      api.post(`${BASE}/artifact-sessions/${encodeURIComponent(id)}/cancel`, {}),
  };
}
