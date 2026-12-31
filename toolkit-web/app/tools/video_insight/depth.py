"""User-selected execution budgets, snapshotted in each quote."""
PROFILES = {
    "quick": {"label": "快速", "description": "更低预算，概览主要画面、对白与提示词，细小动作可能遗漏。",
              "visual_model": "qwen-vl-plus", "analysis_model": "qwen-turbo",
              "max_frames": 4, "ocr_frames": 2, "visual_max_edge": 768,
              "ocr_max_edge": 1280, "visual_max_tokens": 3000,
              "analysis_max_tokens": 2500, "visual_ktokens": 16,
              "analysis_ktokens": 12, "ocr_ktokens": 8},
    "standard": {"label": "标准", "description": "平衡费用与细节，分析主要表情、动作和镜头，适合日常创作。",
                 "visual_model": "qwen-vl-plus", "analysis_model": "qwen-turbo",
                 "max_frames": 8, "ocr_frames": 4, "visual_max_edge": 768,
                 "ocr_max_edge": 1280, "visual_max_tokens": 4500,
                 "analysis_max_tokens": 3500, "visual_ktokens": 24,
                 "analysis_ktokens": 20, "ocr_ktokens": 16},
    "deep": {"label": "深入", "description": "更高采样与输出预算，分析更多细节，费用与等待时间可能增加。",
             "visual_model": "qwen-vl-max", "analysis_model": "qwen-plus",
             "max_frames": 14, "ocr_frames": 6, "visual_max_edge": 960,
             "ocr_max_edge": 1280, "visual_max_tokens": 7000,
             "analysis_max_tokens": 5000, "visual_ktokens": 48,
             "analysis_ktokens": 32, "ocr_ktokens": 24},
}


def profile(depth="standard"):
    if depth not in PROFILES:
        raise ValueError("不支持的分析力度")
    return {"analysis_depth": depth, **PROFILES[depth]}


def options():
    return [{"id": key, "label": value["label"], "description": value["description"]}
            for key, value in PROFILES.items()]
