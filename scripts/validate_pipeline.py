"""Validate local e-commerce ELT outputs and detect raw-to-curated drift."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import duckdb

from init_duckdb import DEFAULT_DATABASE_PATH


@dataclass(frozen=True)
class CheckResult:
    name: str
    actual: object
    expected: str
    passed: bool


def scalar(connection: duckdb.DuckDBPyConnection, query: str) -> object:
    return connection.execute(query).fetchone()[0]


def money(value: object) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def validate(database_path: Path) -> list[CheckResult]:
    """Run completeness, quality, and business-logic reconciliation checks."""
    if not database_path.is_file():
        raise FileNotFoundError(f"DuckDB database not found: {database_path}")

    with duckdb.connect(str(database_path), read_only=True) as connection:
        raw_customers = scalar(connection, "SELECT count(*) FROM raw.RAW_CUSTOMERS")
        raw_orders = scalar(connection, "SELECT count(*) FROM raw.RAW_ORDERS")
        fact_rows = scalar(connection, "SELECT count(*) FROM analytics.fct_sales_performance")
        null_customer_ids = scalar(
            connection,
            "SELECT count(*) FROM raw.RAW_CUSTOMERS WHERE customer_id IS NULL OR trim(customer_id) = ''",
        )
        null_order_keys = scalar(
            connection,
            "SELECT count(*) FROM raw.RAW_ORDERS WHERE order_id IS NULL OR customer_id IS NULL",
        )
        invalid_fact_metrics = scalar(
            connection,
            """
            SELECT count(*)
            FROM analytics.fct_sales_performance
            WHERE order_date IS NULL
               OR total_revenue IS NULL
               OR total_revenue < 0
               OR total_orders <= 0
               OR average_order_value < 0
            """,
        )
        date_coverage_gaps = scalar(
            connection,
            """
            WITH expected_dates AS (
                SELECT DISTINCT cast(order_timestamp AS date) AS order_date
                FROM raw.RAW_ORDERS
                WHERE status = 'completed'
            ), fact_dates AS (
                SELECT DISTINCT order_date
                FROM analytics.fct_sales_performance
            )
            SELECT count(*)
            FROM expected_dates
            LEFT JOIN fact_dates USING (order_date)
            WHERE fact_dates.order_date IS NULL
            """,
        )
        item_total_drift = scalar(
            connection,
            """
            WITH order_lines AS (
                SELECT order_id, sum(line_total) AS line_total
                FROM staging.stg_orders
                GROUP BY order_id
            )
            SELECT count(*)
            FROM raw.RAW_ORDERS AS raw_orders
            LEFT JOIN order_lines USING (order_id)
            WHERE order_lines.line_total IS NULL
               OR abs(cast(raw_orders.order_total AS decimal(18, 2)) - order_lines.line_total) > 0.01
            """,
        )
        # Expected values come from raw data, not staging, so rows lost in dbt are detected.
        expected_completed_orders = scalar(
            connection,
            "SELECT count(*) FROM raw.RAW_ORDERS WHERE status = 'completed'",
        )
        actual_completed_orders = scalar(
            connection,
            "SELECT coalesce(sum(total_orders), 0) FROM analytics.fct_sales_performance",
        )
        expected_revenue = scalar(
            connection,
            """
            SELECT coalesce(sum(cast(order_total AS decimal(18, 2))), 0)
            FROM raw.RAW_ORDERS
            WHERE status = 'completed'
            """,
        )
        actual_revenue = scalar(
            connection,
            "SELECT coalesce(sum(total_revenue), 0) FROM analytics.fct_sales_performance",
        )

    expected_revenue = money(expected_revenue)
    actual_revenue = money(actual_revenue)

    def equals(name: str, actual: object, expected: object, unit: str = "") -> CheckResult:
        return CheckResult(name, actual, f"{expected} {unit}".strip(), actual == expected)

    checks = [
        equals("raw customer count", raw_customers, 50),
        equals("raw order count", raw_orders, 100),
        CheckResult("fact table has rows", fact_rows, "> 0", fact_rows > 0),
        equals("raw customer IDs are populated", null_customer_ids, 0, "missing"),
        equals("raw order keys are populated", null_order_keys, 0, "missing"),
        equals("fact metrics are valid", invalid_fact_metrics, 0, "invalid"),
        equals("completed-order date coverage", date_coverage_gaps, 0, "missing dates"),
        equals("order item totals match raw order totals", item_total_drift, 0, "mismatches"),
        equals("completed order count reconciliation", actual_completed_orders, expected_completed_orders),
        equals("completed revenue reconciliation", actual_revenue, expected_revenue),
    ]

    for check in checks:
        status = "PASS" if check.passed else "FAIL"
        print(f"{status}: {check.name}: {check.actual} (expected {check.expected})")
    failures = [check for check in checks if not check.passed]
    if failures:
        details = "; ".join(f"{check.name}={check.actual} (expected {check.expected})" for check in failures)
        raise AssertionError(f"Pipeline validation failed: {details}")
    return checks


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database-path",
        type=Path,
        default=DEFAULT_DATABASE_PATH,
        help="Path to the DuckDB database file (default: %(default)s)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_arguments()
    validate(arguments.database_path.resolve())
