# Local E-Commerce ELT Pipeline

A fully local learning project using Apache Airflow, PostgreSQL metadata storage, DuckDB, dbt-duckdb, and synthetic e-commerce data. Docker Compose runs the orchestration stack; DuckDB remains a file in `warehouse/ecommerce.duckdb`.

**Read the article:** [Learn ELT on Your Laptop: Airflow, DuckDB and dbt Without a Cloud Account](https://medium.com/@hisham.aborob/learn-elt-on-your-laptop-airflow-duckdb-and-dbt-without-a-cloud-account-eda50d85d98c) explains this project step by step for beginners.

> **No Snowflake account needed.** This project does not connect to Snowflake. DuckDB takes its place as a local warehouse, because running Snowflake's dependencies locally was complicated. The ELT ideas carry over, but the SQL is DuckDB's.

## Prerequisites

- Git
- Docker Desktop (or Docker Engine) with Docker Compose v2
- GNU Make or the system `make` command

## How it works

The project turns fake e-commerce data into a trusted daily sales report, entirely on your machine.

| Step | What happens | Why | Output |
| --- | --- | --- | --- |
| 1. Infrastructure | Docker starts Airflow and PostgreSQL; DuckDB is initialized. | Provides a local control center and warehouse. | Airflow UI, metadata database, `warehouse/ecommerce.duckdb` |
| 2. Generate and load | Faker creates 50 customers and 100 orders; DuckDB loads their CSV and JSON files. | Supplies realistic, safe input data without external services. | `data/raw/` files and `raw.RAW_CUSTOMERS` / `raw.RAW_ORDERS` |
| 3. Transform | dbt cleans customers, expands nested order items, and calculates sales metrics. | Converts raw source data into reporting-ready data. | Staging views and `analytics.fct_sales_performance` |
| 4. Orchestrate | Airflow runs generation, ingestion, dbt, and validation in sequence. | Makes the workflow repeatable and tracks each task. | `ecommerce_elt_dag` |
| 5. Validate | Validation checks volumes, keys, dates, and revenue reconciliations. | Detects unexpected data or logic changes before results are trusted. | A pass/fail validation result |

The Airflow workflow is:

```text
generate_and_upload_data → ingest_to_duckdb → run_dbt_transformations → validate_pipeline
```

The final report is `analytics.fct_sales_performance`, which shows daily completed-order revenue, order count, average order value, and currency.

## Full lifecycle

1. Clone the repository. Run every later command from this folder.

   ```bash
   git clone https://github.com/hishamaborob/local-elt-airflow-duckdb-dbt.git
   cd local-elt-airflow-duckdb-dbt
   ```

2. Create the local development settings. The default Airflow credentials are `airflow` / `airflow`. On Linux, update `AIRFLOW_UID` in `.env` to the result of `id -u`.

   ```bash
   cp .env.example .env
   ```

3. Build the Airflow image and initialize the local DuckDB warehouse.

   ```bash
   make bootstrap
   ```

4. Start PostgreSQL, the Airflow Webserver, and the Airflow Scheduler.

   ```bash
   make up
   ```

5. Confirm the services are running, then open [http://localhost:8080](http://localhost:8080). Sign in with the credentials from `.env`.

   ```bash
   make status
   ```

6. Run the full test suite. This first runs the pytest suite on temporary data, then executes the Airflow DAG, generates 50 customers and 100 orders, loads DuckDB, builds dbt models, runs dbt tests, then validates raw-to-curated metric reconciliation.

   ```bash
   make test
   ```

   To execute the same data pipeline without Airflow, use:

   ```bash
   make pipeline
   make validate
   ```

7. Stop the containers when finished. This preserves the PostgreSQL Docker volume and the local DuckDB/data files for the next run.

   ```bash
   make down
   ```

## Everyday commands

```bash
make help       # List every command
make logs       # Follow scheduler and webserver logs
make unit-test  # Run only the pytest suite (never touches the warehouse)
make dag-test   # Run only the Airflow DAG test
make validate   # Run only the read-only warehouse checks
```

See [the phase guides](docs/) for the implementation details and architecture diagrams for each phase.

For a plain-language explanation of the design choices, see [ELT, DuckDB, Snowflake, and dbt Explained](docs/elt-concepts.md).

## License

[MIT](LICENSE)
