"""Corre o dbt (staging -> marts + testes de qualidade) sobre a base DuckDB."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_PROJECT_DIR = Path(__file__).resolve().parents[1] / "dbt_project"


def dbt_build(
    db_path: str,
    project_dir: Path = DEFAULT_PROJECT_DIR,
    target_path: Path | None = None,
    log_path: Path | None = None,
) -> bool:
    """Executa `dbt build` (modelos + testes). Devolve True se tudo passou."""
    from dbt.cli.main import dbtRunner  # import tardio: só é preciso nesta fase

    os.environ["IPMA_DUCKDB_PATH"] = str(db_path)
    args = ["build", "--project-dir", str(project_dir), "--profiles-dir", str(project_dir)]
    if target_path:
        args += ["--target-path", str(target_path)]
    if log_path:
        args += ["--log-path", str(log_path)]
    return dbtRunner().invoke(args).success
