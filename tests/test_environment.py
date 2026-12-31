"""Guard the DAG's structure and the two Python environments."""

import subprocess

import duckdb
from airflow.models import DagBag


def test_dag_runs_all_steps_in_order_without_overlap():
    dag_bag = DagBag("/opt/airflow/dags", include_examples=False)
    assert dag_bag.import_errors == {}

    dag = dag_bag.dags["ecommerce_elt_dag"]
    expected = ["generate_and_upload_data", "ingest_to_duckdb", "run_dbt_transformations", "validate_pipeline"]
    assert dag.max_active_runs == 1
    assert sorted(dag.task_ids) == sorted(expected)
    for upstream, downstream in zip(expected, expected[1:]):
        assert dag.get_task(upstream).downstream_task_ids == {downstream}


def test_airflow_and_dbt_use_the_same_duckdb_version():
    dbt_version = subprocess.check_output(
        ["/opt/airflow/dbt-venv/bin/python", "-c", "import duckdb; print(duckdb.__version__)"], text=True
    ).strip()

    assert dbt_version == duckdb.__version__
