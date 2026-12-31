// A valid session and a complete profile are separate states. Never key local
// reports by username or token when a backend omits the stable account ID.
export async function ensureInsightAccount(user) {
  const token = user.token;
  if (!token) throw Error('请先登录');
  if (user.me?.id == null) await user.loadMe();
  if (user.token !== token) throw Error('账号已切换，请重新操作');
  if (user.me?.id == null)
    throw Error('服务端未返回账号 ID，请更新并重启后端后重试，无需反复登录');
  return user.me.id;
}
