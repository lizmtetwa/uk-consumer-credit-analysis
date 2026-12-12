"""Reproducible descriptive trend analysis for the cleaned monthly datasets."""

from __future__ import annotations

import argparse
import csv
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Mapping

from src.data_cleaning import PROJECT_MONTHS


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RECONCILIATION_TOLERANCE = Decimal("1")

CONSUMER_FIELDS = (
    "month",
    "total_consumer_credit_gbp_m",
    "credit_card_gbp_m",
    "other_consumer_credit_gbp_m",
    "reconciliation_delta_gbp_m",
)
CPI_FIELDS = ("month", "cpi_annual_inflation_percent")
BANK_RATE_FIELDS = (
    "month_end",
    "bank_rate_percent",
    "source_observation_date",
    "incomplete",
)


class TrendDataError(ValueError):
    """Raised when a processed input is incomplete or internally inconsistent."""


@dataclass(frozen=True)
class ConsumerMonth:
    total_gbp_m: Decimal
    card_gbp_m: Decimal
    other_gbp_m: Decimal
    reconciliation_delta_gbp_m: Decimal


@dataclass(frozen=True)
class BankRateMonth:
    month_end: date
    rate_percent: Decimal
    source_date: date
    incomplete: bool


@dataclass(frozen=True)
class TrendData:
    consumer: Mapping[str, ConsumerMonth]
    cpi_percent: Mapping[str, Decimal]
    bank_rate: Mapping[str, BankRateMonth]


@dataclass(frozen=True)
class AnnualSummary:
    year: int
    total_gbp_m: Decimal
    card_gbp_m: Decimal
    other_gbp_m: Decimal
    total_yoy_percent: Decimal | None
    card_yoy_percent: Decimal | None
    other_yoy_percent: Decimal | None
    card_share_percent: Decimal
    other_share_percent: Decimal
    reconciliation_delta_gbp_m: Decimal
    mean_monthly_cpi_annual_rate_percent: Decimal
    december_cpi_annual_rate_percent: Decimal
    mean_month_end_bank_rate_percent: Decimal
    december_bank_rate_percent: Decimal
    december_bank_rate_source_date: date
    incomplete_bank_rate_months: int


@dataclass(frozen=True)
class PeriodComparison:
    label: str
    start_month: str
    end_month: str
    total_change_percent: Decimal
    card_change_percent: Decimal
    other_change_percent: Decimal
    cpi_change_percentage_points: Decimal
    bank_rate_change_percentage_points: Decimal
    end_bank_rate_incomplete: bool


@dataclass(frozen=True)
class TrendReport:
    annual: tuple[AnnualSummary, ...]
    comparisons: tuple[PeriodComparison, ...]
    cpi_peak_month: str
    cpi_peak_percent: Decimal
    bank_rate_peak_month: str
    bank_rate_peak_percent: Decimal
    key_observations: tuple[str, ...]
    interpretation_limit: str


def _parse_decimal(value: str | None, context: str) -> Decimal:
    if value is None or not value.strip():
        raise TrendDataError(f"Missing numeric value: {context}")
    try:
        parsed = Decimal(value.strip())
    except InvalidOperation as error:
        raise TrendDataError(f"Invalid numeric value {value!r}: {context}") from error
    if not parsed.is_finite():
        raise TrendDataError(f"Non-finite numeric value: {context}")
    return parsed


def _read_rows(
    path: Path, expected_fields: tuple[str, ...]
) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        if tuple(reader.fieldnames or ()) != expected_fields:
            raise TrendDataError(
                f"{path.name}: expected columns {expected_fields}, "
                f"found {tuple(reader.fieldnames or ())}"
            )
        return list(reader)


def _check_month_coverage(
    dataset: str, month_keys: list[str]
) -> None:
    if len(month_keys) != len(set(month_keys)):
        raise TrendDataError(f"{dataset}: duplicate month")
    if set(month_keys) != set(PROJECT_MONTHS):
        missing = sorted(set(PROJECT_MONTHS) - set(month_keys))
        unexpected = sorted(set(month_keys) - set(PROJECT_MONTHS))
        raise TrendDataError(
            f"{dataset}: invalid coverage; missing={missing}, unexpected={unexpected}"
        )


