# UK Consumer Credit and Household Financial Pressure Analysis

## Project Overview

A descriptive analysis of UK consumer credit balances, CPI annual inflation and the Bank of England Bank Rate from January 2019 to December 2025. It compares aggregate credit trends with inflation and policy-rate movements; it does not estimate causal effects or individual household financial pressure.

### Live Interactive Dashboard

[Open UK Consumer Credit Dashboard](https://uk-consumer-credit-analysis-tbycnnktkyagasdgfketxo.streamlit.app/)

![Full dashboard with headline indicators and visualisations for consumer credit balances, annual growth, credit composition, CPI inflation, and Bank Rate](assets/consumer-credit-dashboard.png)

### Business Questions

- How did total consumer credit change from 2019 to 2025?
- Did credit card and other consumer credit follow different trends?
- How did consumer credit composition change?
- How did CPI annual inflation and Bank Rate move during the same period?
- What financial-services considerations are supported by these observations, and what cannot be concluded?

## Data Sources

| Provider | Series | Description |
|---|---|---|
| Bank of England | `LPMBI2O` | Seasonally adjusted total consumer credit to individuals, excluding the Student Loans Company |
| Bank of England | `LPMVZRJ` | Seasonally adjusted net credit card lending outstanding |
| Bank of England | `LPMB4TS` | Seasonally adjusted consumer credit excluding credit cards and the Student Loans Company |
| Bank of England | `IUDBEDR` | Official Bank Rate |
| Office for National Statistics | CDID `D7G7`, dataset `MM23` | CPI annual rate, all items, 2015=100 |

## Analysis Period

The analysis covers **January 2019 to December 2025**. Each consumer-credit series and the monthly CPI series contains 84 observations. Bank Rate is sourced daily and represented as a monthly month-end observation.

## Data Cleaning and Validation

The original source files are retained in `data/raw/`. The cleaning pipeline:

- Selects and aligns the 84 monthly observations for each consumer-credit series.
- Separates ONS metadata from observations and retains only monthly CPI annual-rate values in the project period.
- Converts daily Bank Rate to the last available observation on or before each month-end.
- Flags December 2025 Bank Rate as incomplete because its source ends on **12 December 2025**.
- Validates missing values, duplicate dates, coverage and consumer-credit reconciliation.

Total consumer credit is compared with credit card plus other consumer credit using a £1 million tolerance. Across the 84 months, 65 reconcile exactly and 19 differ by exactly £1 million. Reported values are preserved; they are not adjusted to force a match.

## Key Findings and Limitations

### Key Findings at a Glance

- Total consumer credit reached **£247.824 billion** in December 2025, **10.5%** above December 2019.
- Total consumer credit fell **9.9%** in 2020, with credit card balances falling **19.4%**.
- From December 2022 to December 2025, credit card balances increased **23.9%**, compared with **18.0%** for other consumer credit.

Total consumer credit fell **9.9%** from December 2019 to December 2020, then declined again in 2021 before rising in each year from 2022 through 2025. By December 2025, it reached **£247.824 billion**, **10.5%** above December 2019.

The 2020 credit-card decline was **19.4%**, compared with **5.3%** for other consumer credit. From December 2022 to December 2025, total credit rose **19.8%**; credit card balances rose **23.9%**, and other consumer credit rose **18.0%**. Card credit represented 32.2% of reported total in 2019, 28.8% in 2020 and 31.6% in 2025.

CPI annual inflation peaked at **11.1%** in October 2022. The highest monthly month-end Bank Rate was **5.25%** in August 2023. These are observed trends and timing relationships; they do not establish that inflation, interest rates or the pandemic caused borrowing changes.

The balances are aggregate and nominal; they do not describe individual borrowers or measure arrears, defaults, retail lending rates or affordability. CPI is an annual inflation rate, not a price index. The December 2025 Bank Rate is incomplete, and a 2019 year-over-year credit change cannot be calculated because 2018 is outside the data period.

## Dashboard Features

The responsive Streamlit dashboard presents four visualisations:

1. Monthly total, credit card and other consumer credit balances.
2. Annual consumer-credit growth by series.
3. Credit card and other consumer credit shares of reported total.
4. Monthly CPI annual inflation and month-end Bank Rate trends.

Headline indicators show December 2025 total consumer credit, change since December 2019, December 2025 CPI annual inflation and the latest available Bank Rate. The dashboard clearly marks the December 2025 Bank Rate as incomplete. All relationships are presented descriptively, not causally.

## Project Structure

```text
data/
├── raw/                 # Original Bank of England and ONS CSV files
└── processed/           # Validated monthly consumer credit, CPI and Bank Rate
docs/
├── data_cleaning_methodology.md
└── findings_and_recommendations.md
src/
├── data_cleaning.py
├── trend_analysis.py
└── dashboard.py
tests/
├── test_data_cleaning.py
└── test_trend_analysis.py
requirements.txt
README.md
```

## Run Locally

From the project directory, create a virtual environment and install dependencies:

```bash
cd uk-consumer-credit-analysis
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Launch the dashboard locally:

```bash
PYTHONPATH=. .venv/bin/streamlit run src/dashboard.py \
  --server.address=127.0.0.1 --server.port=8501
```

Run the automated tests with:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Documentation

- [Data cleaning and validation methodology](docs/data_cleaning_methodology.md)
- [Findings and recommendations](docs/findings_and_recommendations.md)
