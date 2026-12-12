"""Load, validate, and clean the project's official source datasets."""

from __future__ import annotations

import argparse
import csv
import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable, Mapping


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_MONTHS = tuple(
    f"{year:04d}-{month:02d}"
    for year in range(2019, 2026)
    for month in range(1, 13)
)
BOE_SERIES_FILES = {
    "total": ("consumer_credit_outstanding_csv.csv", "LPMBI2O"),
    "card": ("credit_card_outstanding.csv", "LPMVZRJ"),
    "other": ("other_consumer_credit_corrected.csv", "LPMB4TS"),
    "bank_rate": ("bank_of_england_base_rate.csv", "IUDBEDR"),
}
ONS_CPI_FILE = "uk_cpi_annual_inflation_corrected.csv"
RECONCILIATION_TOLERANCE = Decimal("1")


class DataValidationError(ValueError):
    """Raised when a source dataset fails a required validation."""


@dataclass(frozen=True)
class Observation:
    date: date
    value: Decimal
    value_text: str


@dataclass(frozen=True)
class BoESeries:
    code: str
    description: str
    observations: tuple[Observation, ...]


@dataclass(frozen=True)
class CpiObservation:
    period: str
    frequency: str
    month: str | None
    value: Decimal
    value_text: str


@dataclass(frozen=True)
class ONSCpi:
    metadata: Mapping[str, str]
    observations: tuple[CpiObservation, ...]


@dataclass(frozen=True)
class MonthlyBankRate:
    month_end: date
    observation: Observation
    incomplete: bool


def _decimal(value_text: str, context: str) -> Decimal:
    if not value_text.strip():
        raise DataValidationError(f"Missing numeric value: {context}")
    try:
        value = Decimal(value_text.strip())
    except InvalidOperation as error:
        raise DataValidationError(
            f"Invalid numeric value {value_text!r}: {context}"
        ) from error
    if not value.is_finite():
        raise DataValidationError(f"Non-finite numeric value: {context}")
    return value


def read_boe_series(path: Path, expected_code: str) -> BoESeries:
    """Read a two-column Bank of England CSV and validate its observations."""
    with path.open(newline="", encoding="utf-8-sig") as source:
        rows = list(csv.reader(source))
    if not rows or len(rows[0]) != 2:
        raise DataValidationError(f"{path.name}: expected a two-column header")

    description = rows[0][1].strip()
    code_match = re.search(r"([A-Z][A-Z0-9]{4,})\s*$", description)
    if code_match is None:
        raise DataValidationError(f"{path.name}: series code not found in header")
    code = code_match.group(1)
    if code != expected_code:
        raise DataValidationError(
            f"{path.name}: expected series {expected_code}, found {code}"
        )

    observations = []
    seen_dates = set()
    for line_number, row in enumerate(rows[1:], start=2):
        if not row or all(not cell.strip() for cell in row):
            continue
        if len(row) != 2:
            raise DataValidationError(
                f"{path.name}:{line_number}: expected two columns"
            )
        date_text, value_text = (cell.strip() for cell in row)
        if not date_text:
            raise DataValidationError(f"{path.name}:{line_number}: missing date")
        try:
            observation_date = datetime.strptime(date_text, "%d-%b-%y").date()
        except ValueError as error:
            raise DataValidationError(
                f"{path.name}:{line_number}: invalid date {date_text!r}"
            ) from error
        if observation_date in seen_dates:
            raise DataValidationError(
                f"{path.name}:{line_number}: duplicate date {observation_date}"
            )
        seen_dates.add(observation_date)
        observations.append(
            Observation(
                date=observation_date,
                value=_decimal(value_text, f"{path.name}:{line_number}"),
                value_text=value_text,
            )
        )

    if not observations:
        raise DataValidationError(f"{path.name}: no data observations")
    observations.sort(key=lambda observation: observation.date)
    return BoESeries(code, description, tuple(observations))


_ONS_PERIOD = re.compile(
    r"^(?P<year>\d{4})(?: "
    r"(?P<period>Q[1-4]|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)"
    r")?$"
)
_MONTH_NUMBERS = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}


