"""Model catalog — ported from src/services/modelCatalog.ts (ISC licence, same repo).

Each entry: (id, tier, hosting, cost_input_per_1k, cost_output_per_1k,
             latency_ms, quality_score, compliance_tags, is_open_weight)
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class ModelSpec:
    id: str
    name: str
    provider: str
    tier: str                        # nano | small | mid | frontier
    hosting: str                     # cloud | self-hosted
    cost_input_per_1k: float         # USD per 1k input tokens
    cost_output_per_1k: float        # USD per 1k output tokens
    latency_ms: int
    quality_score: int               # 0-100 benchmark proxy
    compliance_tags: List[str] = field(default_factory=list)
    is_open_weight: bool = False


CATALOG: List[ModelSpec] = [
    ModelSpec("claude-haiku-4-5",       "Claude Haiku 4.5",       "anthropic", "nano",     "cloud",        0.0008,  0.004,   300, 68,  ["soc2"]),
    ModelSpec("gpt-4o-mini",            "GPT-4o Mini",            "openai",    "nano",     "cloud",        0.00015, 0.0006,  350, 65,  ["soc2"]),
    ModelSpec("gemini-2.0-flash",       "Gemini 2.0 Flash",       "google",    "nano",     "cloud",        0.0001,  0.0004,  250, 67,  ["soc2"]),
    ModelSpec("mistral-small-3.1",      "Mistral Small 3.1",      "mistral",   "small",    "cloud",        0.0001,  0.0003,  400, 70,  ["soc2", "gdpr"]),
    ModelSpec("llama-3.2-11b-vision",   "Llama 3.2 11B Vision",   "meta",      "small",    "self-hosted",  0.00015, 0.00025, 600, 62,  ["hipaa", "gdpr"], True),
    ModelSpec("claude-sonnet-4-6",      "Claude Sonnet 4.6",      "anthropic", "mid",      "cloud",        0.003,   0.015,   800, 85,  ["soc2", "gdpr", "hipaa"]),
    ModelSpec("gpt-4o",                 "GPT-4o",                 "openai",    "mid",      "cloud",        0.0025,  0.01,    900, 83,  ["soc2", "gdpr", "hipaa"]),
    ModelSpec("llama-3.3-70b",          "Llama 3.3 70B",          "meta",      "mid",      "self-hosted",  0.0004,  0.0006,  1200, 79, ["hipaa", "gdpr"], True),
    ModelSpec("qwen-2.5-72b",           "Qwen 2.5 72B",           "qwen",      "mid",      "self-hosted",  0.0004,  0.0006,  1100, 81, ["hipaa", "gdpr"], True),
    ModelSpec("deepseek-v3",            "DeepSeek V3",            "deepseek",  "mid",      "cloud",        0.00027, 0.0011,  900, 82,  ["soc2"]),
    ModelSpec("claude-opus-4-6",        "Claude Opus 4.6",        "anthropic", "frontier", "cloud",        0.015,   0.075,   2000, 97, ["soc2", "gdpr", "hipaa"]),
    ModelSpec("gpt-5",                  "GPT-5",                  "openai",    "frontier", "cloud",        0.015,   0.06,    2500, 96, ["soc2", "gdpr", "hipaa"]),
    ModelSpec("gemini-2.5-pro",         "Gemini 2.5 Pro",         "google",    "frontier", "cloud",        0.00125, 0.01,    1800, 94, ["soc2", "gdpr", "hipaa"]),
    ModelSpec("deepseek-r1-671b",       "DeepSeek R1 671B",       "deepseek",  "frontier", "self-hosted",  0.002,   0.003,   3000, 92, ["hipaa", "gdpr"], True),
]

_INDEX = {m.id: m for m in CATALOG}


def get_model(model_id: str) -> ModelSpec:
    if model_id not in _INDEX:
        raise KeyError(f"Unknown model: {model_id!r}. Known: {list(_INDEX)}")
    return _INDEX[model_id]


def list_models(
    tier: str | None = None,
    provider: str | None = None,
    open_weight_only: bool = False,
    compliance_required: list[str] | None = None,
) -> List[ModelSpec]:
    out = []
    for m in CATALOG:
        if tier and m.tier != tier:
            continue
        if provider and m.provider != provider:
            continue
        if open_weight_only and not m.is_open_weight:
            continue
        if compliance_required:
            if not all(tag in m.compliance_tags for tag in compliance_required):
                continue
        out.append(m)
    return out


def estimate_cost_usd(model: ModelSpec, input_tokens: int, output_tokens: int) -> float:
    return (
        model.cost_input_per_1k * input_tokens / 1000.0
        + model.cost_output_per_1k * output_tokens / 1000.0
    )
