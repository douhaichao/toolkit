from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Platform = Literal["toutiao", "xiaohongshu", "douyin", "kuaishou", "bilibili"]


class ExpansionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


class BindingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    platform: Platform
    binding_key: str = Field(pattern=r"^[0-9a-f]{64}$")


class BindingReconcileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bindings: list[BindingIn] = Field(max_length=500)
