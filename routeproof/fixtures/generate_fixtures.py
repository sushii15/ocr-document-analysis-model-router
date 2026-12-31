#!/usr/bin/env python3
"""Generate synthetic labeled fixture files for RouteProof.

Outputs (deterministic, seed=42):
  invoices.jsonl  — 20 labeled invoice examples
  outputs.jsonl   — pre-computed extractions for 4 models per example
  policies.yaml   — 3 named routing policies

Run: python -m routeproof.fixtures.generate_fixtures
"""
import json
import random
import sys
from pathlib import Path

SEED = 42
rng = random.Random(SEED)

VENDORS = [
    "Acme Corp", "Globex LLC", "Initech Inc", "Umbrella Ltd",
    "Bluth Company", "Pied Piper", "Hooli", "Dunder Mifflin",
    "Sterling Cooper", "Vandelay Industries",
]
ITEM_NAMES = [
    "Consulting services", "Software license", "Hardware maintenance",
    "Cloud hosting", "API access", "Support contract",
    "Training session", "Data processing", "Audit service",
]

# Models we pre-compute outputs for
MODELS = [
    # (model_id, quality_rate, latency_ms, cost_usd_per_call)
    ("gpt-4o-mini",       0.72, 350,  0.00028),
    ("gemini-2.0-flash",  0.74, 250,  0.00019),
    ("claude-sonnet-4-6", 0.91, 800,  0.00540),
    ("gpt-4o",            0.88, 900,  0.00475),
]


def make_invoice(idx: int) -> dict:
    vendor = rng.choice(VENDORS)
    year = 2026
    month = rng.randint(1, 12)
    day = rng.randint(1, 28)
    inv_num = f"INV-{10000 + idx}"
    items = rng.randint(1, 4)
    subtotal = round(sum(rng.uniform(50, 1200) for _ in range(items)), 2)
    tax_rate = rng.choice([0.07, 0.08, 0.10, 0.0])
    tax = round(subtotal * tax_rate, 2)
    total = round(subtotal + tax, 2)
    due_date_day = min(28, day + 30)
    due_month = month + 1 if due_date_day <= 28 else month
    if due_month > 12:
        due_month = 1
    return {
        "example_id": f"inv_{idx:03d}",
        "document_type": "invoice",
        "input_tokens": rng.randint(400, 700),
        "output_tokens": rng.randint(200, 400),
        "fields_expected": {
            "vendor_name": vendor,
            "invoice_number": inv_num,
            "invoice_date": f"{month:02d}/{day:02d}/{year}",
            "due_date": f"{due_month:02d}/{due_date_day:02d}/{year}",
            "subtotal": f"${subtotal:.2f}",
            "tax_amount": f"${tax:.2f}",
            "total_amount": f"${total:.2f}",
        },
    }


def make_output(example: dict, model_id: str, quality_rate: float,
                latency_ms: int, cost_usd: float) -> dict:
    expected = example["fields_expected"]
    extracted = {}
    for fname, fval in expected.items():
        if rng.random() < quality_rate:
            # Correct extraction
            extracted[fname] = fval
        elif rng.random() < 0.3:
            # Field missing
            pass
        else:
            # Slightly wrong (introduce a small error)
            if "$" in fval:
                # Numeric error: off by a few cents
                num_str = fval.replace("$", "")
                try:
                    num = float(num_str) + rng.uniform(-2, 2)
                    extracted[fname] = f"${num:.2f}"
                except ValueError:
                    extracted[fname] = fval
            else:
                # String error: append extra noise
                extracted[fname] = fval + (" Inc." if rng.random() < 0.5 else "")
    return {
        "example_id": example["example_id"],
        "model_id": model_id,
        "fields_extracted": extracted,
        "latency_ms": latency_ms + rng.randint(-30, 30),
        "cost_usd": round(cost_usd + rng.uniform(-0.00005, 0.00005), 6),
    }


def main():
    out_dir = Path(__file__).parent
    n_examples = 20

    examples = [make_invoice(i) for i in range(n_examples)]
    outputs = []
    for ex in examples:
        for model_id, qr, lat, cost in MODELS:
            outputs.append(make_output(ex, model_id, qr, lat, cost))

    # Policies — constrained to the 4 models we have fixture outputs for
    fixture_models = ["gpt-4o-mini", "gemini-2.0-flash", "claude-sonnet-4-6", "gpt-4o"]
    policies = {
        # Always use the highest-quality model (expensive)
        "fixed_frontier": {
            "strategy": "quality",
            "allowed_models": fixture_models,
        },
        # Prefer cheapest model that meets a minimum quality bar
        "cost_aware": {
            "strategy": "cost",
            "allowed_models": fixture_models,
            "min_quality_score": 65,
        },
        # Balance quality, cost, latency — mid-tier preferred
        "balanced_v4": {
            "strategy": "balanced",
            "allowed_models": fixture_models,
            "min_quality_score": 65,
        },
    }

    # Write files
    with open(out_dir / "invoices.jsonl", "w", encoding="utf-8") as f:
        for ex in examples:
            f.write(json.dumps(ex) + "\n")

    with open(out_dir / "outputs.jsonl", "w", encoding="utf-8") as f:
        for row in outputs:
            f.write(json.dumps(row) + "\n")

    import yaml
    with open(out_dir / "policies.yaml", "w", encoding="utf-8") as f:
        yaml.dump(policies, f, default_flow_style=False, sort_keys=False)

    print(f"Generated {len(examples)} examples, "
          f"{len(outputs)} output rows, "
          f"{len(policies)} policies -> {out_dir}")


if __name__ == "__main__":
    main()
