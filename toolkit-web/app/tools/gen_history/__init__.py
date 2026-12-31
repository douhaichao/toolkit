"""账号级 AI 生成历史（web 端）：取代桌面端 localStorage genHistory。

对外暴露两个 helper 供各功能页/代理端点在提交与结算时留痕：
    record(...) -> int    新建一条历史，返回 id
    update(hid, ...)      回填状态/产物/扣费/task_ref

历史仅作「产物与展示」，权威账单在 WalletTransaction。web 端固定代理模式（mode=official）。
"""
from app.tools.gen_history.store import record, update

__all__ = ["record", "update"]
