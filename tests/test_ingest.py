import duckdb
import pytest


def test_raw_columns_have_declared_types(pipeline):
    types = dict(
        pipeline.query(
            "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'RAW_ORDERS'"
        )
    )

    assert types["order_timestamp"] == "TIMESTAMP"
    assert types["order_total"] == "DECIMAL(18,2)"


def test_value_of_wrong_type_fails_and_keeps_previous_table(pipeline):
    before = pipeline.query("SELECT * FROM raw.RAW_ORDERS ORDER BY order_id")
    pipeline.edit_orders(lambda orders: orders[0].update(order_total="abc"))

    with pytest.raises(duckdb.Error):
        pipeline.load()

    assert pipeline.query("SELECT * FROM raw.RAW_ORDERS ORDER BY order_id") == before
