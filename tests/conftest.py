"""Shared fixtures. Everything runs on temporary files, never the real warehouse."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import duckdb
import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DBT_EXECUTABLE = "/opt/airflow/dbt-venv/bin/dbt"
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from extract_load import write_source_files  # noqa: E402
from setup_duckdb import load_raw_tables  # noqa: E402


@dataclass(frozen=True)
class Pipeline:
    """An isolated copy of the raw files and warehouse."""

    directory: Path

    @property
    def raw(self) -> Path:
        return self.directory / "raw"

    @property
    def database(self) -> Path:
        return self.directory / "warehouse.duckdb"

    def load(self) -> None:
        load_raw_tables(self.database, self.raw)

    def edit_orders(self, change: Callable[[list[dict]], None]) -> None:
        path = self.raw / "orders.json"
        orders = json.loads(path.read_text(encoding="utf-8"))
        change(orders)
        path.write_text(json.dumps(orders), encoding="utf-8")

    def dbt(self, command: str) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [
                DBT_EXECUTABLE, "--no-use-colors", command,
                "--profiles-dir", ".",
                "--target-path", str(self.directory / "target"),
                "--log-path", str(self.directory / "logs"),
            ],
            cwd=PROJECT_ROOT / "dbt",
            env={**os.environ, "DUCKDB_PATH": str(self.database)},
            capture_output=True,
            text=True,
        )
        print(result.stdout, result.stderr)  # Shown by pytest when a test fails.
        return result

    def query(self, sql: str) -> list[tuple]:
        with duckdb.connect(str(self.database), read_only=True) as connection:
            return connection.execute(sql).fetchall()

    def execute(self, sql: str) -> None:
        with duckdb.connect(str(self.database)) as connection:
            connection.execute(sql)

    def report(self) -> list[tuple]:
        return self.query("SELECT * FROM analytics.fct_sales_performance ORDER BY ALL")


def failed_tests(result: subprocess.CompletedProcess[str]) -> set[str]:
    """Return the names of the dbt tests that failed."""
    return set(re.findall(r"\d+ of \d+ FAIL \d+ (\w+)", result.stdout))


@pytest.fixture(scope="session")
def built_pipeline(tmp_path_factory: pytest.TempPathFactory) -> Pipeline:
    """Build clean data once; tests change copies of it through `pipeline`."""
    built = Pipeline(tmp_path_factory.mktemp("built"))
    write_source_files(built.raw)
    built.load()
    result = built.dbt("build")
    assert result.returncode == 0, result.stdout
    return built


@pytest.fixture
def pipeline(built_pipeline: Pipeline, tmp_path: Path) -> Pipeline:
    directory = tmp_path / "pipeline"
    shutil.copytree(built_pipeline.directory, directory)
    return Pipeline(directory)
