(() => {
  // Read-only public structured metadata. No clicks, uploads, form mutations or network writes.
  const platform = __PLATFORM__;
  const rules = {
    douyin: {host:'www.douyin.com', content:/^\/video\/(\d+)\/?$/, author:/^\/user\/([\w-]+)\/?$/, authorHost:'www.douyin.com'},
    xiaohongshu: {host:'www.xiaohongshu.com', content:/^\/(?:explore|discovery\/item)\/([a-f\d]+)\/?$/, author:/^\/user\/profile\/([\w-]+)\/?$/, authorHost:'www.xiaohongshu.com'},
    bilibili: {host:'www.bilibili.com', content:/^\/video\/(BV[\w]+)\/?$/, author:/^\/(\d+)\/?$/, authorHost:'space.bilibili.com'},
    kuaishou: {host:'www.kuaishou.com', content:/^\/short-video\/([\w-]+)\/?$/, author:/^\/profile\/([\w-]+)\/?$/, authorHost:'www.kuaishou.com'},
  }[platform];
  if (!rules || location.protocol !== 'https:' || location.hostname !== rules.host) return '';
  const match = rules.content.exec(location.pathname); if (!match) return '';
  const candidates = [...document.querySelectorAll('script[type="application/ld+json"]')].flatMap(e => {
    try {const v=JSON.parse(e.textContent); return Array.isArray(v)?v:(v['@graph']||[v]);} catch{return [];}
  }).filter(v=>['VideoObject','Article','SocialMediaPosting','ImageObject'].includes(v['@type']));
  if (candidates.length !== 1) return '';
  const v = candidates[0]; let author; try {author = new URL(v.author?.url || v.author?.['@id']);} catch{return '';}
  const uid = rules.author.exec(author.pathname);
  if (author.protocol !== 'https:' || author.hostname !== rules.authorHost || !uid) return '';
  const publishedAt = Date.parse(v.datePublished || '');
  if (!Number.isFinite(publishedAt) || !String(v.name || v.headline || '').trim()) return '';
  return JSON.stringify({ platformContentId: match[1], canonicalUrl: location.origin+location.pathname.replace(/\/$/,''), ownerPlatformUid: uid[1], title:String(v.name||v.headline).trim(), publishedAt, visibility:'visible', evidence:'public-jsonld-author-content-date' });
})()
