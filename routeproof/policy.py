"""Policy evaluation — select a model for a given document profile + routing policy.

Ported from routingEngineV3/V4 logic. Offline, deterministic, no network calls.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional

from .catalog import CATALOG, ModelSpec, estimate_cost_usd


# ---------------------------------------------------------------------------
# Policy schema (mirrors RoutingPolicy from types.ts)
# ---------------------------------------------------------------------------

@dataclass
class RoutingPolicy:
    strategy: str = "balanced"           # balanced | cost | quality | latency
    max_cost_per_1k_tokens: Optional[float] = None
    max_latency_ms: Optional[int] = None
    min_quality_score: Optional[int] = None
    required_compliance: Optional[List[str]] = None
    allowed_models: Optional[List[str]] = None
    allowed_tiers: Optional[List[str]] = None
    allowed_providers: Optional[List[str]] = None
    allow_self_hosted: bool = True
    force_tier: Optional[str] = None

    @staticmethod
    def from_dict(d: dict) -> "RoutingPolicy":
        return RoutingPolicy(
            strategy=d.get("strategy", "balanced"),
            max_cost_per_1k_tokens=d.get("max_cost_per_1k_tokens"),
            max_latency_ms=d.get("max_latency_ms"),
            min_quality_score=d.get("min_quality_score"),
            required_compliance=d.get("required_compliance"),
            allowed_models=d.get("allowed_models"),
            allowed_tiers=d.get("allowed_tiers"),
            allowed_providers=d.get("allowed_providers"),
            allow_self_hosted=d.get("allow_self_hosted", True),
            force_tier=d.get("force_tier"),
        )


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

_TIER_RANK = {"nano": 0, "small": 1, "mid": 2, "frontier": 3}


def _cost_score(model: ModelSpec, input_tokens: int, output_tokens: int) -> float:
    """Inverse log-normalised cost; higher = cheaper."""
    cost = estimate_cost_usd(model, input_tokens, output_tokens)
    # Reference: cheapest realistic job ~$0.00001, expensive ~$0.10
    import math
    if cost <= 0:
        return 1.0
    return max(0.0, 1.0 - (math.log10(cost) + 5) / 4.0)


def _quality_score(model: ModelSpec) -> float:
    return model.quality_score / 100.0


def _latency_score(model: ModelSpec) -> float:
    # Reference range: 200ms (best) – 3000ms (worst)
    return max(0.0, 1.0 - (model.latency_ms - 200) / 2800.0)


def _tier_bonus(model: ModelSpec) -> float:
    return _TIER_RANK.get(model.tier, 0) * 0.02


def _composite_score(
    model: ModelSpec,
    strategy: str,
    input_tokens: int,
    output_tokens: int,
) -> float:
    cs = _cost_score(model, input_tokens, output_tokens)
    qs = _quality_score(model)
    ls = _latency_score(model)
    tb = _tier_bonus(model)

    if strategy == "cost":
        return cs
    if strategy == "quality":
        return qs
    if strategy == "latency":
        return ls
    # balanced
    return qs * 0.45 + cs * 0.35 + ls * 0.20 + tb


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

@dataclass
class PolicyDecision:
    selected_model_id: str
    filtered_reason: Optional[str]       # None means selected successfully
    score: float
    cost_score: float
    quality_score: float
    latency_score: float
    estimated_cost_usd: float
    reasoning: str


def apply_policy(
    policy: RoutingPolicy,
    input_tokens: int = 500,
    output_tokens: int = 300,
) -> PolicyDecision:
    """Select a model from CATALOG given a policy and token estimates."""
    candidates = list(CATALOG)
    filtered: list[tuple[ModelSpec, str]] = []

    def _filter(model: ModelSpec, reason: str):
        filtered.append((model, reason))

    eligible = []
    for m in candidates:
        reason = _check_filter(m, policy, input_tokens, output_tokens)
        if reason:
            filtered.append((m, reason))
        else:
            eligible.append(m)

    if not eligible:
        # Return the least-worst filtered model with a reason
        candidates_sorted = sorted(
            filtered,
            key=lambda x: _composite_score(x[0], policy.strategy, input_tokens, output_tokens),
            reverse=True,
        )
        best, reason = candidates_sorted[0]
        cost = estimate_cost_usd(best, input_tokens, output_tokens)
        return PolicyDecision(
            selected_model_id=best.id,
            filtered_reason=f"All models filtered; best available: {reason}",
            score=_composite_score(best, policy.strategy, input_tokens, output_tokens),
            cost_score=_cost_score(best, input_tokens, output_tokens),
            quality_score=_quality_score(best),
            latency_score=_latency_score(best),
            estimated_cost_usd=cost,
            reasoning=f"Fallback to {best.name} — no model fully satisfied policy.",
        )

    eligible.sort(
        key=lambda m: _composite_score(m, policy.strategy, input_tokens, output_tokens),
        reverse=True,
    )
    selected = eligible[0]
    cost = estimate_cost_usd(selected, input_tokens, output_tokens)
    reasoning = (
        f"Selected {selected.name} (tier={selected.tier}, strategy={policy.strategy}). "
        f"quality={selected.quality_score}, latency={selected.latency_ms}ms, "
        f"cost=${cost:.5f}."
    )
    return PolicyDecision(
        selected_model_id=selected.id,
        filtered_reason=None,
        score=_composite_score(selected, policy.strategy, input_tokens, output_tokens),
        cost_score=_cost_score(selected, input_tokens, output_tokens),
        quality_score=_quality_score(selected),
        latency_score=_latency_score(selected),
        estimated_cost_usd=cost,
        reasoning=reasoning,
    )


def _check_filter(
    model: ModelSpec,
    policy: RoutingPolicy,
    input_tokens: int,
    output_tokens: int,
) -> Optional[str]:
    if policy.allowed_models and model.id not in policy.allowed_models:
        return f"not in allowed_models"
    if policy.allowed_tiers and model.tier not in policy.allowed_tiers:
        return f"tier {model.tier!r} not in allowed_tiers"
    if policy.allowed_providers and model.provider not in policy.allowed_providers:
        return f"provider {model.provider!r} not in allowed_providers"
    if policy.force_tier and model.tier != policy.force_tier:
        return f"tier {model.tier!r} != force_tier {policy.force_tier!r}"
    if not policy.allow_self_hosted and model.hosting == "self-hosted":
        return "self-hosted not allowed"
    if policy.max_latency_ms and model.latency_ms > policy.max_latency_ms:
        return f"latency {model.latency_ms}ms > {policy.max_latency_ms}ms"
    if policy.min_quality_score and model.quality_score < policy.min_quality_score:
        return f"quality {model.quality_score} < {policy.min_quality_score}"
    if policy.max_cost_per_1k_tokens:
        avg_cost = (model.cost_input_per_1k + model.cost_output_per_1k) / 2.0
        if avg_cost > policy.max_cost_per_1k_tokens:
            return f"avg cost ${avg_cost:.5f}/1k > ${policy.max_cost_per_1k_tokens:.5f}/1k"
    if policy.required_compliance:
        missing = [t for t in policy.required_compliance if t not in model.compliance_tags]
        if missing:
            return f"missing compliance: {missing}"
    return None