def read_ons_cpi(path: Path) -> ONSCpi:
    """Read ONS key/value metadata and annual, quarterly, and monthly records."""
    with path.open(newline="", encoding="utf-8-sig") as source:
        rows = list(csv.reader(source))

    metadata: dict[str, str] = {}
    observations = []
    seen_periods = set()
    for line_number, row in enumerate(rows, start=1):
        if not row or all(not cell.strip() for cell in row):
            continue
        if len(row) != 2:
            raise DataValidationError(
                f"{path.name}:{line_number}: expected two columns"
            )
        label, value_text = (cell.strip() for cell in row)
        match = _ONS_PERIOD.fullmatch(label)
        if match is None:
            if label in metadata:
                raise DataValidationError(
                    f"{path.name}:{line_number}: duplicate metadata key {label!r}"
                )
            metadata[label] = value_text
            continue
        if label in seen_periods:
            raise DataValidationError(
                f"{path.name}:{line_number}: duplicate period {label!r}"
            )
        seen_periods.add(label)
        year = int(match.group("year"))
        period = match.group("period")
        if period is None:
            frequency, month = "annual", None
        elif period.startswith("Q"):
            frequency, month = "quarterly", None
        else:
            frequency = "monthly"
            month = f"{year:04d}-{_MONTH_NUMBERS[period]:02d}"
        observations.append(
            CpiObservation(
                period=label,
                frequency=frequency,
                month=month,
                value=_decimal(value_text, f"{path.name}:{line_number}"),
                value_text=value_text,
            )
        )

    if not observations:
        raise DataValidationError(f"{path.name}: no data observations")
    return ONSCpi(metadata, tuple(observations))


def select_monthly_observations(
    observations: Iterable[Observation],
    expected_months: Iterable[str] = PROJECT_MONTHS,
    dataset_name: str = "dataset",
) -> dict[str, Observation]:
    """Select one observation for each requested calendar month."""
    expected = set(expected_months)
    selected: dict[str, Observation] = {}
    for observation in observations:
        month = observation.date.strftime("%Y-%m")
        if month not in expected:
            continue
        if month in selected:
            raise DataValidationError(
                f"{dataset_name}: duplicate observation for {month}"
            )
        selected[month] = observation
    missing = sorted(expected - selected.keys())
    if missing:
        raise DataValidationError(
            f"{dataset_name}: missing observations for {', '.join(missing)}"
        )
    return selected


def select_monthly_cpi(
    cpi: ONSCpi,
    expected_months: Iterable[str] = PROJECT_MONTHS,
) -> dict[str, CpiObservation]:
    """Select and validate monthly CPI observations for the project period."""
    expected = set(expected_months)
    selected: dict[str, CpiObservation] = {}
    for observation in cpi.observations:
        if observation.frequency != "monthly" or observation.month not in expected:
            continue
        month = observation.month
        if month in selected:
            raise DataValidationError(f"ONS CPI: duplicate monthly value for {month}")
        selected[month] = observation
    missing = sorted(expected - selected.keys())
    if missing:
        raise DataValidationError(
            f"ONS CPI: missing monthly observations for {', '.join(missing)}"
        )
    return selected


def reconcile_consumer_credit(
    total: Mapping[str, Observation],
    card: Mapping[str, Observation],
    other: Mapping[str, Observation],
    tolerance: Decimal = RECONCILIATION_TOLERANCE,
) -> dict[str, Decimal]:
    """Return total minus components, rejecting differences above tolerance."""
    month_sets = (set(total), set(card), set(other))
    if (
        not month_sets[0]
        or month_sets[0] != month_sets[1]
        or month_sets[0] != month_sets[2]
    ):
        raise DataValidationError(
            "Consumer-credit series do not have matching monthly coverage"
        )
    deltas = {}
    for month in sorted(month_sets[0]):
        delta = total[month].value - card[month].value - other[month].value
        if abs(delta) > tolerance:
            raise DataValidationError(
                f"Consumer-credit reconciliation exceeds tolerance for {month}: "
                f"{delta} GBP million"
            )
        deltas[month] = delta
    return deltas


