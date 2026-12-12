"""Responsive Streamlit dashboard for the validated monthly trend analysis."""

from __future__ import annotations

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data_cleaning import PROJECT_MONTHS
from src.trend_analysis import (
    TrendDataError,
    analyze_trends,
    load_trend_data,
    percent_change,
)


PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
TOTAL_CREDIT_COLOR = "#17365D"
CARD_CREDIT_COLOR = "#16865D"
OTHER_CREDIT_COLOR = "#148A98"
TURQUOISE_COLOR = "#6BCBC4"

st.set_page_config(
    page_title="UK Consumer Credit Trends",
    page_icon="📊",
    layout="wide",
)

st.title("UK Consumer Credit, Inflation and Bank Rate")
st.caption(
    "January 2019–December 2025 · Aggregate nominal consumer credit balances · "
    "ONS CPI annual inflation rate · Bank of England policy rate"
)

try:
    trend_data = load_trend_data(PROCESSED_DIR)
except (FileNotFoundError, TrendDataError) as error:
    st.error(f"Unable to load the validated processed datasets: {error}")
    st.stop()

report = analyze_trends(trend_data)
latest_month = PROJECT_MONTHS[-1]
latest_credit = trend_data.consumer[latest_month]
credit_change_since_2019 = percent_change(
    trend_data.consumer["2019-12"].total_gbp_m,
    latest_credit.total_gbp_m,
)
latest_bank_rate = trend_data.bank_rate[latest_month]

indicator_columns = st.columns(4, gap="medium")
indicator_columns[0].metric(
    "Total consumer credit · Dec 2025",
    f"£{latest_credit.total_gbp_m / 1000:.3f}bn",
)
indicator_columns[1].metric(
    "Change since Dec 2019",
    f"{credit_change_since_2019:+.1f}%",
)
indicator_columns[2].metric(
    "CPI annual rate · Dec 2025",
    f"{trend_data.cpi_percent[latest_month]:.1f}%",
)
indicator_columns[3].metric(
    "Bank Rate · 12 Dec 2025",
    f"{latest_bank_rate.rate_percent:.2f}%",
    help="Incomplete month: the source ends on 12 December 2025.",
)

st.warning(
    "December 2025 Bank Rate is incomplete: 4.00% is the last available "
    "observation, dated 12 December 2025, not a confirmed 31 December value."
)

st.subheader("Key findings")
for finding in report.key_observations:
    st.markdown(f"- {finding}")
st.caption(
    "These are descriptive aggregate movements. The data do not establish "
    "that inflation, Bank Rate or the pandemic caused borrowing changes."
)

credit_rows = []
composition_rows = []
for month in PROJECT_MONTHS:
    value = trend_data.consumer[month]
    timestamp = pd.to_datetime(f"{month}-01")
    credit_rows.extend(
        (
            {
                "month": timestamp,
                "series": "Total consumer credit",
                "balance_gbp_bn": float(value.total_gbp_m / 1000),
            },
            {
                "month": timestamp,
                "series": "Credit card",
                "balance_gbp_bn": float(value.card_gbp_m / 1000),
            },
            {
                "month": timestamp,
                "series": "Other consumer credit",
                "balance_gbp_bn": float(value.other_gbp_m / 1000),
            },
        )
    )
    composition_rows.extend(
        (
            {
                "month": timestamp,
                "series": "Credit card",
                "share_percent": float(value.card_gbp_m / value.total_gbp_m * 100),
            },
            {
                "month": timestamp,
                "series": "Other consumer credit",
                "share_percent": float(value.other_gbp_m / value.total_gbp_m * 100),
            },
        )
    )

