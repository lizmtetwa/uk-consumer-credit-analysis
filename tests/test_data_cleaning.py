import csv
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from src.data_cleaning import (
    BOE_SERIES_FILES,
    PROJECT_MONTHS,
    DataValidationError,
    Observation,
    clean_project_data,
    monthly_bank_rates,
    read_boe_series,
    read_ons_cpi,
    reconcile_consumer_credit,
    select_monthly_cpi,
    select_monthly_observations,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"


class DataCleaningTests(unittest.TestCase):
    def test_consumer_credit_has_84_months_and_reconciles(self):
        monthly = {}
        for key in ("total", "card", "other"):
            filename, code = BOE_SERIES_FILES[key]
            series = read_boe_series(RAW_DIR / filename, code)
            monthly[key] = select_monthly_observations(
                series.observations, dataset_name=code
            )
            self.assertEqual(len(monthly[key]), 84)
            self.assertEqual(tuple(monthly[key]), PROJECT_MONTHS)

        deltas = reconcile_consumer_credit(
            monthly["total"], monthly["card"], monthly["other"]
        )
        self.assertEqual(len(deltas), 84)
        self.assertTrue(all(abs(delta) <= Decimal("1") for delta in deltas.values()))
        self.assertEqual(sum(delta == 0 for delta in deltas.values()), 65)

    def test_cpi_selects_all_84_monthly_observations(self):
        cpi = read_ons_cpi(RAW_DIR / "uk_cpi_annual_inflation_corrected.csv")
        monthly = select_monthly_cpi(cpi)
        self.assertEqual(cpi.metadata["CDID"], "D7G7")
        self.assertEqual(cpi.metadata["Unit"], "%")
        self.assertEqual(len(monthly), 84)
        self.assertEqual(tuple(monthly), PROJECT_MONTHS)

    def test_bank_rate_uses_last_observation_and_flags_partial_month(self):
        series = read_boe_series(
            RAW_DIR / BOE_SERIES_FILES["bank_rate"][0],
            BOE_SERIES_FILES["bank_rate"][1],
        )
        monthly = monthly_bank_rates(series.observations)
        self.assertEqual(len(monthly), 84)
        self.assertEqual(monthly["2025-12"].observation.date, date(2025, 12, 12))
        self.assertTrue(monthly["2025-12"].incomplete)
        self.assertTrue(
            all(not monthly[month].incomplete for month in PROJECT_MONTHS[:-1])
        )

    def test_bank_rate_conversion_selects_on_or_before_month_end(self):
        observations = [
            Observation(date(2025, 2, 3), Decimal("4.25"), "4.25"),
            Observation(date(2025, 1, 30), Decimal("4.5"), "4.5"),
        ]
        monthly = monthly_bank_rates(observations, ("2025-01", "2025-02"))
        self.assertEqual(monthly["2025-01"].observation.date, date(2025, 1, 30))
        self.assertEqual(monthly["2025-01"].observation.value_text, "4.5")
        self.assertFalse(monthly["2025-01"].incomplete)
        self.assertEqual(monthly["2025-02"].observation.date, date(2025, 2, 3))
        self.assertTrue(monthly["2025-02"].incomplete)

    def test_missing_values_and_duplicate_dates_are_rejected(self):
        with tempfile.TemporaryDirectory(dir=PROJECT_ROOT) as temporary:
            path = Path(temporary) / "fixture.csv"
            with path.open("w", newline="", encoding="utf-8") as output:
                writer = csv.writer(output)
                writer.writerow(["Date", "Fixture series LPMBI2O"])
                writer.writerow(["31-Jan-19", ""])
            with self.assertRaises(DataValidationError):
                read_boe_series(path, "LPMBI2O")

            with path.open("w", newline="", encoding="utf-8") as output:
                writer = csv.writer(output)
                writer.writerow(["Date", "Fixture series LPMBI2O"])
                writer.writerow(["31-Jan-19", "10"])
                writer.writerow(["31-Jan-19", "10"])
            with self.assertRaises(DataValidationError):
                read_boe_series(path, "LPMBI2O")

    def test_reconciliation_rejects_differences_over_one_million(self):
        month = "2019-01"
        total = {
            month: Observation(date(2019, 1, 31), Decimal("102"), "102")
        }
        card = {
            month: Observation(date(2019, 1, 31), Decimal("50"), "50")
        }
        other = {
            month: Observation(date(2019, 1, 31), Decimal("50"), "50")
        }
        with self.assertRaises(DataValidationError):
            reconcile_consumer_credit(total, card, other)

    def test_cleaning_writes_84_rows_and_preserves_reported_values(self):
        with tempfile.TemporaryDirectory(dir=PROJECT_ROOT) as temporary:
            output_dir = Path(temporary) / "processed"
            counts = clean_project_data(RAW_DIR, output_dir)
            self.assertEqual(
                counts,
                {
                    "consumer_credit_months": 84,
                    "cpi_months": 84,
                    "bank_rate_months": 84,
                },
            )
            with (output_dir / "consumer_credit_monthly.csv").open(
                newline="", encoding="utf-8"
            ) as source:
                rows = list(csv.DictReader(source))
            self.assertEqual(len(rows), 84)
            original, code = BOE_SERIES_FILES["total"]
            original_series = read_boe_series(RAW_DIR / original, code)
            original_values = {
                observation.date.strftime("%Y-%m"): observation.value_text
                for observation in original_series.observations
            }
            self.assertEqual(
                rows[0]["total_consumer_credit_gbp_m"],
                original_values[rows[0]["month"]],
            )


if __name__ == "__main__":
    unittest.main()
