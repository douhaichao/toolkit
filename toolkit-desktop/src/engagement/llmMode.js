const storageKey = accountId => accountId ? `engagement.deepseek.mode.${accountId}` : ''

export function getCommentLlmMode(accountId) {
  try { return localStorage.getItem(storageKey(accountId)) === 'cyok' ? 'cyok' : 'platform' }
  catch (_) { return 'platform' }
}

export function setCommentLlmMode(mode, accountId) {
  if (mode !== 'platform' && mode !== 'cyok') throw new Error('不支持的评论模型模式')
  if (!accountId) throw new Error('请先登录后再选择评论模型模式')
  localStorage.setItem(storageKey(accountId), mode)
}
