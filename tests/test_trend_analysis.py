import csv
import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from src.trend_analysis import (
    DEFAULT_PROCESSED_DIR,
    TrendDataError,
    analyze_trends,
    load_trend_data,
    percent_change,
    render_report,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class TrendAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_trend_data(DEFAULT_PROCESSED_DIR)
        cls.report = analyze_trends(cls.data)

    def test_annual_balances_and_growth_use_december_observations(self):
        self.assertEqual(len(self.report.annual), 7)
        self.assertEqual(self.report.annual[0].year, 2019)
        self.assertIsNone(self.report.annual[0].total_yoy_percent)
        self.assertEqual(self.report.annual[0].total_gbp_m, Decimal("224310"))
        self.assertEqual(self.report.annual[-1].total_gbp_m, Decimal("247824"))
        self.assertEqual(
            self.report.annual[1].total_yoy_percent.quantize(Decimal("0.1")),
            Decimal("-9.9"),
        )
        self.assertEqual(
            self.report.annual[-1].card_yoy_percent.quantize(Decimal("0.1")),
            Decimal("8.7"),
        )

    def test_consumer_credit_composition_uses_reported_total(self):
        latest = self.report.annual[-1]
        self.assertEqual(
            latest.card_share_percent.quantize(Decimal("0.1")), Decimal("31.6")
        )
        self.assertEqual(
            latest.other_share_percent.quantize(Decimal("0.1")), Decimal("68.4")
        )
        self.assertEqual(latest.reconciliation_delta_gbp_m, Decimal("1"))

    def test_inflation_and_bank_rate_extrema_and_partial_december(self):
        self.assertEqual(self.report.cpi_peak_month, "2022-10")
        self.assertEqual(self.report.cpi_peak_percent, Decimal("11.1"))
        self.assertEqual(self.report.bank_rate_peak_month, "2023-08")
        self.assertEqual(self.report.bank_rate_peak_percent, Decimal("5.25"))
        latest = self.report.annual[-1]
        self.assertEqual(latest.december_bank_rate_percent, Decimal("4"))
        self.assertEqual(
            latest.december_bank_rate_source_date.isoformat(), "2025-12-12"
        )
        self.assertEqual(latest.incomplete_bank_rate_months, 1)

    def test_period_comparisons_cover_pandemic_and_later_periods(self):
        pandemic, inflation_build_up, later = self.report.comparisons
        self.assertEqual((pandemic.start_month, pandemic.end_month), ("2019-12", "2020-12"))
        self.assertEqual(
            pandemic.total_change_percent.quantize(Decimal("0.1")),
            Decimal("-9.9"),
        )
        self.assertEqual(
            pandemic.card_change_percent.quantize(Decimal("0.1")),
            Decimal("-19.4"),
        )
        self.assertEqual(
            inflation_build_up.cpi_change_percentage_points, Decimal("9.9")
        )
        self.assertEqual((later.start_month, later.end_month), ("2022-12", "2025-12"))
        self.assertEqual(
            later.total_change_percent.quantize(Decimal("0.1")), Decimal("19.8")
        )
        self.assertTrue(later.end_bank_rate_incomplete)

    def test_percentage_change_and_causal_caveat_are_reproducible(self):
        self.assertEqual(
            percent_change(Decimal("100"), Decimal("110")), Decimal("10")
        )
        self.assertIn("does not estimate causal effects", self.report.interpretation_limit)
        self.assertEqual(
            render_report(self.report),
            render_report(analyze_trends(load_trend_data(DEFAULT_PROCESSED_DIR))),
        )

    def test_duplicate_months_and_missing_values_are_rejected(self):
        with tempfile.TemporaryDirectory(dir=PROJECT_ROOT) as temporary:
            processed = Path(temporary)
            for name in (
                "consumer_credit_monthly.csv",
                "cpi_annual_inflation_monthly.csv",
                "bank_rate_monthly.csv",
            ):
                shutil.copyfile(DEFAULT_PROCESSED_DIR / name, processed / name)

            consumer_path = processed / "consumer_credit_monthly.csv"
            with consumer_path.open(newline="", encoding="utf-8") as source:
                rows = list(csv.DictReader(source))
            rows[1]["month"] = rows[0]["month"]
            with consumer_path.open("w", newline="", encoding="utf-8") as output:
                writer = csv.DictWriter(output, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaises(TrendDataError):
                load_trend_data(processed)

            rows[1]["month"] = "2019-02"
            rows[0]["total_consumer_credit_gbp_m"] = ""
            with consumer_path.open("w", newline="", encoding="utf-8") as output:
                writer = csv.DictWriter(output, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaises(TrendDataError):
                load_trend_data(processed)


if __name__ == "__main__":
    unittest.main()
