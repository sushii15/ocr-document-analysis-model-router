"""Tests for Pareto frontier computation."""
import pytest
from routeproof.pareto import PolicySummary, pareto_dominant, pareto_frontier


def _s(name, q, c, l):
    return PolicySummary(name, q, c, l, 10, 0, 0)


class TestParetoDominant:
    def test_strictly_better_quality(self):
        a = _s("a", 0.9, 0.001, 300)
        b = _s("b", 0.8, 0.001, 300)
        assert pareto_dominant(a, b)
        assert not pareto_dominant(b, a)

    def test_strictly_better_cost(self):
        a = _s("a", 0.8, 0.001, 300)
        b = _s("b", 0.8, 0.002, 300)
        assert pareto_dominant(a, b)

    def test_strictly_better_latency(self):
        a = _s("a", 0.8, 0.001, 200)
        b = _s("b", 0.8, 0.001, 400)
        assert pareto_dominant(a, b)

    def test_not_dominant_when_tradeoff(self):
        a = _s("a", 0.9, 0.005, 300)   # higher quality but higher cost
        b = _s("b", 0.7, 0.001, 300)
        assert not pareto_dominant(a, b)
        assert not pareto_dominant(b, a)

    def test_equal_not_dominant(self):
        a = _s("a", 0.8, 0.001, 300)
        b = _s("b", 0.8, 0.001, 300)
        assert not pareto_dominant(a, b)


class TestParetoFrontier:
    def test_single_policy_always_on_frontier(self):
        s = [_s("only", 0.8, 0.001, 300)]
        assert pareto_frontier(s) == s

    def test_dominated_policy_excluded(self):
        dominated = _s("bad", 0.5, 0.005, 1000)
        good = _s("good", 0.9, 0.001, 300)
        front = pareto_frontier([dominated, good])
        assert len(front) == 1
        assert front[0].policy_name == "good"

    def test_tradeoff_both_on_frontier(self):
        cheap_low = _s("cheap", 0.6, 0.0001, 200)
        expensive_high = _s("quality", 0.95, 0.005, 800)
        front = pareto_frontier([cheap_low, expensive_high])
        names = {s.policy_name for s in front}
        assert names == {"cheap", "quality"}

    def test_three_way_tradeoff(self):
        fast = _s("fast", 0.7, 0.002, 150)
        cheap = _s("cheap", 0.7, 0.0001, 500)
        quality = _s("quality", 0.95, 0.008, 400)
        dominated = _s("bad", 0.5, 0.009, 600)
        front = pareto_frontier([fast, cheap, quality, dominated])
        names = {s.policy_name for s in front}
        assert "bad" not in names
        assert len(names) == 3
