"""Feed bad data to dbt and confirm the matching test catches it."""

import pytest
from conftest import failed_tests


def unknown_customer(orders):
    orders[0]["customer_id"] = "CUST-9999"


def unknown_status(orders):
    orders[0]["status"] = "refunded"


def duplicate_order_line(orders):
    orders[0]["items"].append(orders[0]["items"][0])


@pytest.mark.parametrize(
    ("break_orders", "expected_failure"),
    [
        (unknown_customer, "relationships_stg_orders_customer_id"),
        (unknown_status, "accepted_values_stg_orders_order_status"),
        (duplicate_order_line, "assert_stg_orders_unique_order_lines"),
    ],
)
def test_bad_orders_fail_dbt_and_keep_previous_report(pipeline, break_orders, expected_failure):
    report_before = pipeline.report()
    pipeline.edit_orders(break_orders)
    pipeline.load()

    result = pipeline.dbt("build")

    assert result.returncode != 0
    failures = failed_tests(result)
    assert len(failures) == 1 and failures.pop().startswith(expected_failure)
    assert pipeline.report() == report_before


def test_duplicate_report_row_fails_dbt(pipeline):
    pipeline.execute(
        "INSERT INTO analytics.fct_sales_performance SELECT * FROM analytics.fct_sales_performance LIMIT 1"
    )

    assert failed_tests(pipeline.dbt("test")) == {"assert_fct_sales_performance_unique_grain"}
