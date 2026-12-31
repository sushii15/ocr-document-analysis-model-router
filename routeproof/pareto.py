"""Pareto frontier computation for quality vs cost tradeoffs."""
from __future__ import annotations
from dataclasses import dataclass
from typing import List


@dataclass
class PolicySummary:
    policy_name: str
    mean_quality: float
    mean_cost_usd: float
    mean_latency_ms: float
    example_count: int
    cost_exceedances: int        # examples where cost > budget
    quality_regressions: int     # examples where quality < baseline


def pareto_dominant(a: PolicySummary, b: PolicySummary) -> bool:
    """Return True if `a` Pareto-dominates `b` (better or equal on all axes, strict on one)."""
    better_quality = a.mean_quality >= b.mean_quality
    better_cost = a.mean_cost_usd <= b.mean_cost_usd
    better_latency = a.mean_latency_ms <= b.mean_latency_ms
    strictly_better = (
        a.mean_quality > b.mean_quality
        or a.mean_cost_usd < b.mean_cost_usd
        or a.mean_latency_ms < b.mean_latency_ms
    )
    return better_quality and better_cost and better_latency and strictly_better


def pareto_frontier(summaries: List[PolicySummary]) -> List[PolicySummary]:
    """Return the non-dominated subset (Pareto front)."""
    frontier = []
    for candidate in summaries:
        dominated = any(
            pareto_dominant(other, candidate)
            for other in summaries
            if other.policy_name != candidate.policy_name
        )
        if not dominated:
            frontier.append(candidate)
    return frontier
