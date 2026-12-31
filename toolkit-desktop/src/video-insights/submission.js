// A link preparation owns its media; a previously selected file is unrelated.
export function localInsightInput(source, media, selectedPath) {
  const input = { ...source, ...media };
  if (source.source_kind === 'upload' && selectedPath) {
    input.local_path = selectedPath;
  } else {
    delete input.local_path;
  }
  return input;
}

export function quoteMaximum(quote, local) {
  return (local ? quote.attachment_max ?? quote.attachment_max_total : quote.max_total)
    ?? '以服务端报价为准';
}
