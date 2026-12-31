# RouteProof

Offline model-routing policy comparator for document extraction.

Given a labeled document dataset and pre-computed model outputs, RouteProof
compares named routing policies on quality, cost, and latency — and fails a
PR gate when a policy regresses quality or exceeds a cost budget.

No API key or cloud account required for the core evaluation.

---

## Quickstart

```bash
# Install
pip install -r routeproof/requirements.txt

# Generate synthetic invoice fixtures (seed=42, deterministic)
python -m routeproof.fixtures.generate_fixtures

# Compare three policies; gate passes (no baseline or budget set)
python -m routeproof.cli \
  --dataset routeproof/fixtures/invoices.jsonl \
  --outputs routeproof/fixtures/outputs.jsonl \
  --policies routeproof/fixtures/policies.yaml \
  --output-dir rp_report

# Gate fails: cost_aware regresses vs fixed_frontier, fixed_frontier exceeds $0.002 budget
python -m routeproof.cli \
  --dataset routeproof/fixtures/invoices.jsonl \
  --outputs routeproof/fixtures/outputs.jsonl \
  --policies routeproof/fixtures/policies.yaml \
  --baseline fixed_frontier \
  --budget 0.002 \
  --output-dir rp_report \
  --html
```

Exit 0 = gate passes. Exit 1 = gate fails (regressions or cost exceedances).

---

## Input formats

### Dataset JSONL (`invoices.jsonl`)

One example per line:

```json
{
  "example_id": "inv_000",
  "document_type": "invoice",
  "input_tokens": 512,
  "output_tokens": 280,
  "fields_expected": {
    "vendor_name": "Acme Corp",
    "invoice_number": "INV-10000",
    "invoice_date": "03/14/2026",
    "total_amount": "$1234.56"
  }
}
```

### Outputs JSONL (`outputs.jsonl`)

Pre-computed extraction for each (example, model) pair:

```json
{
  "example_id": "inv_000",
  "model_id": "gpt-4o",
  "fields_extracted": {
    "vendor_name": "Acme Corp",
    "invoice_number": "INV-10000",
    "invoice_date": "03/14/2026",
    "total_amount": "$1234.56"
  },
  "latency_ms": 870,
  "cost_usd": 0.00481
}
```

### Policy YAML (`policies.yaml`)

```yaml
fixed_frontier:
  strategy: quality
  allowed_models: [gpt-4o]

cost_aware:
  strategy: cost
  min_quality_score: 65
  allowed_models: [gpt-4o-mini, gemini-2.0-flash, claude-sonnet-4-6, gpt-4o]

balanced_v4:
  strategy: balanced
  min_quality_score: 65
  allowed_models: [gpt-4o-mini, gemini-2.0-flash, claude-sonnet-4-6, gpt-4o]
```

Policy fields: `strategy` (balanced|cost|quality|latency), `allowed_models`,
`allowed_tiers`, `allowed_providers`, `min_quality_score`, `max_latency_ms`,
`max_cost_per_1k_tokens`, `required_compliance`, `allow_self_hosted`, `force_tier`.

---

## Field scoring

Fields are compared with:
- **Exact match** after lowercasing and whitespace normalisation
- **Numeric** — currency symbols stripped, 0.5% relative tolerance or $0.01 absolute
- **Date** — separator-agnostic (`2026-12-25` == `2026/12/25`)

A missing or empty extracted field is a recall miss.

---

## Report

Three files written to `--output-dir`:

| File | Contents |
|------|----------|
| `report.json` | Full structured results, per-example field details |
| `report.md` | Markdown summary table |
| `report.html` | HTML table with Pareto-frontier rows highlighted |

---

## Running tests

```bash
python -m pytest routeproof/tests/ -v
# 45 tests, ~1 second
```

---

## Architecture

```
cli.py          CLI entrypoint; loads inputs, calls policy/scorer/pareto/report
policy.py       Port of DocRouter V3/V4 routing logic; deterministic, offline
scorer.py       Field-level extraction comparison (exact, numeric, date)
pareto.py       Pareto frontier over quality x cost x latency
report.py       JSON / Markdown / HTML report generation
catalog.py      Model catalog ported from src/services/modelCatalog.ts
fixtures/       Synthetic labeled invoice dataset (seed=42)
tests/          45 pytest tests
```

---

## Limitations

- Model catalog prices are point-in-time (December 2026). Update `catalog.py` when providers change pricing.
- Field scoring does not handle structured nested fields or multi-value arrays.
- Outputs JSONL must be pre-computed offline; RouteProof does not call any provider APIs.
- Synthetic fixtures are not real documents. Do not report fixture quality scores as real-world model accuracy.
