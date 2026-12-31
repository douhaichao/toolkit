import { normalizeOutputs, outputStages, outputStatuses, requiresCyokKey } from './outputs.js';
export function recoverJob(saved) {
  const job = structuredClone(saved);
  for (const [name, stage] of Object.entries(job.stages || {})) {
    if (stage.status === "running" && !(name === "asr" && stage.providerTaskId))
      Object.assign(stage, {
        status: "failed",
        error_code: "interrupted",
        error: "上次调用结果未知；明确重试可能再次产生供应商费用",
      });
  }
  if (job.status !== "success") job.status = "failed";
  return job;
}
export function createRunner({
  store,
  getKey,
  provider,
  validate = () => {},
  onChange = () => {},
  onActiveChange = () => {},
}) {
  const active = new Map();
  const paused = new Set();
  const keyOf = (ns, id) => `${ns}:${id}`;
  async function save(ns, job) {
    if (job.requested_outputs) job.output_statuses = outputStatuses(job.requested_outputs, job.stages, job.status);
    job.updated_at = new Date().toISOString();
    if (job.attempts?.length)
      job.attempts[job.attempts.length - 1].stages = structuredClone(
        job.stages,
      );
    for (const name of ["visual", "asr", "ocr", "analysis"])
      job[`${name}_status`] = job.stages[name]?.status || "pending";
    try {
      await store.saveJob(ns, job);
    } catch (error) {
      error.storageFailure = true;
      throw error;
    }
    if (!paused.has(ns)) onChange(structuredClone(job));
  }
  async function execute(
    ns,
    job,
    { retry = false, confirmKeyChange = false } = {},
  ) {
    const key = keyOf(ns, job.id);
    if (active.has(key)) return active.get(key).promise;
    const abort = new AbortController();
    const entry = { abort, promise: null };
    active.set(key, entry);
    onActiveChange(active.size);
    entry.promise = (async () => {
      let apiKey;
      try {
        await save(ns, job); // Durable checkpoint MUST precede key acquisition and any paid call.
        if (requiresCyokKey(job.input)) {
          apiKey = await getKey(job.config.keyRef);
          if (!apiKey) throw Error("百炼 Key 不可用，请在模型设置中填写后继续");
          const fingerprint = Array.from(
            new Uint8Array(
              await crypto.subtle.digest(
                "SHA-256",
                new TextEncoder().encode(apiKey),
              ),
            ),
          )
            .map((n) => n.toString(16).padStart(2, "0"))
            .join("");
          if (
            job.keyFingerprint &&
            job.keyFingerprint !== fingerprint &&
            !confirmKeyChange
          )
            throw Error(
              "百炼 Key 已变化，费用账户可能不同；请确认当前 Key 后继续",
            );
          job.keyFingerprint = fingerprint;
        }
        for (const name of ["visual", "asr", "ocr", "analysis"]) {
          if (abort.signal.aborted || paused.has(ns))
            throw Error("账号已切换，本机任务已暂停");
          const prior = job.stages[name];
          if (prior?.status === "success" || prior?.status === "skipped")
            continue;
          if (prior?.error_code === "interrupted" && !retry)
            throw Error(prior.error);
          if (!outputStages(job.input.requested_outputs, job.input.with_ocr).includes(name)) {
            job.stages[name] = { status: "skipped" };
            await save(ns, job);
            continue;
          }
          if (
            name === "asr" &&
            job.input.artifact_manifest?.audio_state === "no_audio"
          ) {
            job.stages[name] = { status: job.requested_outputs ? "success" : "skipped" };
            job.transcript = { full_text: '', segments: [], audio_cues: [], duration_seconds: (job.input.duration_ms || 0) / 1000, no_speech: true };
            await save(ns, job);
            continue;
          }
          if (name === "analysis" && job.stages.visual?.status !== "success") {
            if (!job.requested_outputs) throw Error("视觉阶段失败，无法融合报告");
            job.stages[name] = {status:'failed', error_code:'dependency_failed',error:'画面理解失败，无法生成此输出'};
            await save(ns, job);
            continue;
          }
          job.status = name === "analysis" ? "analyzing" : "understanding";
          job.stages[name] = { ...prior, status: "running" };
          await save(ns, job);
          try {
            const result = await provider[name]({
              apiKey,
              job,
              signal: abort.signal,
              providerTaskId: prior?.providerTaskId,
              onTask: async (id) => {
                job.stages[name].providerTaskId = id;
                await save(ns, job);
              },
            });
            if (name === "analysis")
              validate(result.payload, {
                durationMs: job.input.duration_ms,
                visual: job.visual_evidence,
                transcript: job.transcript,
              });
            job.stages[name] = {
              status: "success",
              result,
              providerTaskId: result.providerTaskId || null,
            };
            job[
              {
                visual: "visual_evidence",
                asr: "transcript",
                ocr: "ocr",
                analysis: "analysis",
              }[name]
            ] = result.payload;
            await save(ns, job);
          } catch (error) {
            if (error.storageFailure) throw error;
            // Provider errors are controlled messages; never persist raw HTTP payloads/credentials.
            job.stages[name] = {
              ...job.stages[name],
              status: "failed",
              error_code: name === "asr" ? "provider_error" : "interrupted",
              error: String(error.message || "阶段失败").replaceAll(
                apiKey,
                "[redacted]",
              ),
            };
            await save(ns, job);
            if (
              (!job.requested_outputs && (name === "visual" || name === "analysis")) ||
              abort.signal.aborted
            )
              throw error;
          }
        }
        job.status = "success";
        if (job.requested_outputs) {
          const statuses = outputStatuses(job.requested_outputs, job.stages);
          const states = job.requested_outputs.map(output => statuses[output]);
          if (states.some(status => status !== 'success')) job.status = states.includes('success') ? 'partial_success' : 'failed';
        }
        job.error = "";
        await save(ns, job);
        return job;
      } catch (error) {
        job.status = "failed";
        job.error = String(error.message || "本机执行失败").replaceAll(
          apiKey || "\u0000",
          "[redacted]",
        );
        await save(ns, job);
        throw Error(job.error);
      } finally {
        apiKey = null;
        active.delete(key);
        onActiveChange(active.size);
      }
    })();
    return entry.promise;
  }
  return {
    async start(namespace, input, config) {
      paused.delete(namespace);
      const job = {
        id: crypto.randomUUID(),
        namespace,
        execution_mode: "cyok",
        report_scope: "local",
        schema_version: 2,
        status: "pending",
        input: {...structuredClone(input), ...(input.requested_outputs != null ? {requested_outputs:normalizeOutputs(input.requested_outputs)} : {})},
        ...(input.requested_outputs != null ? {requested_outputs: normalizeOutputs(input.requested_outputs)} : {}),
        config: {
          keyRef: "key_qwen",
          visualModel: "qwen-vl-max",
          analysisModel: "qwen-plus",
          ...config,
        },
        stages: {},
        attempts: [{ number: 1, created_at: new Date().toISOString() }],
        created_at: new Date().toISOString(),
      };
      await execute(namespace, job);
      return job;
    },
    async resume(
      namespace,
      id,
      { retry = false, confirmKeyChange = false } = {},
    ) {
      paused.delete(namespace);
      const saved = await store.loadJob(namespace, id);
      if (!saved || saved.namespace !== namespace)
        throw Error("Account scope mismatch");
      if (saved.status === "success") return saved;
      const job = recoverJob(saved);
      if (retry)
        job.attempts.push({
          number: job.attempts.length + 1,
          created_at: new Date().toISOString(),
        });
      return execute(namespace, job, { retry, confirmKeyChange });
    },
    pauseAccount(namespace) {
      paused.add(namespace);
      for (const [key, entry] of active)
        if (key.startsWith(`${namespace}:`)) entry.abort.abort();
    },
    isActive: (namespace, id) => active.has(keyOf(namespace, id)),
    hasActive: () => active.size > 0,
  };
}
