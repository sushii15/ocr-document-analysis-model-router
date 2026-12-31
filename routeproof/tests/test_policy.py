"""Tests for routing policy evaluation."""
import pytest
from routeproof.policy import RoutingPolicy, apply_policy


class TestPolicyFiltering:
    def test_allowed_models_respected(self):
        policy = RoutingPolicy(strategy="quality", allowed_models=["gpt-4o"])
        decision = apply_policy(policy)
        assert decision.selected_model_id == "gpt-4o"
        assert decision.filtered_reason is None

    def test_cost_strategy_picks_cheapest(self):
        policy = RoutingPolicy(strategy="cost", allowed_models=[
            "gpt-4o-mini", "gemini-2.0-flash", "claude-sonnet-4-6"
        ])
        decision = apply_policy(policy, input_tokens=500, output_tokens=300)
        # gemini-2.0-flash has lowest cost
        assert decision.selected_model_id == "gemini-2.0-flash"

    def test_quality_strategy_picks_best(self):
        policy = RoutingPolicy(strategy="quality", allowed_models=[
            "gpt-4o-mini", "gemini-2.0-flash", "claude-sonnet-4-6", "gpt-4o"
        ])
        decision = apply_policy(policy)
        # claude-sonnet-4-6 has quality_score=85, highest in this set
        assert decision.selected_model_id == "claude-sonnet-4-6"

    def test_min_quality_filter(self):
        policy = RoutingPolicy(
            strategy="balanced",
            min_quality_score=80,
            allowed_models=["gpt-4o-mini", "gpt-4o"],  # mini has quality=65 < 80
        )
        decision = apply_policy(policy)
        assert decision.selected_model_id == "gpt-4o"

    def test_max_latency_filter(self):
        policy = RoutingPolicy(
            strategy="balanced",
            max_latency_ms=400,
            allowed_models=["gpt-4o-mini", "gemini-2.0-flash", "claude-sonnet-4-6"],
        )
        # claude-sonnet-4-6 has latency=800ms, filtered out
        decision = apply_policy(policy)
        assert decision.selected_model_id not in ("claude-sonnet-4-6",)

    def test_no_eligible_model_returns_fallback(self):
        policy = RoutingPolicy(
            strategy="balanced",
            min_quality_score=999,  # impossible
            allowed_models=["gpt-4o"],
        )
        decision = apply_policy(policy)
        assert decision.filtered_reason is not None
        assert "filtered" in decision.filtered_reason.lower()

    def test_allow_self_hosted_false(self):
        policy = RoutingPolicy(
            strategy="balanced",
            allow_self_hosted=False,
            allowed_models=["llama-3.2-11b-vision", "gpt-4o-mini"],
        )
        decision = apply_policy(policy)
        assert decision.selected_model_id == "gpt-4o-mini"

    def test_compliance_filter(self):
        policy = RoutingPolicy(
            strategy="balanced",
            required_compliance=["hipaa"],
            allowed_models=["gpt-4o-mini", "claude-sonnet-4-6"],
        )
        # gpt-4o-mini lacks hipaa; claude-sonnet-4-6 has it
        decision = apply_policy(policy)
        assert decision.selected_model_id == "claude-sonnet-4-6"

    def test_from_dict_roundtrip(self):
        d = {
            "strategy": "cost",
            "allowed_models": ["gpt-4o"],
            "min_quality_score": 70,
        }
        policy = RoutingPolicy.from_dict(d)
        assert policy.strategy == "cost"
        assert policy.min_quality_score == 70


class TestCostEstimate:
    def test_estimated_cost_positive(self):
        policy = RoutingPolicy(strategy="cost", allowed_models=["gpt-4o-mini"])
        decision = apply_policy(policy, input_tokens=500, output_tokens=300)
        assert decision.estimated_cost_usd > 0

    def test_frontier_model_costs_more_than_nano(self):
        nano = apply_policy(RoutingPolicy(allowed_models=["gpt-4o-mini"]),
                            input_tokens=500, output_tokens=300)
        frontier = apply_policy(RoutingPolicy(allowed_models=["claude-opus-4-6"]),
                                input_tokens=500, output_tokens=300)
        assert frontier.estimated_cost_usd > nano.estimated_cost_usd
