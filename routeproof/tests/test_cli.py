"""Integration tests for the RouteProof CLI."""
import json
from pathlib import Path

import pytest

from routeproof.cli import main

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _run(args, tmp_path):
    """Run main(), absorb SystemExit(0 or 1), return report dict."""
    with pytest.raises(SystemExit):
        main(args)
    return json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))


def test_cli_produces_all_report_files(tmp_path):
    with pytest.raises(SystemExit):
        main([
            "--dataset", str(FIXTURES / "invoices.jsonl"),
            "--outputs", str(FIXTURES / "outputs.jsonl"),
            "--policies", str(FIXTURES / "policies.yaml"),
            "--baseline", "fixed_frontier",
            "--budget", "0.01",
            "--output-dir", str(tmp_path),
            "--html",
        ])
    assert (tmp_path / "report.json").exists()
    assert (tmp_path / "report.md").exists()
    assert (tmp_path / "report.html").exists()


def test_report_required_keys(tmp_path):
    report = _run([
        "--dataset", str(FIXTURES / "invoices.jsonl"),
        "--outputs", str(FIXTURES / "outputs.jsonl"),
        "--policies", str(FIXTURES / "policies.yaml"),
        "--output-dir", str(tmp_path),
    ], tmp_path)
    for key in ("run_id", "summaries", "pareto_frontier", "gate_pass", "per_example"):
        assert key in report
    assert isinstance(report["gate_pass"], bool)


def test_summary_keys_and_ranges(tmp_path):
    report = _run([
        "--dataset", str(FIXTURES / "invoices.jsonl"),
        "--outputs", str(FIXTURES / "outputs.jsonl"),
        "--policies", str(FIXTURES / "policies.yaml"),
        "--output-dir", str(tmp_path),
    ], tmp_path)
    for s in report["summaries"]:
        for key in ("policy_name", "mean_quality", "mean_cost_usd",
                    "mean_latency_ms", "on_pareto_frontier"):
            assert key in s
        assert 0.0 <= s["mean_quality"] <= 1.0
        assert s["mean_cost_usd"] >= 0


def test_all_three_policies_present(tmp_path):
    report = _run([
        "--dataset", str(FIXTURES / "invoices.jsonl"),
        "--outputs", str(FIXTURES / "outputs.jsonl"),
        "--policies", str(FIXTURES / "policies.yaml"),
        "--output-dir", str(tmp_path),
    ], tmp_path)
    names = {s["policy_name"] for s in report["summaries"]}
    assert names == {"fixed_frontier", "cost_aware", "balanced_v4"}


def test_gate_fails_on_quality_regression(tmp_path):
    """Gate should fail when cost_aware has lower quality than fixed_frontier baseline."""
    with pytest.raises(SystemExit) as exc:
        main([
            "--dataset", str(FIXTURES / "invoices.jsonl"),
            "--outputs", str(FIXTURES / "outputs.jsonl"),
            "--policies", str(FIXTURES / "policies.yaml"),
            "--baseline", "fixed_frontier",
            "--budget", "0.01",
            "--output-dir", str(tmp_path),
        ])
    assert exc.value.code == 1
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    cost_aware = next(s for s in report["summaries"] if s["policy_name"] == "cost_aware")
    fixed = next(s for s in report["summaries"] if s["policy_name"] == "fixed_frontier")
    assert cost_aware["mean_quality"] < fixed["mean_quality"]
    assert cost_aware["quality_regressions"] > 0


def test_gate_passes_when_no_budget_no_baseline(tmp_path):
    """With no baseline and no budget, gate should always pass (no regressions possible)."""
    with pytest.raises(SystemExit) as exc:
        main([
            "--dataset", str(FIXTURES / "invoices.jsonl"),
            "--outputs", str(FIXTURES / "outputs.jsonl"),
            "--policies", str(FIXTURES / "policies.yaml"),
            "--output-dir", str(tmp_path),
        ])
    assert exc.value.code == 0
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["gate_pass"] is True


def test_missing_dataset_exits_nonzero(tmp_path):
    with pytest.raises(SystemExit) as exc:
        main([
            "--dataset", str(tmp_path / "nonexistent.jsonl"),
            "--outputs", str(FIXTURES / "outputs.jsonl"),
            "--policies", str(FIXTURES / "policies.yaml"),
            "--output-dir", str(tmp_path),
        ])
    assert exc.value.code != 0


def test_per_example_has_field_results(tmp_path):
    report = _run([
        "--dataset", str(FIXTURES / "invoices.jsonl"),
        "--outputs", str(FIXTURES / "outputs.jsonl"),
        "--policies", str(FIXTURES / "policies.yaml"),
        "--output-dir", str(tmp_path),
    ], tmp_path)
    example = report["per_example"][0]
    assert "field_results" in example
    assert len(example["field_results"]) > 0
    for fr in example["field_results"]:
        assert "field" in fr
        assert "passed" in fr
        assert isinstance(fr["passed"], bool)
