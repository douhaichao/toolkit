(() => {
  const expected = __EXPECTED__;
  const title = document.querySelector('[data-xt-title]');
  const body = document.querySelector('[data-xt-body]');
  const text = e => String(e?.value ?? e?.innerText ?? e?.textContent ?? '').replace(/\r\n/g, '\n').trim();
  const inputs = [...document.querySelectorAll('input[type=file]')];
  const files = inputs.flatMap(e => [...(e.files || [])].map(f => ({ name: f.name, size: f.size })));
  if (text(title) !== expected.title.trim() || text(body) !== expected.body.trim()) return '页面文案与冻结意图不一致';
  if (files.length !== expected.files.length || files.some((f,i) => f.name !== expected.files[i].name || f.size !== expected.files[i].size)) return '无法核对页面素材顺序/数量，请勿提交';
  const visible = e => e.offsetParent !== null || e.getClientRects().length > 0;
  if ([...document.querySelectorAll('[role=progressbar], .upload-error, [aria-busy=true], [class*="captcha"]')].some(visible)) return '上传尚未完成或页面需要人工处理';
  return '';
})()
