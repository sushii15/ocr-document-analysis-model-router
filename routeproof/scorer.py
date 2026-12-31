"""Field-level extraction scorer.

Compares extracted fields against ground-truth labels with:
- Normalised string exact match
- Numeric comparison within tolerance
- Date normalisation
Returns a per-field pass/fail + overall quality score 0.0–1.0.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------------

_CURRENCY_RE = re.compile(r"[$£€¥₹,\s]")
_WHITESPACE_RE = re.compile(r"\s+")
_DATE_SEP_RE = re.compile(r"[-/.]")


def _normalise_string(value: str) -> str:
    v = value.lower().strip()
    v = _WHITESPACE_RE.sub(" ", v)
    return v


def _try_parse_number(value: str) -> Optional[float]:
    cleaned = _CURRENCY_RE.sub("", value).strip()
    # Handle parenthetical negatives like (1,234.56)
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    try:
        return float(cleaned.replace(",", ""))
    except ValueError:
        return None


def _try_parse_date(value: str) -> Optional[tuple]:
    """Return (year, month, day) or None."""
    parts = _DATE_SEP_RE.split(value.strip())
    if len(parts) == 3:
        try:
            nums = [int(p) for p in parts]
            # Guess format: if first part > 31 it's year-first
            if nums[0] > 31:
                return (nums[0], nums[1], nums[2])
            # Otherwise assume m/d/y or d/m/y — just normalise by sorting
            return tuple(sorted(nums, reverse=True))
        except ValueError:
            pass
    return None


# ---------------------------------------------------------------------------
# Per-field comparison
# ---------------------------------------------------------------------------

@dataclass
class FieldResult:
    field_name: str
    expected: str
    extracted: str
    passed: bool
    match_type: str    # "exact" | "numeric" | "date" | "missing" | "failed"
    detail: str = ""


def compare_field(field_name: str, expected: str, extracted: Optional[str]) -> FieldResult:
    if extracted is None or extracted.strip() == "":
        return FieldResult(field_name, expected, "", False, "missing",
                           "field absent in extraction")

    exp_norm = _normalise_string(expected)
    ext_norm = _normalise_string(extracted)

    # Exact match after normalisation
    if exp_norm == ext_norm:
        return FieldResult(field_name, expected, extracted, True, "exact")

    # Numeric comparison (within 0.5% relative tolerance or $0.01 absolute)
    exp_num = _try_parse_number(expected)
    ext_num = _try_parse_number(extracted)
    if exp_num is not None and ext_num is not None:
        abs_diff = abs(exp_num - ext_num)
        rel_diff = abs_diff / max(abs(exp_num), 1e-9)
        if abs_diff <= 0.01 or rel_diff <= 0.005:
            return FieldResult(field_name, expected, extracted, True, "numeric",
                               f"Δ={abs_diff:.4f}")
        return FieldResult(field_name, expected, extracted, False, "numeric",
                           f"expected {exp_num}, got {ext_num} (Δ={abs_diff:.4f})")

    # Date comparison
    exp_date = _try_parse_date(expected)
    ext_date = _try_parse_date(extracted)
    if exp_date and ext_date:
        if exp_date == ext_date:
            return FieldResult(field_name, expected, extracted, True, "date")
        return FieldResult(field_name, expected, extracted, False, "date",
                           f"expected {exp_date}, got {ext_date}")

    return FieldResult(field_name, expected, extracted, False, "failed",
                       f"expected {exp_norm!r}, got {ext_norm!r}")


# ---------------------------------------------------------------------------
# Document-level scoring
# ---------------------------------------------------------------------------

@dataclass
class ExtractionScore:
    example_id: str
    model_id: str
    fields: List[FieldResult] = field(default_factory=list)
    quality_score: float = 0.0        # 0.0 – 1.0
    field_precision: float = 0.0
    field_recall: float = 0.0

    def compute(self):
        total = len(self.fields)
        passed = sum(1 for f in self.fields if f.passed)
        missing = sum(1 for f in self.fields if f.match_type == "missing")
        self.quality_score = passed / total if total else 0.0
        self.field_precision = passed / (total - missing) if (total - missing) > 0 else 0.0
        self.field_recall = passed / total if total else 0.0
        return self


def score_extraction(
    example_id: str,
    model_id: str,
    expected_fields: Dict[str, str],
    extracted_fields: Dict[str, str],
) -> ExtractionScore:
    result = ExtractionScore(example_id=example_id, model_id=model_id)
    for fname, fval in expected_fields.items():
        result.fields.append(
            compare_field(fname, fval, extracted_fields.get(fname))
        )
    return result.compute()
