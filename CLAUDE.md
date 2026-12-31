# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

A fully local learning ELT pipeline: synthetic e-commerce data → DuckDB → dbt → a daily sales report, orchestrated by Airflow in Docker Compose. Despite the repo name, **there is no Snowflake**; the warehouse is the file `warehouse/ecommerce.duckdb`. `project_prompt.md` is the original spec and rules out cloud warehouses, LocalStack and Snowflake emulators.

## Commands

Everything runs in containers through the Makefile (`make help` lists all targets).

```bash
cp .env.example .env   # first time only; on Linux set AIRFLOW_UID to `id -u`
make bootstrap         # build image + create DuckDB file and schemas
make up / make down    # Airflow UI at http://localhost:8080 (airflow/airflow)

make pipeline          # generate → ingest → dbt build, without Airflow
make validate          # read-only warehouse checks (needs a completed pipeline run)
make unit-test         # pytest on temporary data; one test: PYTEST_ARGS="-k duplicate_report_row"
make test              # everything: pytest, Airflow DAG test, then validate
make dag-test AIRFLOW_TEST_DATE=YYYY-MM-DD
```

Individual stages: `make generate`, `make ingest`, `make dbt-build` (or `make dbt-run` / `make dbt-test` separately).

There is no make target for a single dbt model. To build one and run its tests:

```bash
docker compose run --rm --entrypoint sh duckdb-init -c \
  'cd /opt/airflow/project/dbt && /opt/airflow/dbt-venv/bin/dbt build --profiles-dir . --select stg_orders'
```

There is no linter. Data checks live in `dbt/models/schema.yml`, `dbt/tests/` and `scripts/validate_pipeline.py`. The pytest suite in `tests/` breaks temporary copies of the data to prove those checks work, so a new check should come with a bad-data test. It needs the container (Airflow and the dbt venv).

## Architecture

Data flow, with the file that owns each step:

1. `scripts/extract_load.py` writes `data/raw/customers.csv` and `orders.json` (orders contain a nested `items` array).
2. `scripts/setup_duckdb.py` replaces `raw.RAW_CUSTOMERS` and `raw.RAW_ORDERS`, with column types declared in `CUSTOMER_COLUMNS` / `ORDER_COLUMNS` (update these when source fields change). It reuses `init_duckdb.py`, which creates the `raw`, `staging` and `analytics` schemas.
3. dbt builds the views `staging.stg_customers` and `staging.stg_orders`, then the table `analytics.fct_sales_performance`.
4. `scripts/validate_pipeline.py` reconciles raw, staging and fact data.

The pipeline is defined twice: in the Makefile (`pipeline`) and in `dags/ecommerce_elt_dag.py`, which shells out to the same scripts with `BashOperator`. Keep the two in sync. The DAG is manual-trigger only (`schedule=None`) with `max_active_runs=1`, and its last task runs validation (`make pipeline` does not; follow it with `make validate`).

### Things to know

- **Two Python environments in one image.** Airflow, DuckDB, Faker and pytest are in the system Python (`requirements-airflow.txt`, under Airflow's constraints file). dbt is isolated in `/opt/airflow/dbt-venv` (`requirements-dbt.txt`); always call it by its full path. Run `make build` after changing either file. DuckDB is pinned in both and must stay the same version, because both environments open the same warehouse file.
- **Keep dbt at `threads: 1`.** With the pinned DuckDB 1.1.3, `threads: 4` crashed about 1 in 9 `dbt build` runs (`PyEval_SaveThread` fatal error). Retest before raising it or changing the version.
- **One shared image.** All services use `elt-local-airflow:latest`, which only `duckdb-init` builds; the others never pull or build it.
- **Paths.** `dbt`, `scripts`, `tests`, `data` and `warehouse` are bind-mounted under `/opt/airflow/project`, so edits there need no rebuild. `dags` is mounted at `/opt/airflow/dags`.
- **The `duckdb-init` service** doubles as the one-off runner for the Makefile's non-Airflow targets, because its entrypoint override skips Airflow's metadata database check.
- **DuckDB locking.** Only one process can hold the file for writing, so an open DuckDB client or a concurrent DAG run can make pipeline steps fail.
- **`dbt build`, not `run` then `test`.** The pipeline uses `build` so that a failed staging test skips the fact table and keeps the previous report.
- **Schema names.** `dbt/macros/generate_schema_name.sql` overrides dbt's default so `schema='staging'` means exactly `staging`, not `analytics_staging`. The validation SQL hardcodes these names.
- **Grain.** `stg_orders` has one row per order *line item*, so `order_total` repeats across lines; sum `line_total` instead. The fact table aggregates to order grain first, then to `order_date` + `currency`, and counts only `completed` orders.
- **Coupled constants.** `validate_pipeline.py` hardcodes 50 customers and 100 orders, matching `CUSTOMER_COUNT` / `ORDER_COUNT` in `extract_load.py`. It also recomputes completed orders and revenue directly from the raw tables, so a change to the fact model's business logic needs a matching change there.
- **Determinism.** Generation is seeded and all dates derive from `REFERENCE_TIMESTAMP`, so reruns produce identical files. Avoid `now`-relative dates.

## Documentation

`docs/phase1` to `docs/phase5` each hold a `README.md` guide and an `architecture.md` Mermaid diagram (infrastructure, extract/load, dbt, Airflow, validation). The project spec requires these to stay aligned with the code, so update the relevant phase when changing behavior. `docs/elt-concepts.md` explains the design choices in plain language.
