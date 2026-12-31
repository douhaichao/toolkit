(() => {
  const platform = __PLATFORM__;
  const cfg = {
    douyin: { hosts: ['creator.douyin.com', 'www.douyin.com'], own: 'header [data-e2e="user-avatar"] a[href*="/user/"], [data-e2e="user-avatar"] a[href*="/user/"]', path: /^\/user\/(?!self$)([\w-]+)\/?$/, host: 'www.douyin.com' },
    xiaohongshu: { hosts: ['creator.xiaohongshu.com', 'www.xiaohongshu.com'], own: '.side-bar a[href*="/user/profile/"], header a[href*="/user/profile/"]', path: /^\/user\/profile\/([\w-]+)\/?$/, host: 'www.xiaohongshu.com' },
    bilibili: { hosts: ['member.bilibili.com', 'www.bilibili.com'], own: '.header-avatar-wrap[href*="space.bilibili.com"], .header-avatar-wrap a[href*="space.bilibili.com"]', path: /^\/(\d+)\/?$/, host: 'space.bilibili.com' },
    kuaishou: { hosts: ['cp.kuaishou.com'], own: 'header .user-info a[href*="/profile/"], .header-user a[href*="/profile/"]', path: /^\/profile\/([\w-]+)\/?$/, host: 'www.kuaishou.com' },
  }[platform];
  if (!cfg || location.protocol !== 'https:' || !cfg.hosts.includes(location.hostname)) return '';
  const visible = e => e && (e.offsetParent !== null || e.getClientRects().length > 0);
  if ([...document.querySelectorAll('[class*="captcha"], .login-modal, .web-login-container')].some(visible)) return '';
  const uids = [...document.querySelectorAll(cfg.own)].filter(visible).flatMap(e => {
    if (platform === 'xiaohongshu' && e.closest('.side-bar') && e.textContent.trim() !== '我') return [];
    let u; try { u = new URL(e.href, location.href); } catch { return []; }
    if (platform === 'douyin' && u.pathname === '/user/self' && location.pathname === '/user/self' && document.querySelector('[data-e2e="user-detail"] [data-e2e="user-info"]')) {
      const canonical = document.querySelector('link[rel="canonical"]');
      if (canonical) u = new URL(canonical.href);
    }
    const match = cfg.path.exec(u.pathname);
    return u.protocol === 'https:' && u.hostname === cfg.host && match ? [match[1]] : [];
  });
  return new Set(uids).size === 1 ? uids[0] : '';
})()
