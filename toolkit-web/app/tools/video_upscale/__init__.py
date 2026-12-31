"""视频超清（video-upscale）：阿里云 SuperResolveVideo 2 倍超分 720P→1440P。

组成：
  - oss_sh.py   上海 OSS（configured storage）中转：源视频上传 + 成片转存（平台 AK/SK）
  - viapi.py    SuperResolveVideo 提交 + 轮询（BYOK：用「用户」AK/SK 签名，算力费走用户账户）
  - billing.py  计费：每人免费 N 次，超出按次从平台余额扣
  - api.py      /api/video-upscale/* 接口（上传→启动→轮询→下载）
"""
