from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .share_links import normalize_share_link
from .selection import selected_outputs


class SourceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_kind: Literal["transcript", "full_prompt", "full_prompt_legacy", "cloud_insight"] = (
        "full_prompt_legacy"
    )
    source_kind: Literal["upload", "link", "artifact"] | None = None
    file_id: str = Field(default="", max_length=64)
    url: str = Field(default="", max_length=8192)
    platform: str = Field(default="", max_length=40)
    artifact_session_id: str = Field(default="", max_length=64)
    with_ocr: bool = True
    analysis_depth: Literal["quick", "standard", "deep"] = "standard"
    analysis_goal: Literal["content_strategy", "product_conversion", "storytelling"] = (
        "content_strategy"
    )
    prompt_language: Literal["zh", "en"] = "zh"
    origin_client: Literal["web", "desktop", "mobile"] = "web"
    execution_mode: Literal["official"] = "official"
    requested_outputs: list[Literal["transcript", "prompt", "storyboard", "ocr", "creative_plan"]] | None = Field(default=None, min_length=1, max_length=10)

    @model_validator(mode="after")
    def one_source(self):
        if self.task_kind == "cloud_insight":
            if {"analysis_depth", "analysis_goal", "with_ocr", "artifact_session_id"} & self.model_fields_set:
                raise ValueError("轻量视频分析不接受 Desktop 分析参数")
            self.requested_outputs = selected_outputs(self.model_dump())
        elif self.requested_outputs is not None:
            if self.task_kind != "full_prompt":
                raise ValueError("旧版任务不接受功能选择，请使用新版视频理解")
            self.requested_outputs = selected_outputs(self.model_dump())
            self.with_ocr = "ocr" in self.requested_outputs
        if self.task_kind == "full_prompt":
            if self.source_kind not in (None, "artifact") or self.file_id or self.url or self.platform:
                raise ValueError("完整提示词任务只接受 Desktop 派生素材会话")
            self.source_kind = "artifact"
            if len(self.artifact_session_id) < 32:
                raise ValueError("完整提示词任务需要有效的本地预处理会话")
            return self
        if self.task_kind == "transcript":
            transcript_only_fields = {
                "with_ocr",
                "analysis_depth",
                "analysis_goal",
                "prompt_language",
                "artifact_session_id",
            }
            if transcript_only_fields & self.model_fields_set:
                raise ValueError("对白提取任务不接受画面分析或提示词参数")
        if self.source_kind is None:
            raise ValueError("请选择视频来源")
        if self.source_kind == "artifact":
            raise ValueError("此任务需要视频文件或平台链接")
        if self.source_kind == "upload" and (
            not self.file_id or self.url or self.platform
        ):
            raise ValueError("上传仅接受本人 file_id")
        if self.source_kind == "link" and (
            not self.url or self.file_id
        ):
            raise ValueError("链接需要 platform/url")
        if self.source_kind == "link":
            self.url, self.platform = normalize_share_link(self.url)
        return self


class CreateIn(SourceIn):
    quote_id: str = Field(min_length=1, max_length=64)
    request_id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")


class PrepareIn(SourceIn):
    media_quote_id: str = Field(min_length=1, max_length=64)
    request_id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")


def source_payload(body):
    payload = body.model_dump(
        exclude={"request_id", "quote_id", "media_quote_id"}
    )
    if body.task_kind in ("transcript", "cloud_insight"):
        for key in (
            "with_ocr",
            "analysis_depth",
            "analysis_goal",
            "artifact_session_id",
        ):
            payload.pop(key, None)
        if body.task_kind == "transcript" or not {"prompt", "storyboard"} & set(body.requested_outputs or []):
            payload.pop("prompt_language", None)
    elif not body.artifact_session_id:
        payload.pop("artifact_session_id", None)
    if body.requested_outputs is None:
        payload.pop("requested_outputs", None)
    return payload
