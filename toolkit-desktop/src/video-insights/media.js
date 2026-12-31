export function assertMedia(media, now = Date.now()) {
  if (!media.file_id || !media.media_url || !media.expires_at)
    throw Error("服务端未返回完整临时媒体引用，请更新服务端后重新上传");
  if (!(Date.parse(media.expires_at) > now))
    throw Error("临时媒体已过期，请重新准备并确认附件费用");
  if (
    !Number.isFinite(media.duration_ms) ||
    media.duration_ms <= 0 ||
    media.duration_ms > 300000
  )
    throw Error("视频时长无效或超过 300 秒");
  return media;
}
export async function prepareInsightMedia(
  input,
  api,
  { mediaQuoteId, requestId, signal, onProgress = () => {} },
) {
  if (!mediaQuoteId) throw Error("请先确认附件报价");
  const task = await api.prepare({
    ...input,
    media_quote_id: mediaQuoteId,
    request_id: requestId,
  });
  for (let n = 0; n < 300; n++) {
    if (signal?.aborted) throw Error("已停止等待媒体准备，可稍后继续查询");
    const state = await api.prepared(task.id);
    onProgress(state);
    if (state.status === "success") return assertMedia(state);
    if (state.status === "failed")
      throw Error(state.error || "媒体准备失败，未调用模型");
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
  throw Error("媒体准备仍在后台执行；稍后使用相同请求重试查询");
}
