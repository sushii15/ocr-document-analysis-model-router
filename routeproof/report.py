"""Generate JSON, Markdown, and HTML reports from a RouteProof evaluation run."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from .pareto import PolicySummary, pareto_frontier


def build_report(
    run_id: str,
    policies: List[dict],
    summaries: List[PolicySummary],
    per_example: List[dict],
    baseline_policy: Optional[str],
    budget_usd_per_example: Optional[float],
) -> dict:
    frontier = pareto_frontier(summaries)
    frontier_names = {s.policy_name for s in frontier}

    regressions = 0
    cost_exceedances = 0
    for s in summaries:
        regressions += s.quality_regressions
        cost_exceedances += s.cost_exceedances

    return {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "example_count": summaries[0].example_count if summaries else 0,
        "policies": policies,
        "baseline_policy": baseline_policy,
        "budget_usd_per_example": budget_usd_per_example,
        "summaries": [
            {
                "policy_name": s.policy_name,
                "mean_quality": round(s.mean_quality, 4),
                "mean_cost_usd": round(s.mean_cost_usd, 6),
                "mean_latency_ms": round(s.mean_latency_ms, 1),
                "quality_regressions": s.quality_regressions,
                "cost_exceedances": s.cost_exceedances,
                "on_pareto_frontier": s.policy_name in frontier_names,
            }
            for s in summaries
        ],
        "pareto_frontier": list(frontier_names),
        "gate_pass": regressions == 0 and cost_exceedances == 0,
        "gate_details": {
            "total_quality_regressions": regressions,
            "total_cost_exceedances": cost_exceedances,
        },
        "per_example": per_example,
    }


def write_json(report: dict, path: Path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)


def write_markdown(report: dict, path: Path):
    summaries = report["summaries"]
    frontier = set(report["pareto_frontier"])
    gate = "PASS" if report["gate_pass"] else "FAIL"
    gate_sym = "✅" if report["gate_pass"] else "❌"

    rows = ""
    for s in summaries:
        pf = "✓" if s["policy_name"] in frontier else ""
        rows += (
            f"| {s['policy_name']} "
            f"| {s['mean_quality']:.3f} "
            f"| ${s['mean_cost_usd']:.5f} "
            f"| {s['mean_latency_ms']:.0f} ms "
            f"| {s['quality_regressions']} "
            f"| {s['cost_exceedances']} "
            f"| {pf} |\n"
        )

    md = f"""# RouteProof Report — {report['generated_at']}

**Run:** `{report['run_id']}`
**Examples:** {report['example_count']}
**Gate:** {gate_sym} {gate}

## Policy Comparison

| Policy | Mean Quality | Mean Cost | Mean Latency | Quality Regressions | Cost Exceedances | Pareto |
|--------|-------------|-----------|-------------|---------------------|-----------------|--------|
{rows}
**Pareto frontier:** {', '.join(sorted(frontier)) or '—'}

## Gate Details

- Quality regressions vs baseline: {report['gate_details']['total_quality_regressions']}
- Cost exceedances vs budget: {report['gate_details']['total_cost_exceedances']}
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(md)


def write_html(report: dict, path: Path):
    summaries = report["summaries"]
    frontier = set(report["pareto_frontier"])
    gate = "PASS" if report["gate_pass"] else "FAIL"
    gate_color = "green" if report["gate_pass"] else "red"

    rows = ""
    for s in summaries:
        pf = "✓" if s["policy_name"] in frontier else ""
        cls = "pareto" if pf else ""
        rows += f"""
        <tr class="{cls}">
          <td>{s['policy_name']}</td>
          <td>{s['mean_quality']:.3f}</td>
          <td>${s['mean_cost_usd']:.5f}</td>
          <td>{s['mean_latency_ms']:.0f} ms</td>
          <td>{s['quality_regressions']}</td>
          <td>{s['cost_exceedances']}</td>
          <td>{pf}</td>
        </tr>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>RouteProof — {report['run_id']}</title>
<style>
  body {{ font-family: monospace; max-width: 1100px; margin: 2rem auto; padding: 0 1rem; color: #111; }}
  h1 {{ color: #1a1a2e; }}
  table {{ border-collapse: collapse; width: 100%; margin-top: 1rem; }}
  th, td {{ border: 1px solid #ccc; padding: 6px 10px; text-align: right; }}
  th {{ background: #1a1a2e; color: white; text-align: center; }}
  td:first-child {{ text-align: left; }}
  tr.pareto td {{ background: #e8f5e9; }}
  .gate {{ font-size: 1.4rem; font-weight: bold; color: {gate_color}; }}
  .summary {{ display: flex; gap: 2rem; margin: 1rem 0; flex-wrap: wrap; }}
  .stat {{ background: #f5f5f5; padding: 0.75rem 1.5rem; border-radius: 4px; }}
  .stat strong {{ display: block; font-size: 1.5rem; }}
</style>
</head>
<body>
<h1>RouteProof Regression Report</h1>
<p>Run: <code>{report['run_id']}</code> &nbsp;|&nbsp; Generated: {report['generated_at']}</p>
<p class="gate">Gate: {gate}</p>

<div class="summary">
  <div class="stat"><strong>{report['example_count']}</strong>Examples</div>
  <div class="stat"><strong>{report['gate_details']['total_quality_regressions']}</strong>Quality Regressions</div>
  <div class="stat"><strong>{report['gate_details']['total_cost_exceedances']}</strong>Cost Exceedances</div>
  <div class="stat"><strong>{', '.join(sorted(frontier)) or '—'}</strong>Pareto Frontier</div>
</div>

<h2>Policy Summary</h2>
<table>
  <tr>
    <th>Policy</th><th>Mean Quality</th><th>Mean Cost</th><th>Mean Latency</th>
    <th>Quality Regressions</th><th>Cost Exceedances</th><th>Pareto</th>
  </tr>
  {rows}
</table>
</body>
</html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
