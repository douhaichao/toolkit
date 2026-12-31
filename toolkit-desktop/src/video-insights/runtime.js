// App lifetime singleton: navigating away does not stop local work.
import { fetch } from "@tauri-apps/plugin-http";
import { invoke } from "@tauri-apps/api/core";
import { getSecret } from "../localKeys";
import { getFfmpegPath } from "../config";
import { createJobStore } from "./store.js";
import { createRunner } from "./runner.js";
import { createProvider } from "./provider.js";
import { validateReport, PROMPT_VERSION } from "./models.js";
import { depthPreset, frameBudget } from "./depth.js";
import { hydrateBundleFrames } from "./artifacts.js";
import { api } from "../api";
import { createInsightsApi } from "../videoInsightsApi.js";
export const localStore = createJobStore();
const provider = createProvider(fetch);
const artifactApi = createInsightsApi(api);
const listeners = new Set();
export const subscribeLocal = (fn) => {
  listeners.add(fn);
  return () => listeners.delete(fn);
};
function options({ apiKey, job, signal }, stage) {
  return {
    apiKey,
    signal,
    fileUrl: job.input.media_url,
    durationMs: job.input.duration_ms,
    maxTokens:
      stage === "analysis"
        ? job.config.analysisMaxTokens ?? 3500
        : stage === "visual"
          ? job.config.visualMaxTokens ?? 4500
          : 2000,
  };
}
async function frames(job, budget) {
  if (job.input.bundle_id && job.input.artifact_manifest) {
    const prepared = await hydrateBundleFrames({
      bundleId: job.input.bundle_id,
      manifest: job.input.artifact_manifest,
      invoke,
    });
    return prepared.slice(0, budget.maxFrames);
  }
  const localPath =
    job.input.local_path ||
    (await invoke("insight_cache_media", { url: job.input.media_url }));
  return (
    await invoke("insight_sample_frames", {
      localPath,
      maxFrames: budget.maxFrames,
      maxEdge: budget.maxEdge,
      ffmpegPath: getFfmpegPath() || null,
    })
  ).frames;
}
export const localRunner = createRunner({
  store: localStore,
  getKey: getSecret,
  validate: (payload, options) => payload.requested_outputs ? payload : validateReport(payload, options),
  onActiveChange: (count) =>
    invoke("insight_set_running", { running: count > 0 }).catch(() => {}),
  onChange: (job) => listeners.forEach((fn) => fn(job)),
  provider: {
    visual: async (ctx) =>
      provider.understandFrames({
        ...options(ctx, "visual"),
        model: ctx.job.config.visualModel,
        frames: await frames(ctx.job, frameBudget(ctx.job.config, "visual")),
      }),
    asr: async (ctx) => {
      let fileUrl = ctx.job.input.media_url;
      if (ctx.job.input.artifact_session_id) {
        const source = await artifactApi.artifactAsrSource(
          ctx.job.input.artifact_session_id,
        );
        fileUrl = source.media_url;
      }
      return provider.transcribeSegments({
        ...options(ctx, "asr"),
        fileUrl,
        providerTaskId: ctx.providerTaskId,
        onTask: ctx.onTask,
        model: "fun-asr",
      });
    },
    ocr: async (ctx) =>
      provider.recognizeFrames({
        ...options(ctx, "ocr"),
        model: ctx.job.config.visualModel,
        frames: await frames(ctx.job, frameBudget(ctx.job.config, "ocr")),
      }),
    analysis: (ctx) =>
      provider.fuseReport({
        ...options(ctx, "analysis"),
        model: ctx.job.config.analysisModel,
        visual: ctx.job.visual_evidence,
        transcript: ctx.job.transcript,
        ocr: ctx.job.ocr,
        language: ctx.job.input.prompt_language || "zh",
        goal: ctx.job.input.analysis_goal,
        requestedOutputs: ctx.job.input.requested_outputs,
      }),
  },
});
export const localConfig = {
  keyRef: "key_qwen",
  ...depthPreset(),
  promptVersion: PROMPT_VERSION,
};
