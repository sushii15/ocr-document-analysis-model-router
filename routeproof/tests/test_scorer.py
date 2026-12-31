"""Tests for field-level extraction scorer."""
import pytest
from routeproof.scorer import compare_field, score_extraction


class TestCompareField:
    def test_exact_match(self):
        r = compare_field("vendor", "Acme Corp", "Acme Corp")
        assert r.passed
        assert r.match_type == "exact"

    def test_case_insensitive(self):
        r = compare_field("vendor", "ACME CORP", "acme corp")
        assert r.passed

    def test_whitespace_normalised(self):
        r = compare_field("vendor", "Acme  Corp", "Acme Corp")
        assert r.passed

    def test_missing_field(self):
        r = compare_field("total", "$100.00", None)
        assert not r.passed
        assert r.match_type == "missing"

    def test_empty_string_is_missing(self):
        r = compare_field("total", "$100.00", "   ")
        assert not r.passed
        assert r.match_type == "missing"

    def test_numeric_exact(self):
        r = compare_field("total", "$1,234.56", "$1234.56")
        assert r.passed
        assert r.match_type == "numeric"

    def test_numeric_within_tolerance(self):
        r = compare_field("total", "$100.00", "$100.004")
        assert r.passed

    def test_numeric_outside_tolerance(self):
        r = compare_field("total", "$100.00", "$102.00")
        assert not r.passed

    def test_negative_currency(self):
        r = compare_field("credit", "($50.00)", "-50.00")
        assert r.passed

    def test_date_match(self):
        r = compare_field("date", "12/25/2026", "12/25/2026")
        assert r.passed

    def test_date_different_separators(self):
        r = compare_field("date", "2026-12-25", "2026/12/25")
        assert r.passed

    def test_date_mismatch(self):
        r = compare_field("date", "01/15/2026", "01/16/2026")
        assert not r.passed

    def test_string_mismatch(self):
        r = compare_field("vendor", "Acme Corp", "Globex LLC")
        assert not r.passed
        assert r.match_type == "failed"


class TestScoreExtraction:
    def test_all_correct(self):
        result = score_extraction(
            "ex1", "gpt-4o",
            {"vendor": "Acme", "total": "$100.00"},
            {"vendor": "Acme", "total": "$100.00"},
        )
        assert result.quality_score == 1.0

    def test_all_missing(self):
        result = score_extraction(
            "ex1", "gpt-4o",
            {"vendor": "Acme", "total": "$100.00"},
            {},
        )
        assert result.quality_score == 0.0

    def test_partial(self):
        result = score_extraction(
            "ex1", "gpt-4o",
            {"vendor": "Acme", "total": "$100.00", "date": "01/01/2026"},
            {"vendor": "Acme", "total": "$999.00"},  # total wrong, date missing
        )
        assert result.quality_score == pytest.approx(1 / 3, abs=0.01)

    def test_field_precision_excludes_missing(self):
        result = score_extraction(
            "ex1", "gpt-4o",
            {"a": "x", "b": "y", "c": "z"},
            {"a": "x", "b": "WRONG"},  # c missing
        )
        # 1 passed out of 2 non-missing = 0.5 precision
        assert result.field_precision == pytest.approx(0.5)
        # 1 passed out of 3 total = 0.333 recall
        assert result.field_recall == pytest.approx(1 / 3, abs=0.01)