def _parse_month(value: str | None, context: str) -> str:
    if value is None:
        raise TrendDataError(f"Missing month: {context}")
    try:
        parsed = datetime.strptime(value, "%Y-%m")
    except ValueError as error:
        raise TrendDataError(f"Invalid month {value!r}: {context}") from error
    if parsed.strftime("%Y-%m") != value:
        raise TrendDataError(f"Invalid month {value!r}: {context}")
    return value


def load_trend_data(processed_dir: Path = DEFAULT_PROCESSED_DIR) -> TrendData:
    """Load, type, and validate the three existing processed datasets."""
    consumer_rows = _read_rows(
        processed_dir / "consumer_credit_monthly.csv", CONSUMER_FIELDS
    )
    consumer: dict[str, ConsumerMonth] = {}
    for row_number, row in enumerate(consumer_rows, start=2):
        month = _parse_month(row["month"], f"consumer credit row {row_number}")
        values = ConsumerMonth(
            total_gbp_m=_parse_decimal(
                row["total_consumer_credit_gbp_m"], f"{month} total"
            ),
            card_gbp_m=_parse_decimal(row["credit_card_gbp_m"], f"{month} card"),
            other_gbp_m=_parse_decimal(
                row["other_consumer_credit_gbp_m"], f"{month} other"
            ),
            reconciliation_delta_gbp_m=_parse_decimal(
                row["reconciliation_delta_gbp_m"], f"{month} reconciliation"
            ),
        )
        calculated_delta = values.total_gbp_m - values.card_gbp_m - values.other_gbp_m
        if values.reconciliation_delta_gbp_m != calculated_delta:
            raise TrendDataError(f"Consumer credit: incorrect reconciliation for {month}")
        if abs(calculated_delta) > RECONCILIATION_TOLERANCE:
            raise TrendDataError(
                f"Consumer credit: reconciliation exceeds tolerance for {month}"
            )
        consumer[month] = values
    _check_month_coverage("Consumer credit", [row["month"] for row in consumer_rows])

    cpi_rows = _read_rows(
        processed_dir / "cpi_annual_inflation_monthly.csv", CPI_FIELDS
    )
    cpi = {}
    for row_number, row in enumerate(cpi_rows, start=2):
        month = _parse_month(row["month"], f"CPI row {row_number}")
        cpi[month] = _parse_decimal(
            row["cpi_annual_inflation_percent"], f"{month} CPI"
        )
    _check_month_coverage("CPI", [row["month"] for row in cpi_rows])

    bank_rows = _read_rows(
        processed_dir / "bank_rate_monthly.csv", BANK_RATE_FIELDS
    )
    bank_rate = {}
    for row_number, row in enumerate(bank_rows, start=2):
        month_end_text = row["month_end"]
        try:
            month_end = date.fromisoformat(month_end_text)
            source_date = date.fromisoformat(row["source_observation_date"])
        except (TypeError, ValueError) as error:
            raise TrendDataError(
                f"Bank Rate row {row_number}: invalid date"
            ) from error
        month = month_end.strftime("%Y-%m")
        if month_end.day != monthrange(month_end.year, month_end.month)[1]:
            raise TrendDataError(
                f"Bank Rate row {row_number}: date is not a calendar month-end"
            )
        if row["incomplete"] not in ("true", "false"):
            raise TrendDataError(
                f"Bank Rate row {row_number}: incomplete must be true or false"
            )
        if source_date > month_end:
            raise TrendDataError(
                f"Bank Rate row {row_number}: source date exceeds month-end"
            )
        bank_rate[month] = BankRateMonth(
            month_end=month_end,
            rate_percent=_parse_decimal(row["bank_rate_percent"], f"{month} Bank Rate"),
            source_date=source_date,
            incomplete=row["incomplete"] == "true",
        )
    _check_month_coverage(
        "Bank Rate", [row["month_end"][:7] for row in bank_rows]
    )
    return TrendData(consumer=consumer, cpi_percent=cpi, bank_rate=bank_rate)