def monthly_bank_rates(
    observations: Iterable[Observation],
    expected_months: Iterable[str] = PROJECT_MONTHS,
) -> dict[str, MonthlyBankRate]:
    """Use the last daily rate on/before each month-end and flag partial months."""
    daily = sorted(observations, key=lambda observation: observation.date)
    if not daily:
        raise DataValidationError("Bank Rate: no daily observations")
    source_end = daily[-1].date
    result = {}
    for month in expected_months:
        year, month_number = (int(part) for part in month.split("-"))
        month_end = date(year, month_number, monthrange(year, month_number)[1])
        available = [
            observation for observation in daily if observation.date <= month_end
        ]
        if not available:
            raise DataValidationError(
                f"Bank Rate: no observation on or before {month_end}"
            )
        selected = available[-1]
        result[month] = MonthlyBankRate(
            month_end=month_end,
            observation=selected,
            incomplete=source_end < month_end,
        )
    return result


def _write_csv(
    path: Path, fieldnames: list[str], rows: Iterable[Mapping[str, str]]
) -> None:
    with path.open("w", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(destination, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def clean_project_data(raw_dir: Path, processed_dir: Path) -> dict[str, int]:
    """Validate all project inputs and write the three cleaned monthly datasets."""
    series = {}
    for key in ("total", "card", "other", "bank_rate"):
        filename, code = BOE_SERIES_FILES[key]
        series[key] = read_boe_series(raw_dir / filename, code)

    consumer = {
        key: select_monthly_observations(
            series[key].observations, dataset_name=series[key].code
        )
        for key in ("total", "card", "other")
    }
    deltas = reconcile_consumer_credit(
        consumer["total"], consumer["card"], consumer["other"]
    )

    cpi = read_ons_cpi(raw_dir / ONS_CPI_FILE)
    if cpi.metadata.get("CDID") != "D7G7" or cpi.metadata.get("Unit") != "%":
        raise DataValidationError("ONS CPI: expected CDID D7G7 with unit '%'")
    monthly_cpi = select_monthly_cpi(cpi)
    monthly_rate = monthly_bank_rates(series["bank_rate"].observations)

    processed_dir.mkdir(parents=True, exist_ok=True)
    consumer_rows = (
        {
            "month": month,
            "total_consumer_credit_gbp_m": consumer["total"][month].value_text,
            "credit_card_gbp_m": consumer["card"][month].value_text,
            "other_consumer_credit_gbp_m": consumer["other"][month].value_text,
            "reconciliation_delta_gbp_m": format(deltas[month], "f"),
        }
        for month in PROJECT_MONTHS
    )
    _write_csv(
        processed_dir / "consumer_credit_monthly.csv",
        [
            "month",
            "total_consumer_credit_gbp_m",
            "credit_card_gbp_m",
            "other_consumer_credit_gbp_m",
            "reconciliation_delta_gbp_m",
        ],
        consumer_rows,
    )
    _write_csv(
        processed_dir / "cpi_annual_inflation_monthly.csv",
        ["month", "cpi_annual_inflation_percent"],
        (
            {
                "month": month,
                "cpi_annual_inflation_percent": monthly_cpi[month].value_text,
            }
            for month in PROJECT_MONTHS
        ),
    )
    _write_csv(
        processed_dir / "bank_rate_monthly.csv",
        ["month_end", "bank_rate_percent", "source_observation_date", "incomplete"],
        (
            {
                "month_end": monthly_rate[month].month_end.isoformat(),
                "bank_rate_percent": monthly_rate[month].observation.value_text,
                "source_observation_date": monthly_rate[
                    month
                ].observation.date.isoformat(),
                "incomplete": str(monthly_rate[month].incomplete).lower(),
            }
            for month in PROJECT_MONTHS
        ),
    )
    return {
        "consumer_credit_months": len(consumer["total"]),
        "cpi_months": len(monthly_cpi),
        "bank_rate_months": len(monthly_rate),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=PROJECT_ROOT / "data" / "raw")
    parser.add_argument(
        "--processed-dir", type=Path, default=PROJECT_ROOT / "data" / "processed"
    )
    arguments = parser.parse_args()
    counts = clean_project_data(arguments.raw_dir, arguments.processed_dir)
    print(
        "Wrote validated monthly datasets: "
        + ", ".join(f"{name}={count}" for name, count in counts.items())
    )


if __name__ == "__main__":
    main()
