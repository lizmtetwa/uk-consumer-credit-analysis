# Data cleaning and validation methodology

## Scope and source series

The cleaning pipeline uses the five original CSV files in `data/raw/` and
produces monthly observations for January 2019 through December 2025.
Raw files are inputs only; the pipeline never writes to them.

| Dataset | Source series | Definition | Unit and source frequency |
|---|---|---|---|
| Total consumer credit | Bank of England `LPMBI2O` | Seasonally adjusted sterling consumer credit lending to individuals, excluding the Student Loans Company | Sterling millions; monthly |
| Credit card borrowing | Bank of England `LPMVZRJ` | Seasonally adjusted net credit card lending outstanding | Sterling millions; monthly |
| Other consumer credit | Bank of England `LPMB4TS` | Seasonally adjusted consumer credit lending excluding credit cards and the Student Loans Company | Sterling millions; monthly |
| CPI annual inflation | ONS CDID `D7G7`, source dataset `MM23` | CPI annual rate, all items, 2015=100 | Percent; the source file contains annual, quarterly, and monthly observations |
| Official Bank Rate | Bank of England `IUDBEDR` | Official Bank Rate | Percent; daily observations on business days |

The three Bank of England consumer-credit files report amounts in integer
millions of pounds. The CPI series is an annual inflation rate, not the CPI
index level.

## Cleaning rules

- Parse the Bank of England date/value columns, verify each series code against
  the expected code above, and retain the original reported numeric text.
- Select exactly one observation for each of the 84 project months from each
  consumer-credit series. Align the series by calendar month.
- Parse the ONS file's metadata separately from observations. Its metadata rows
  are `Title`, `CDID`, `Source dataset ID`, `PreUnit`, `Unit`, `Release date`,
  `Next release`, and `Important notes`. Keep only monthly CPI observations
  from 2019-01 through 2025-12; do not treat annual or quarterly values as
  monthly data.
- For each project month, select the last Bank Rate observation dated on or
  before that calendar month's end. The output retains the selected source
  observation date. The December 2025 value uses the 12 December observation
  and is marked incomplete because the source ends before 31 December 2025.
- Calculate the consumer-credit reconciliation difference as
  `total - credit card - other`, in sterling millions. Differences with an
  absolute value up to £1 million are accepted; larger differences fail
  validation. Reported source values are never adjusted to force a match.
- Reject missing observation values, duplicate dates/periods, unexpected
  series codes, and incomplete project-month coverage.

## Processed outputs

- `data/processed/consumer_credit_monthly.csv`: 84 aligned months, the three
  reported balances, and the unadjusted reconciliation difference. Amounts
  are in sterling millions.
- `data/processed/cpi_annual_inflation_monthly.csv`: 84 months and annual CPI
  inflation rates in percent.
- `data/processed/bank_rate_monthly.csv`: 84 month-end dates, selected Bank
  Rate values in percent, source observation dates, and a Boolean `incomplete`
  flag.

## Validation and limitations

All three consumer-credit series have 84 observations with no missing values
or duplicate dates. Across the 84 aligned months, 65 months reconcile exactly;
the other 19 differ by exactly £1 million in either direction. A £1 million
tolerance is used because the source balances are reported in rounded millions.
The output preserves each reported amount and includes the difference for
review.

The ONS source includes annual and quarterly records alongside monthly records.
The cleaned CPI output intentionally contains only the 84 monthly records in
the project window. The Bank Rate source has daily business-day observations,
not a continuous calendar-day series. Monthly Bank Rate values are end-of-month
observations, not monthly averages. In particular, December 2025 is partial:
the last available source observation is 12 December, so its value is not
confirmed at 31 December.
