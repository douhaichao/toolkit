import { normalizeOutputs } from './outputs.js';
export async function uploadArtifactBundle({
  invoke,
  client,
  localPath,
  analysisDepth,
  ffmpegPath = null,
  requestId,
  purpose = "official_full",
  requestedOutputs,
  onPrepared = async () => {},
}) {
  const prepared = await invoke("insight_prepare_artifacts", {
    localPath,
    analysisDepth,
    ffmpegPath,
    ...(requestedOutputs != null ? {requestedOutputs: normalizeOutputs(requestedOutputs)} : {}),
  });
  const artifacts = prepared.manifest?.artifacts || [];
  const selected = purpose === "cyok_asr"
    ? artifacts.filter((item) => item.role === "asr_media")
    : artifacts;
  let session;
  try {
    await onPrepared(prepared);
    if (!selected.length && purpose === "cyok_asr") {
      return {
        artifactSessionId: "",
        bundleId: prepared.bundle_id,
        manifest: prepared.manifest,
        asrUrl: "",
      };
    }
    const emptyTranscript = prepared.manifest?.schema_version === 2 && prepared.manifest.audio_state === 'no_audio'
      && prepared.manifest.requested_outputs?.length === 1 && prepared.manifest.requested_outputs[0] === 'transcript';
    if (!selected.length && !emptyTranscript) throw Error("本地预处理未产生素材");
    session = await client.createArtifactSession({
      request_id: requestId,
      purpose,
      manifest: prepared.manifest,
      upload_client_ids: selected.map((item) => item.client_id),
    });
    const uploads = session.uploads || [];
    for (let index = 0; index < uploads.length; index += 3) {
      await Promise.all(uploads.slice(index, index + 3).map((upload) =>
        invoke("insight_upload_artifact", {
          bundleId: prepared.bundle_id,
          clientId: upload.client_id,
          putUrl: upload.put_url,
          headers: upload.headers || {},
        }),
      ));
    }
    const completed = await client.completeArtifactSession(session.id);
    if (completed.status !== "completed") throw Error("素材校验未完成");
    const result = {
      artifactSessionId: session.id,
      bundleId: prepared.bundle_id,
      manifest: prepared.manifest,
    };
    return result;
  } catch (error) {
    if (session?.id && client.cancelArtifactSession)
      await client.cancelArtifactSession(session.id).catch(() => {});
    await invoke("insight_cleanup_artifacts", { bundleId: prepared.bundle_id }).catch(() => {});
    throw error;
  }
}

export async function hydrateBundleFrames({ bundleId, manifest, invoke }) {
  const frames = (manifest?.artifacts || [])
    .filter((item) => item.role === "visual_frame")
    .sort((left, right) => left.timestamp_ms - right.timestamp_ms);
  return Promise.all(
    frames.map(async (frame) => ({
      timestamp_ms: frame.timestamp_ms,
      data_url: await invoke("insight_read_frame_data_url", {
        bundleId,
        clientId: frame.client_id,
      }),
    })),
  );
}
