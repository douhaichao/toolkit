"""Public manifest contract shared by Desktop and the service."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


DEPTH_LIMITS = {
    "quick": {"frames": 4, "max_edge": 768},
    "standard": {"frames": 8, "max_edge": 768},
    "deep": {"frames": 14, "max_edge": 960},
}


class ArtifactDescriptorIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_id: str = Field(pattern=r"^(frame|audio)-[0-9]{3}$")
    role: Literal["visual_frame", "asr_media"]
    content_type: Literal["image/jpeg", "audio/mp4", "audio/mpeg"]
    size_bytes: int = Field(gt=0, le=50 * 1024 * 1024)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    timestamp_ms: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def role_matches_content(self):
        if self.role == "visual_frame":
            if self.content_type != "image/jpeg" or self.timestamp_ms is None:
                raise ValueError("画面素材必须是带时间戳的 JPEG")
        elif self.content_type not in ("audio/mp4", "audio/mpeg"):
            raise ValueError("ASR 素材格式无效")
        elif self.timestamp_ms is not None:
            raise ValueError("ASR 素材不接受画面时间戳")
        return self


class ArtifactManifestV1(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    pipeline_version: Literal["controlled-keyframes-v1"]
    source_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    duration_ms: int = Field(gt=0, le=3_600_000)
    analysis_depth: Literal["quick", "standard", "deep"]
    audio_state: Literal["available", "no_audio"]
    artifacts: list[ArtifactDescriptorIn] = Field(min_length=1, max_length=15)

    @model_validator(mode="after")
    def validate_bundle(self):
        client_ids = [item.client_id for item in self.artifacts]
        if len(set(client_ids)) != len(client_ids):
            raise ValueError("素材 client_id 重复")
        frames = [item for item in self.artifacts if item.role == "visual_frame"]
        audio = [item for item in self.artifacts if item.role == "asr_media"]
        if not 1 <= len(frames) <= DEPTH_LIMITS[self.analysis_depth]["frames"]:
            raise ValueError("画面素材数量超过分析力度限制")
        timestamps = [item.timestamp_ms for item in frames]
        if (
            len(set(timestamps)) != len(timestamps)
            or any(value is None or value > self.duration_ms for value in timestamps)
        ):
            raise ValueError("画面素材时间戳无效")
        if len(audio) > 1 or (self.audio_state == "available") != (len(audio) == 1):
            raise ValueError("音频状态与 ASR 素材不一致")
        return self


class ArtifactManifestV2(BaseModel):
    """Selectable Desktop artifacts; V1 intentionally retains its original rules."""

    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[2]
    pipeline_version: Literal["selectable-keyframes-v2"]
    source_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    duration_ms: int = Field(gt=0, le=300_000)
    analysis_depth: Literal["quick", "standard", "deep"]
    requested_outputs: list[
        Literal["transcript", "prompt", "storyboard", "ocr", "creative_plan"]
    ] = Field(min_length=1, max_length=32)
    audio_state: Literal["available", "no_audio", "not_requested"]
    artifacts: list[ArtifactDescriptorIn] = Field(max_length=15)

    @field_validator("requested_outputs")
    @classmethod
    def normalize_outputs(cls, values):
        return sorted(set(values))

    @model_validator(mode="after")
    def validate_bundle(self):
        selected = set(self.requested_outputs)
        client_ids = [item.client_id for item in self.artifacts]
        if len(set(client_ids)) != len(client_ids):
            raise ValueError("素材 client_id 重复")
        frames = [item for item in self.artifacts if item.role == "visual_frame"]
        audio = [item for item in self.artifacts if item.role == "asr_media"]
        has_visual = bool(selected & {"prompt", "storyboard", "creative_plan"})
        needs_frames = has_visual or "ocr" in selected
        frame_limit = (
            DEPTH_LIMITS[self.analysis_depth]["frames"]
            if has_visual
            else {"quick": 2, "standard": 4, "deep": 6}[self.analysis_depth]
        )
        if (needs_frames and not 1 <= len(frames) <= frame_limit) or (
            not needs_frames and frames
        ):
            raise ValueError("画面素材数量与所选结果或分析力度不一致")
        timestamps = [item.timestamp_ms for item in frames]
        if len(set(timestamps)) != len(timestamps) or any(
            value is None or value > self.duration_ms for value in timestamps
        ):
            raise ValueError("画面素材时间戳无效")
        if "transcript" not in selected:
            if self.audio_state != "not_requested" or audio:
                raise ValueError("未选择对白时不接受音频素材")
        elif self.audio_state == "not_requested" or len(audio) > 1 or (
            (self.audio_state == "available") != (len(audio) == 1)
        ):
            raise ValueError("音频状态与 ASR 素材不一致")
        return self


class ArtifactSessionCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(
        min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$"
    )
    purpose: Literal["official_full", "cyok_asr"] = "official_full"
    manifest: Annotated[
        ArtifactManifestV1 | ArtifactManifestV2, Field(discriminator="schema_version")
    ]
    upload_client_ids: list[str] = Field(max_length=15)

    @model_validator(mode="after")
    def validate_selection(self):
        selected = self.upload_client_ids
        if self.manifest.schema_version == 1 and not selected:
            raise ValueError("V1 会话必须选择上传素材")
        if len(set(selected)) != len(selected):
            raise ValueError("上传素材编号重复")
        all_ids = [item.client_id for item in self.manifest.artifacts]
        if self.purpose == "official_full" and set(selected) != set(all_ids):
            raise ValueError("官方完整任务必须上传全部派生素材")
        if self.purpose == "cyok_asr":
            audio_ids = [
                item.client_id
                for item in self.manifest.artifacts
                if item.role == "asr_media"
            ]
            if len(audio_ids) != 1 or selected != audio_ids:
                raise ValueError("CYOK ASR 会话只能上传唯一音频素材")
        return self


class ArtifactSessionCompleteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
