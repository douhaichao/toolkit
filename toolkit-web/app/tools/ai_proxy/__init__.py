"""AI 代理模式（官方 Key 代理调用 + 实时扣费）。

用户在桌面端选「官方Key（代理模式）」后，AI 生成类调用不再本机直连阿里云，
而是走本模块的 /api/proxy/*：服务端用平台 DashScope Key 签名转发（Key 绝不下发），
按 pricing 的价目表实时从用户余额预扣，任务成功结算、失败原路退（core/wallet.py）。
"""