credit_frame = pd.DataFrame(credit_rows)
composition_frame = pd.DataFrame(composition_rows)
annual_frame = pd.DataFrame(
    [
        {
            "year": str(summary.year),
            "series": series_name,
            "growth_percent": float(growth),
        }
        for summary in report.annual
        if summary.total_yoy_percent is not None
        for series_name, growth in (
            ("Total consumer credit", summary.total_yoy_percent),
            ("Credit card", summary.card_yoy_percent),
            ("Other consumer credit", summary.other_yoy_percent),
        )
    ]
)
macro_frame = pd.DataFrame(
    [
        {
            "month": pd.to_datetime(f"{month}-01"),
            "cpi_annual_rate_percent": float(trend_data.cpi_percent[month]),
            "bank_rate_percent": float(trend_data.bank_rate[month].rate_percent),
            "bank_rate_incomplete": trend_data.bank_rate[month].incomplete,
            "bank_rate_source_date": trend_data.bank_rate[month].source_date.isoformat(),
        }
        for month in PROJECT_MONTHS
    ]
)

left_column, right_column = st.columns(2, gap="large")

with left_column:
    st.subheader("Consumer credit balances over time")
    credit_chart = (
        alt.Chart(credit_frame)
        .mark_line(strokeWidth=2.5)
        .encode(
            x=alt.X("month:T", title="Month"),
            y=alt.Y("balance_gbp_bn:Q", title="Balance (£ billions)"),
            color=alt.Color(
                "series:N",
                title="Series",
                scale=alt.Scale(
                    domain=[
                        "Total consumer credit",
                        "Credit card",
                        "Other consumer credit",
                    ],
                    range=[
                        TOTAL_CREDIT_COLOR,
                        CARD_CREDIT_COLOR,
                        OTHER_CREDIT_COLOR,
                    ],
                ),
                legend=alt.Legend(orient="top", direction="horizontal"),
            ),
            tooltip=[
                alt.Tooltip("month:T", title="Month", format="%b %Y"),
                alt.Tooltip("series:N", title="Series"),
                alt.Tooltip("balance_gbp_bn:Q", title="£bn", format=".3f"),
            ],
        )
        .properties(height=320)
    )
    st.altair_chart(credit_chart, width="stretch")

with right_column:
    st.subheader("Annual consumer credit growth")
    growth_chart = (
        alt.Chart(annual_frame)
        .mark_bar()
        .encode(
            x=alt.X("year:O", title="Year", axis=alt.Axis(labelAngle=0)),
            xOffset="series:N",
            y=alt.Y(
                "growth_percent:Q",
                title="Change from previous December (%)",
                scale=alt.Scale(zero=True),
            ),
            color=alt.Color(
                "series:N",
                title="Series",
                scale=alt.Scale(
                    domain=[
                        "Total consumer credit",
                        "Credit card",
                        "Other consumer credit",
                    ],
                    range=[
                        TOTAL_CREDIT_COLOR,
                        CARD_CREDIT_COLOR,
                        OTHER_CREDIT_COLOR,
                    ],
                ),
                legend=alt.Legend(orient="top", direction="horizontal"),
            ),
            tooltip=[
                alt.Tooltip("year:O", title="Year"),
                alt.Tooltip("series:N", title="Series"),
                alt.Tooltip("growth_percent:Q", title="YoY change", format="+.1f"),
            ],
        )
        .properties(height=320)
    )
    st.altair_chart(growth_chart, width="stretch")
    st.caption("2019 is omitted because 2018 year-end observations are unavailable.")

left_column, right_column = st.columns(2, gap="large")

with left_column:
    st.subheader("Credit card versus other credit composition")
    composition_chart = (
        alt.Chart(composition_frame)
        .mark_line(strokeWidth=2.5)
        .encode(
            x=alt.X("month:T", title="Month"),
            y=alt.Y(
                "share_percent:Q",
                title="Share of reported total (%)",
                scale=alt.Scale(zero=False),
            ),
            color=alt.Color(
                "series:N",
                title="Component",
                scale=alt.Scale(
                    domain=["Credit card", "Other consumer credit"],
                    range=[CARD_CREDIT_COLOR, OTHER_CREDIT_COLOR],
                ),
                legend=alt.Legend(orient="top", direction="horizontal"),
            ),
            tooltip=[
                alt.Tooltip("month:T", title="Month", format="%b %Y"),
                alt.Tooltip("series:N", title="Component"),
                alt.Tooltip("share_percent:Q", title="Share", format=".1f"),
            ],
        )
        .properties(height=320)
    )
    st.altair_chart(composition_chart, width="stretch")
    st.caption(
        "Shares use each reported component divided by reported total; "
        "rounding means the shares may not sum to exactly 100%."
    )

