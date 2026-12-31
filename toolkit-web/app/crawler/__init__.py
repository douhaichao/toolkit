"""采集引擎（Playwright 浏览器抓取 + 网络捕获）。

设计参考《抖音/小红书采集工具设计方案》：不依赖第三方解析接口，
用真实浏览器注入已登录 cookie 打开页面，由页面自身完成签名请求，
捕获其 JSON 响应 / 页面初始状态，从中提取无水印直链。

对外仅暴露 collector.collect(platform, share_url) -> CollectResult。
"""
