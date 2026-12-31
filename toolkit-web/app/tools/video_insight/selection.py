"""Shared selection-to-stage rules used by quotes, workers and report reads."""

OUTPUTS = ("transcript", "prompt", "storyboard", "ocr", "creative_plan")
CLOUD_OUTPUTS = {"transcript", "prompt", "storyboard"}
STAGES = ("visual", "asr", "ocr", "analysis")
CLOUD_BUDGET = {
    "max_seconds": 300, "visual_model": "qwen3-vl-flash",
    "visual_max_tokens": 1600, "visual_ktokens": 48,
    "video_fps": 0.2, "video_max_pixels": 262144,
}


def selected_outputs(source):
    selected = source.get("requested_outputs")
    if selected is not None:
        if not isinstance(selected, list) or not selected or any(x not in OUTPUTS for x in selected):
            raise ValueError("请选择至少一种有效的视频功能")
        if source.get("task_kind") == "cloud_insight" and not set(selected) <= CLOUD_OUTPUTS:
            raise ValueError("云端暂不支持此功能，请使用 Desktop")
        return sorted(set(selected))
    if source.get("task_kind") == "cloud_insight":
        raise ValueError("请选择需要的视频功能")
    if source.get("task_kind") == "transcript":
        return ["transcript"]
    return sorted(["transcript", "prompt", "storyboard", "creative_plan"] +
                  (["ocr"] if source.get("with_ocr", True) else []))


def output_dependencies(source):
    cloud = source.get("task_kind") == "cloud_insight"
    return {
        "transcript": ("asr",), "storyboard": ("visual",), "ocr": ("ocr",),
        "prompt": ("visual",) if cloud else ("visual", "analysis"),
        "creative_plan": ("visual", "analysis"),
    }


def stage_plan(source, audio_state=None):
    dependencies = output_dependencies(source)
    stages = {stage for output in selected_outputs(source) for stage in dependencies[output]}
    if audio_state in ("no_audio", "not_requested"):
        stages.discard("asr")
    return [stage for stage in STAGES if stage in stages]


def output_states(source, job):
    selected = selected_outputs(source)
    dependencies = output_dependencies(source)
    result = {}
    for output in OUTPUTS:
        if output not in selected:
            result[output] = "not_requested"
            continue
        states = [job.get(stage + "_status", "pending") for stage in dependencies[output]]
        if all(state == "success" for state in states):
            result[output] = "success"
        elif "failed" in states:
            result[output] = "blocked" if len(states) > 1 and states[0] == "failed" else "failed"
        elif "running" in states:
            result[output] = "running"
        elif job.get("status") in ("success", "partial_success", "failed"):
            result[output] = "blocked"
        else:
            result[output] = "pending"
    return result


def terminal_status(source, job):
    states = [state for state in output_states(source, job).values() if state != "not_requested"]
    successes = states.count("success")
    return "success" if successes == len(states) else "partial_success" if successes else "failed"


def validate_bundle_selection(source, bundle):
    requested = source.get("requested_outputs")
    bundled = bundle.get("requested_outputs")
    if (requested is not None or bundled is not None) and requested != bundled:
        raise ValueError("artifact_selection_mismatch")
