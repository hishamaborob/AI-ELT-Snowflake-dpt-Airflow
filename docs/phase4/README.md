# Phase 4: Airflow DAG Orchestration

## Goal

Orchestrate the full local ELT workflow with one manually triggered Airflow DAG. Each run regenerates the source files, replaces the DuckDB raw tables, then builds and tests the dbt models with `dbt build`, and validates the result.

## Files created

- `dags/ecommerce_elt_dag.py` defines `ecommerce_elt_dag` with four sequential `BashOperator` tasks.

## Task flow

1. `generate_and_upload_data` runs `scripts/extract_load.py` and writes `customers.csv` and `orders.json` to `data/raw/`.
2. `ingest_to_duckdb` runs `scripts/setup_duckdb.py` and replaces `raw.RAW_CUSTOMERS` and `raw.RAW_ORDERS` in `warehouse/ecommerce.duckdb`.
3. `run_dbt_transformations` runs `dbt build` (models and tests together) from the isolated `/opt/airflow/dbt-venv` environment, producing the staging models and `analytics.fct_sales_performance`.
4. `validate_pipeline` runs `scripts/validate_pipeline.py` to reconcile the report with the raw data.

## Commands

Start the Phase 1 services if they are not already running:

```bash
docker compose up -d postgres airflow-webserver airflow-scheduler
```

Open [http://localhost:8080](http://localhost:8080), sign in with the credentials in `.env`, find `ecommerce_elt_dag`, and select **Trigger DAG**.

Alternatively, trigger and inspect it from the scheduler container. Airflow starts new DAGs paused, and a run of a paused DAG stays `queued`, so unpause it first:

```bash
docker compose exec airflow-scheduler airflow dags unpause ecommerce_elt_dag
docker compose exec airflow-scheduler airflow dags trigger ecommerce_elt_dag
docker compose exec airflow-scheduler airflow dags list-runs --dag-id ecommerce_elt_dag
```

The DAG is intentionally unscheduled (`schedule=None`) so it only runs when manually triggered during this learning project.

## Assumptions

- `max_active_runs=1` queues overlapping runs, because every run writes the same raw files and DuckDB file.
- The Docker Compose mounts from Phase 1 make `/opt/airflow/project/{scripts,data,warehouse,dbt}` available to both Airflow services.
- The DAG regenerates deterministic sample data on every run, then uses idempotent `CREATE OR REPLACE` ingestion and dbt builds.
- A failed staging test fails `run_dbt_transformations` and skips the fact table, so the previous report is kept. Tests on the fact table itself run after it is rebuilt.
