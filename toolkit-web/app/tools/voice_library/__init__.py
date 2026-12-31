"""音色库（web 端）：按 user_id 隔离的音色样本 + 复刻 voice_id 缓存。

样本存永不过期 OSS（configured storage 桶 xiats/voice/{user_id}/{id}.ext，绝不放 24h 临时区），
复刻走 /api/proxy/voice-enroll（CosyVoice 按次代理扣费），成功缓存 voice_id 供数字人合成复用。
"""