def percent_change(start: Decimal, end: Decimal) -> Decimal:
    """Calculate percentage change from a nonzero starting value."""
    if start == 0:
        raise TrendDataError("Cannot calculate percentage change from zero")
    return (end / start - Decimal("1")) * Decimal("100")


def _annual_summaries(data: TrendData) -> tuple[AnnualSummary, ...]:
    summaries = []
    for year in range(2019, 2026):
        december = f"{year}-12"
        current = data.consumer[december]
        previous = data.consumer.get(f"{year - 1}-12")
        cpi_values = [data.cpi_percent[f"{year}-{month:02d}"] for month in range(1, 13)]
        bank_values = [data.bank_rate[f"{year}-{month:02d}"] for month in range(1, 13)]
        summaries.append(
            AnnualSummary(
                year=year,
                total_gbp_m=current.total_gbp_m,
                card_gbp_m=current.card_gbp_m,
                other_gbp_m=current.other_gbp_m,
                total_yoy_percent=(
                    percent_change(previous.total_gbp_m, current.total_gbp_m)
                    if previous
                    else None
                ),
                card_yoy_percent=(
                    percent_change(previous.card_gbp_m, current.card_gbp_m)
                    if previous
                    else None
                ),
                other_yoy_percent=(
                    percent_change(previous.other_gbp_m, current.other_gbp_m)
                    if previous
                    else None
                ),
                card_share_percent=current.card_gbp_m / current.total_gbp_m * 100,
                other_share_percent=current.other_gbp_m / current.total_gbp_m * 100,
                reconciliation_delta_gbp_m=current.reconciliation_delta_gbp_m,
                mean_monthly_cpi_annual_rate_percent=sum(cpi_values) / Decimal(12),
                december_cpi_annual_rate_percent=data.cpi_percent[december],
                mean_month_end_bank_rate_percent=sum(
                    item.rate_percent for item in bank_values
                )
                / Decimal(12),
                december_bank_rate_percent=data.bank_rate[december].rate_percent,
                december_bank_rate_source_date=data.bank_rate[december].source_date,
                incomplete_bank_rate_months=sum(
                    item.incomplete for item in bank_values
                ),
            )
        )
    return tuple(summaries)


def _period_comparisons(data: TrendData) -> tuple[PeriodComparison, ...]:
    comparisons = []
    periods = (
        ("pandemic-year comparison", "2019-12", "2020-12"),
        ("inflation build-up comparison", "2020-12", "2022-12"),
        ("later-period comparison", "2022-12", "2025-12"),
    )
    for label, start_month, end_month in periods:
        start = data.consumer[start_month]
        end = data.consumer[end_month]
        comparisons.append(
            PeriodComparison(
                label=label,
                start_month=start_month,
                end_month=end_month,
                total_change_percent=percent_change(
                    start.total_gbp_m, end.total_gbp_m
                ),
                card_change_percent=percent_change(start.card_gbp_m, end.card_gbp_m),
                other_change_percent=percent_change(
                    start.other_gbp_m, end.other_gbp_m
                ),
                cpi_change_percentage_points=(
                    data.cpi_percent[end_month] - data.cpi_percent[start_month]
                ),
                bank_rate_change_percentage_points=(
                    data.bank_rate[end_month].rate_percent
                    - data.bank_rate[start_month].rate_percent
                ),
                end_bank_rate_incomplete=data.bank_rate[end_month].incomplete,
            )
        )
    return tuple(comparisons)


