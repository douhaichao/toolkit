"""Versioned contracts shared with Desktop and mobile. No persistence side effects."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    StringConstraints,
    model_validator,
)

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
]
NullableText = Annotated[str, StringConstraints(max_length=4000)] | None
OptionalText = Text | None
Id = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]


class InsightValidationError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass
class ProviderResult:
    payload: dict
    usage: dict
    model: str
    provider_task_id: str | None = None


@dataclass
class TimedFrame:
    timestamp_ms: int
    jpeg: bytes


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TranscriptSegment(Contract):
    start_ms: int = Field(ge=0, strict=True)
    end_ms: int = Field(gt=0, strict=True)
    text: Text

    @model_validator(mode="after")
    def ordered_interval(self):
        if self.end_ms <= self.start_ms:
            raise ValueError("对白时间段无效")
        return self


class TranscriptResult(Contract):
    schema_version: Literal[1] = 1
    full_text: str = Field(default="", max_length=100000)
    segments: list[TranscriptSegment] = Field(default_factory=list, max_length=5000)
    language: str = Field(default="", max_length=24)
    outcome: Literal["success", "no_speech"]


def normalize_transcript_result(payload: dict) -> dict:
    rows = payload.get("segments") if isinstance(payload, dict) else None
    segments = [
        {
            "start_ms": row.get("start_ms"),
            "end_ms": row.get("end_ms"),
            "text": row.get("text"),
        }
        for row in (rows or [])
        if isinstance(row, dict) and str(row.get("text") or "").strip()
    ]
    full_text = str(
        payload.get("full_text") or payload.get("text") or "\n".join(
            str(row["text"]) for row in segments
        )
    ).strip()
    no_speech = bool(payload.get("no_speech")) or not full_text
    return TranscriptResult.model_validate(
        {
            "full_text": full_text,
            "segments": [] if no_speech else segments,
            "language": str(payload.get("language") or ""),
            "outcome": "no_speech" if no_speech else "success",
        }
    ).model_dump()


class Interval(Contract):
    start_ms: int = Field(ge=0, strict=True)
    end_ms: int = Field(gt=0, strict=True)


class Evidence(Interval):
    evidence_id: Id
    source: Literal["visual", "asr", "ocr", "audio"]
    text: Text
    precision: Literal["exact", "approximate"]


class Observation(Interval):
    observation: Text
    evidence_ids: list[Id] = Field(min_length=1, max_length=100)
    certainty: Literal["observed", "uncertain"]
    interpretation: NullableText = None
    sequence: list[Text] = Field(default_factory=list, max_length=30)


class Character(Contract):
    character_id: Id
    appearance: Text


class Subject(Contract):
    character_id: Id
    expressions: list[Observation] = Field(default_factory=list, max_length=100)
    actions: list[Observation] = Field(default_factory=list, max_length=100)
    interactions: list[Observation] = Field(default_factory=list, max_length=100)


class Camera(Contract):
    framing: NullableText = None
    angle: NullableText = None
    movement: NullableText = None


class Shot(Interval):
    shot_id: Id
    boundary_precision: Literal["exact", "approximate"]
    scene: Text
    subjects: list[Subject] = Field(max_length=30)
    camera: Camera
    lighting: NullableText = None
    evidence_ids: list[Id] = Field(min_length=1, max_length=100)
    limitations: list[Text] = Field(max_length=30)


class Coverage(Contract):
    mode: Literal["direct_video", "sampled_frames"]
    sampled_timestamps_ms: list[int] = Field(max_length=120)
    limitations: list[Text] = Field(max_length=30)


class FrameSubjectDraft(Contract):
    character_id: Id
    appearance: Text
    expression: OptionalText = None
    action: OptionalText = None
    interaction: OptionalText = None


class FrameCameraDraft(Contract):
    framing: OptionalText = None
    angle: OptionalText = None


class FrameObservationDraft(Contract):
    timestamp_ms: int | None = Field(default=None, ge=0, strict=True)
    description: Text
    scene: Text
    subjects: list[FrameSubjectDraft] = Field(default_factory=list, max_length=30)
    camera: FrameCameraDraft
    lighting: OptionalText = None


class VisualDraft(Contract):
    summary: Text
    visual_style: list[Text] = Field(default_factory=list, max_length=30)
    frames: list[FrameObservationDraft] = Field(min_length=1, max_length=18)


class Moment(Interval):
    what_happens: Text
    why_it_matters: Text


class Visual(Contract):
    schema_version: Literal[2]
    summary: Text
    subjects: list[Text] = Field(max_length=30)
    scenes: list[Text] = Field(max_length=120)
    visual_style: list[Text] = Field(max_length=30)
    editing_rhythm: Text
    visual_audio_relation: Text
    key_moments: list[Moment] = Field(max_length=120)
    coverage: Coverage
    characters: list[Character] = Field(max_length=30)
    shots: list[Shot] = Field(min_length=1, max_length=120)
    evidence: list[Evidence] = Field(min_length=1, max_length=1000)


class Hook(Contract):
    type: Text
    evidence: Text
    start_ms: int = Field(ge=0, strict=True)
    why_it_works: Text


class Beat(Interval):
    purpose: Text
    visual_evidence: Text
    speech_evidence: Text


class Structure(Contract):
    pattern: Text
    beats: list[Beat] = Field(min_length=1, max_length=120)


class Topic(Contract):
    title: Text
    angle: Text
    hook: Text
    outline: list[Text] = Field(min_length=3, max_length=5)


class DraftOverall(Contract):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)
    ]
    creative_additions: list[Text] = Field(default_factory=list, max_length=30)


class DraftShot(Contract):
    shot_id: Id
    text: Text
    dialogue_segment_ids: list[Id] = Field(default_factory=list, max_length=100)
    creative_additions: list[Text] = Field(default_factory=list, max_length=30)
    limitations: list[Text] = Field(default_factory=list, max_length=30)


class FusionDraft(Contract):
    overall: DraftOverall
    shots: list[DraftShot] = Field(min_length=1, max_length=120)
    negative_prompt: NullableText = None
    limitations: list[Text] = Field(default_factory=list, max_length=30)
    topic_ideas: list[Topic] = Field(min_length=3, max_length=3)


class OverallPrompt(Contract):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)
    ]
    evidence_ids: list[Id] = Field(min_length=1, max_length=1000)
    creative_additions: list[Text] = Field(max_length=30)


class ShotPrompt(Interval):
    shot_id: Id
    text: Text
    evidence_ids: list[Id] = Field(min_length=1, max_length=100)
    dialogue_segment_ids: list[Id] = Field(max_length=100)
    creative_additions: list[Text] = Field(max_length=30)
    limitations: list[Text] = Field(max_length=30)


class PromptBundle(Contract):
    language: Literal["zh", "en"]
    overall: OverallPrompt
    shots: list[ShotPrompt] = Field(min_length=1, max_length=120)
    negative_prompt: NullableText = None
    limitations: list[Text] = Field(max_length=30)


class Report(Contract):
    schema_version: Literal[2]
    positioning: Text
    summary: Text
    hook: Hook
    structure: Structure
    visual_language: Text
    audience: list[Text] = Field(max_length=30)
    why_it_works: list[Text] = Field(max_length=30)
    reusable_assets: list[Text] = Field(max_length=30)
    risks: list[Text] = Field(max_length=30)
    topic_ideas: list[Topic] = Field(min_length=3, max_length=3)
    evidence: list[Evidence] = Field(min_length=1, max_length=1000)
    prompt_bundle: PromptBundle
    prompt_version: Annotated[str, StringConstraints(max_length=80)] | None = None
    analysis_goal: (
        Literal["content_strategy", "product_conversion", "storytelling"] | None
    ) = None


def _unique(rows: list[dict], key: str) -> set[str]:
    ids = [r[key] for r in rows]
    if len(set(ids)) != len(ids):
        raise InsightValidationError("duplicate_" + key)
    return set(ids)


def _validate_tree(node, duration_ms: int, evidence: dict):
    if isinstance(node, dict):
        if "start_ms" in node:
            if node["start_ms"] > duration_ms + 500 or (
                "end_ms" in node
                and not node["start_ms"] < node["end_ms"] <= duration_ms + 500
            ):
                raise InsightValidationError("invalid_time_range")
        for ref in node.get("evidence_ids", []):
            if ref not in evidence:
                raise InsightValidationError("unknown_evidence")
        for ref in node.get("dialogue_segment_ids", []):
            if ref not in evidence or evidence[ref]["source"] != "asr":
                raise InsightValidationError("unknown_dialogue")
        for child in node.values():
            _validate_tree(child, duration_ms, evidence)
    elif isinstance(node, list):
        for child in node:
            _validate_tree(child, duration_ms, evidence)


def _validate(payload, model, duration_ms):
    if not isinstance(duration_ms, int) or duration_ms <= 0:
        raise InsightValidationError("invalid_duration")
    try:
        data = model.model_validate(payload).model_dump()
    except (ValidationError, TypeError) as exc:
        raise InsightValidationError("invalid_contract") from exc
    _unique(data["evidence"], "evidence_id")
    _validate_tree(data, duration_ms, {r["evidence_id"]: r for r in data["evidence"]})
    return data


def _ordered_shots(shots):
    _unique(shots, "shot_id")
    if any(b["start_ms"] < a["end_ms"] for a, b in zip(shots, shots[1:])):
        raise InsightValidationError("overlapping_shots")


def validate_report(payload: dict, *, duration_ms: int) -> dict:
    data = _validate(payload, Report, duration_ms)
    _ordered_shots(data["prompt_bundle"]["shots"])
    return data


def validate_visual(payload: dict, *, duration_ms: int) -> dict:
    data = _validate(payload, Visual, duration_ms)
    _ordered_shots(data["shots"])
    characters = _unique(data["characters"], "character_id")
    times = data["coverage"]["sampled_timestamps_ms"]
    if data["coverage"]["mode"] == "sampled_frames":
        if (
            not times
            or not data["coverage"]["limitations"]
            or any(s["boundary_precision"] == "exact" for s in data["shots"])
            or any(e["precision"] == "exact" for e in data["evidence"])
        ):
            raise InsightValidationError("invalid_sparse_claim")
        for shot in data["shots"]:
            for subject in shot["subjects"]:
                if any(a["sequence"] for a in subject["actions"]):
                    raise InsightValidationError("invalid_sparse_sequence")
    if times != sorted(set(times)) or any(t < 0 or t > duration_ms for t in times):
        raise InsightValidationError("invalid_sample_times")
    for shot in data["shots"]:
        for subject in shot["subjects"]:
            if subject["character_id"] not in characters:
                raise InsightValidationError("unknown_character")
            for key in ("expressions", "actions", "interactions"):
                for event in subject[key]:
                    if (
                        event["start_ms"] < shot["start_ms"]
                        or event["end_ms"] > shot["end_ms"]
                    ):
                        raise InsightValidationError("event_outside_shot")
    return data


def validate_fusion_draft(payload: dict) -> dict:
    try:
        return FusionDraft.model_validate(payload).model_dump()
    except (ValidationError, TypeError) as exc:
        raise InsightValidationError("invalid_fusion_draft") from exc


def validate_visual_draft(payload: dict) -> dict:
    try:
        return VisualDraft.model_validate(payload).model_dump()
    except (ValidationError, TypeError) as exc:
        raise InsightValidationError("invalid_visual_draft") from exc