with right_column:
    st.subheader("Inflation and Bank Rate trends")
    month_axis_hidden = alt.Axis(labels=False, ticks=False, title=None)
    cpi_panel = (
        alt.Chart(macro_frame)
        .mark_line(color=OTHER_CREDIT_COLOR, strokeWidth=2.5)
        .encode(
            x=alt.X("month:T", title=None, axis=month_axis_hidden),
            y=alt.Y(
                "cpi_annual_rate_percent:Q",
                title="CPI annual rate (%)",
                scale=alt.Scale(zero=False),
            ),
            tooltip=[
                alt.Tooltip("month:T", title="Month", format="%b %Y"),
                alt.Tooltip("cpi_annual_rate_percent:Q", title="CPI rate", format=".1f"),
            ],
        )
        .properties(height=155)
    )
    bank_line = (
        alt.Chart(macro_frame)
        .mark_line(color=TOTAL_CREDIT_COLOR, strokeWidth=2.5)
        .encode(
            x=alt.X("month:T", title="Month"),
            y=alt.Y(
                "bank_rate_percent:Q",
                title="Month-end Bank Rate (%)",
                scale=alt.Scale(zero=False),
            ),
            tooltip=[
                alt.Tooltip("month:T", title="Month", format="%b %Y"),
                alt.Tooltip("bank_rate_percent:Q", title="Bank Rate", format=".2f"),
                alt.Tooltip("bank_rate_source_date:N", title="Source date"),
                alt.Tooltip("bank_rate_incomplete:N", title="Incomplete month"),
            ],
        )
    )
    incomplete_marker = (
        alt.Chart(macro_frame)
        .transform_filter(alt.datum.bank_rate_incomplete)
        .mark_point(
            fill=TURQUOISE_COLOR,
            stroke=TOTAL_CREDIT_COLOR,
            strokeWidth=2,
            shape="triangle",
            filled=True,
            size=110,
        )
        .encode(
            x="month:T",
            y="bank_rate_percent:Q",
            tooltip=[
                alt.Tooltip("month:T", title="Month", format="%b %Y"),
                alt.Tooltip("bank_rate_percent:Q", title="Bank Rate", format=".2f"),
                alt.Tooltip("bank_rate_source_date:N", title="Source date"),
                alt.Tooltip("bank_rate_incomplete:N", title="Incomplete month"),
            ],
        )
    )
    macro_chart = (
        alt.vconcat(cpi_panel, bank_line + incomplete_marker, spacing=8)
        .resolve_scale(x="shared")
        .properties(
            title="Monthly CPI annual rate and month-end Bank Rate",
        )
    )
    st.altair_chart(macro_chart, width="stretch")
    st.caption(
        "CPI annual rate is teal; month-end Bank Rate is navy. The turquoise "
        "marker denotes incomplete December 2025. Bank Rate is the last "
        "available observation on or before month-end."
    )

st.divider()
st.caption(
    "Methodological limitations: consumer credit values are aggregate and "
    "nominal; CPI is an annual rate, not an index; Bank Rate is not a retail "
    "borrowing rate. Differences of up to £1 million between total credit and "
    "its components are retained. The displayed relationships are descriptive, "
    "not causal."
)
st.caption(
    "Sources: Bank of England series LPMBI2O, LPMVZRJ, LPMB4TS and IUDBEDR; "
    "ONS CPI series D7G7."
)