def analyze_trends(data: TrendData) -> TrendReport:
    """Calculate annual comparisons, composition, and descriptive trend context."""
    annual = _annual_summaries(data)
    comparisons = _period_comparisons(data)
    cpi_peak_month, cpi_peak = max(data.cpi_percent.items(), key=lambda item: item[1])
    bank_peak_month, bank_peak = max(
        ((month, value.rate_percent) for month, value in data.bank_rate.items()),
        key=lambda item: item[1],
    )
    pandemic, _, later = comparisons
    latest = annual[-1]
    observations = (
        (
            f"From {pandemic.start_month} to {pandemic.end_month}, reported total "
            f"consumer credit changed {pandemic.total_change_percent:.1f}%; card "
            f"credit changed {pandemic.card_change_percent:.1f}% and other credit "
            f"changed {pandemic.other_change_percent:.1f}%."
        ),
        (
            f"The CPI annual rate reached {cpi_peak:.1f}% in {cpi_peak_month}; "
            f"the highest monthly month-end Bank Rate was {bank_peak:.2f}% "
            f"in {bank_peak_month}."
        ),
        (
            f"From {later.start_month} to {later.end_month}, reported total "
            f"consumer credit changed {later.total_change_percent:.1f}%; card "
            f"credit changed {later.card_change_percent:.1f}% and other credit "
            f"changed {later.other_change_percent:.1f}%. December 2025 Bank Rate "
            f"is incomplete={str(later.end_bank_rate_incomplete).lower()}."
        ),
        (
            f"At December 2025 year-end, card credit was "
            f"{latest.card_share_percent:.1f}% and other credit was "
            f"{latest.other_share_percent:.1f}% of the reported total."
        ),
    )
    return TrendReport(
        annual=annual,
        comparisons=comparisons,
        cpi_peak_month=cpi_peak_month,
        cpi_peak_percent=cpi_peak,
        bank_rate_peak_month=bank_peak_month,
        bank_rate_peak_percent=bank_peak,
        key_observations=observations,
        interpretation_limit=(
            "These are descriptive observations and co-movements; the analysis "
            "does not estimate causal effects."
        ),
    )


def render_report(report: TrendReport) -> str:
    """Render a stable text report without creating charts or files."""
    lines = [
        "UK consumer credit, CPI annual inflation, and Bank Rate trends",
        "Year-end consumer credit balances (GBP million) and year-over-year change",
        "Year | Total | Total YoY | Card | Card YoY | Other | Other YoY | "
        "Card share | Other share",
    ]
    for row in report.annual:
        def percent(value: Decimal | None) -> str:
            return "n/a" if value is None else f"{value:.1f}%"

        lines.append(
            f"{row.year} | {row.total_gbp_m} | {percent(row.total_yoy_percent)} | "
            f"{row.card_gbp_m} | {percent(row.card_yoy_percent)} | "
            f"{row.other_gbp_m} | {percent(row.other_yoy_percent)} | "
            f"{row.card_share_percent:.1f}% | {row.other_share_percent:.1f}%"
        )
    lines.extend(
        [
            "",
            "Inflation and Bank Rate context (percent)",
            "Year | Mean monthly CPI annual rate | December CPI rate | "
            "Mean month-end Bank Rate | December Bank Rate | Incomplete rate months",
        ]
    )
    for row in report.annual:
        lines.append(
            f"{row.year} | {row.mean_monthly_cpi_annual_rate_percent:.2f} | "
            f"{row.december_cpi_annual_rate_percent:.1f} | "
            f"{row.mean_month_end_bank_rate_percent:.3f} | "
            f"{row.december_bank_rate_percent:.2f} "
            f"(source {row.december_bank_rate_source_date.isoformat()}) | "
            f"{row.incomplete_bank_rate_months}"
        )
    lines.extend(["", "Period comparisons"])
    for comparison in report.comparisons:
        lines.append(
            f"{comparison.label} ({comparison.start_month} to "
            f"{comparison.end_month}): total {comparison.total_change_percent:.1f}%, "
            f"card {comparison.card_change_percent:.1f}%, other "
            f"{comparison.other_change_percent:.1f}%; CPI annual-rate change "
            f"{comparison.cpi_change_percentage_points:+.1f} pp; Bank Rate change "
            f"{comparison.bank_rate_change_percentage_points:+.2f} pp."
        )
    lines.extend(["", "Descriptive observations"])
    lines.extend(f"- {observation}" for observation in report.key_observations)
    lines.extend(["", report.interpretation_limit])
    lines.append(
        "Bank Rate annual means are means of monthly month-end readings, not daily means."
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed-dir", type=Path, default=DEFAULT_PROCESSED_DIR)
    arguments = parser.parse_args()
    print(render_report(analyze_trends(load_trend_data(arguments.processed_dir))))


if __name__ == "__main__":
    main()
