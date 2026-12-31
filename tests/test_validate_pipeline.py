import pytest
from validate_pipeline import validate


def failed_checks(output):
    return {line.split(": ")[1] for line in output.splitlines() if line.startswith("FAIL: ")}


def test_clean_pipeline_passes(pipeline, capsys):
    checks = validate(pipeline.database)

    assert all(check.passed for check in checks)
    assert failed_checks(capsys.readouterr().out) == set()


def test_order_missing_from_report_is_detected(pipeline, capsys):
    """An order with an unknown customer is dropped by the report's join."""

    def orphan_completed_order(orders):
        next(order for order in orders if order["status"] == "completed")["customer_id"] = "CUST-9999"

    pipeline.edit_orders(orphan_completed_order)
    pipeline.load()
    assert pipeline.dbt("run").returncode == 0  # `run` skips the dbt tests on purpose.

    with pytest.raises(AssertionError):
        validate(pipeline.database)

    assert {
        "completed order count reconciliation",
        "completed revenue reconciliation",
    } <= failed_checks(capsys.readouterr().out)


def test_changed_revenue_is_detected(pipeline, capsys):
    pipeline.execute("UPDATE analytics.fct_sales_performance SET total_revenue = total_revenue + 1")

    with pytest.raises(AssertionError):
        validate(pipeline.database)

    assert failed_checks(capsys.readouterr().out) == {"completed revenue reconciliation"}
