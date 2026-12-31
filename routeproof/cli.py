#!/usr/bin/env python3
"""RouteProof — offline model-routing policy comparator.

Usage:
  python -m routeproof.cli \\
    --dataset fixtures/invoices.jsonl \\
    --outputs fixtures/outputs.jsonl \\
    --policies fixtures/policies.yaml \\
    --baseline fixed_frontier \\
    --budget 0.002 \\
    --output-dir ./rp_report

Exit 0 = gate passes (no regressions, no cost exceedances).
Exit 1 = gate fails.
"""
from __future__ import annotations
import argparse
import json
import sys
import uuid
from pathlib import Path
from typing import Dict, List

import yaml

from .catalog import get_model, estimate_cost_usd
from .pareto import PolicySummary
from .policy import RoutingPolicy, apply_policy
from .report import build_report, write_html, write_json, write_markdown
from .scorer import score_extraction


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def load_jsonl(path: Path) -> List[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_outputs_index(outputs: List[dict]) -> Dict[str, Dict[str, dict]]:
    """Index: example_id -> model_id -> output row."""
    idx: Dict[str, Dict[str, dict]] = {}
    for row in outputs:
        eid = row["example_id"]
        mid = row["model_id"]
        idx.setdefault(eid, {})[mid] = row
    return idx


# ---------------------------------------------------------------------------
# Per-example evaluation
# ---------------------------------------------------------------------------

def evaluate_example(
    example: dict,
    output_index: Dict[str, Dict[str, dict]],
    policy: RoutingPolicy,
    policy_name: str,
    baseline_quality: float,
    budget_usd: float,
) -> dict:
    eid = example["example_id"]
    expected = example["fields_expected"]

    # Determine token estimates from example or use defaults
    input_tokens = example.get("input_tokens", 500)
    output_tokens = example.get("output_tokens", 300)

    decision = apply_policy(policy, input_tokens, output_tokens)
    model_id = decision.selected_model_id

    # Look up pre-computed output for the selected model
    model_outputs = output_index.get(eid, {})
    output_row = model_outputs.get(model_id)

    if output_row is None:
        # No saved output for this model — treat as missing extraction
        extracted_fields: Dict[str, str] = {}
        actual_cost = decision.estimated_cost_usd
        actual_latency = get_model(model_id).latency_ms
        missing_output = True
    else:
        extracted_fields = output_row.get("fields_extracted", {})
        actual_cost = output_row.get("cost_usd", decision.estimated_cost_usd)
        actual_latency = output_row.get("latency_ms", get_model(model_id).latency_ms)
        missing_output = False

    extraction = score_extraction(eid, model_id, expected, extracted_fields)
    quality = extraction.quality_score
    is_regression = quality < baseline_quality - 0.05   # 5-point grace margin
    cost_exceedance = actual_cost > budget_usd if budget_usd else False

    return {
        "example_id": eid,
        "policy_name": policy_name,
        "selected_model_id": model_id,
        "routing_decision": decision.reasoning,
        "quality_score": round(quality, 4),
        "baseline_quality": round(baseline_quality, 4),
        "is_quality_regression": is_regression,
        "actual_cost_usd": round(actual_cost, 6),
        "budget_usd": budget_usd,
        "is_cost_exceedance": cost_exceedance,
        "actual_latency_ms": actual_latency,
        "missing_output": missing_output,
        "field_results": [
            {
                "field": fr.field_name,
                "passed": fr.passed,
                "match_type": fr.match_type,
                "detail": fr.detail,
            }
            for fr in extraction.fields
        ],
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="RouteProof — offline routing policy comparator"
    )
    parser.add_argument("--dataset",   type=Path, required=True,
                        help="JSONL file with labeled examples")
    parser.add_argument("--outputs",   type=Path, required=True,
                        help="JSONL file with pre-computed model outputs")
    parser.add_argument("--policies",  type=Path, required=True,
                        help="YAML file defining named routing policies")
    parser.add_argument("--baseline",  default=None,
                        help="Policy name to use as quality baseline")
    parser.add_argument("--budget",    type=float, default=None,
                        help="Max cost in USD per example (optional)")
    parser.add_argument("--output-dir", type=Path, default=Path("rp_report"),
                        help="Directory for report outputs")
    parser.add_argument("--html",      action="store_true",
                        help="Also write HTML report")
    args = parser.parse_args(argv)

    # Load inputs
    for p in [args.dataset, args.outputs, args.policies]:
        if not p.exists():
            print(f"ERROR: not found: {p}", file=sys.stderr)
            sys.exit(1)

    examples = load_jsonl(args.dataset)
    raw_outputs = load_jsonl(args.outputs)
    output_index = load_outputs_index(raw_outputs)

    with open(args.policies, encoding="utf-8") as f:
        policies_raw = yaml.safe_load(f)

    named_policies: Dict[str, RoutingPolicy] = {
        name: RoutingPolicy.from_dict(cfg)
        for name, cfg in policies_raw.items()
    }

    if args.baseline and args.baseline not in named_policies:
        print(f"ERROR: baseline policy {args.baseline!r} not in policies file", file=sys.stderr)
        sys.exit(1)

    # Compute baseline quality per example using the baseline policy
    baseline_qualities: Dict[str, float] = {}
    if args.baseline:
        bpol = named_policies[args.baseline]
        for ex in examples:
            eid = ex["example_id"]
            dec = apply_policy(bpol, ex.get("input_tokens", 500), ex.get("output_tokens", 300))
            mid = dec.selected_model_id
            out = output_index.get(eid, {}).get(mid)
            if out:
                sc = score_extraction(eid, mid, ex["fields_expected"],
                                      out.get("fields_extracted", {}))
                baseline_qualities[eid] = sc.quality_score
            else:
                baseline_qualities[eid] = 0.0
    else:
        # No baseline — treat every example baseline as 0 (no regressions possible)
        for ex in examples:
            baseline_qualities[ex["example_id"]] = 0.0

    # Evaluate each policy
    all_per_example: List[dict] = []
    summaries: List[PolicySummary] = []

    for pname, policy in named_policies.items():
        policy_rows = []
        for ex in examples:
            eid = ex["example_id"]
            row = evaluate_example(
                ex, output_index, policy, pname,
                baseline_qualities[eid], args.budget or float("inf"),
            )
            policy_rows.append(row)
            all_per_example.append(row)

        n = len(policy_rows)
        summaries.append(PolicySummary(
            policy_name=pname,
            mean_quality=sum(r["quality_score"] for r in policy_rows) / n,
            mean_cost_usd=sum(r["actual_cost_usd"] for r in policy_rows) / n,
            mean_latency_ms=sum(r["actual_latency_ms"] for r in policy_rows) / n,
            example_count=n,
            cost_exceedances=sum(1 for r in policy_rows if r["is_cost_exceedance"]),
            quality_regressions=sum(1 for r in policy_rows if r["is_quality_regression"]),
        ))

    run_id = f"rp-{uuid.uuid4().hex[:8]}"
    report = build_report(
        run_id=run_id,
        policies=list(policies_raw.keys()),
        summaries=summaries,
        per_example=all_per_example,
        baseline_policy=args.baseline,
        budget_usd_per_example=args.budget,
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_json(report, args.output_dir / "report.json")
    write_markdown(report, args.output_dir / "report.md")
    if args.html:
        write_html(report, args.output_dir / "report.html")

    # Print summary
    print(f"RouteProof run {run_id}: {len(examples)} examples, "
          f"{len(named_policies)} policies")
    for s in summaries:
        pf = " [PARETO]" if s.policy_name in {x for x in report['pareto_frontier']} else ""
        print(f"  {s.policy_name}: quality={s.mean_quality:.3f}  "
              f"cost=${s.mean_cost_usd:.5f}  "
              f"latency={s.mean_latency_ms:.0f}ms  "
              f"regressions={s.quality_regressions}  "
              f"cost_exceedances={s.cost_exceedances}{pf}")
    print(f"Report: {args.output_dir}/report.json")

    if report["gate_pass"]:
        print("Gate: PASS")
        sys.exit(0)
    else:
        print(f"Gate: FAIL — {report['gate_details']['total_quality_regressions']} "
              f"regression(s), {report['gate_details']['total_cost_exceedances']} "
              f"cost exceedance(s)")
        sys.exit(1)


if __name__ == "__main__":
    main()
