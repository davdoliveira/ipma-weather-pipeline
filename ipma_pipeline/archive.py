"""Arquivo em ficheiros: a fonte de verdade dos dados recolhidos.

Cada recolha é acrescentada a `<pasta>/AAAA-MM-DD.jsonl` (uma linha JSON por resposta da API).
O DuckDB passa a ser derivado: pode apagar-se e reconstruir-se com `load`. É isto que permite
recolher em máquinas efémeras (GitHub Actions) e guardar o histórico no Git.

A resposta original vai como texto no campo `payload`, sem ser alterada.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import duckdb

# Dados de referência: basta guardá-los uma vez por dia (mudam raramente).
REFERENCE_SOURCES = {"locations", "weather_types", "stations"}


def _day_file(archive_dir: str | Path, fetched_at: datetime) -> Path:
    return Path(archive_dir) / f"{fetched_at:%Y-%m-%d}.jsonl"


def append(archive_dir: str | Path, source: str, key: str, payload: str, fetched_at: datetime) -> bool:
    """Acrescenta uma resposta ao ficheiro do dia. Devolve False se foi ignorada (referência repetida)."""
    path = _day_file(archive_dir, fetched_at)
    path.parent.mkdir(parents=True, exist_ok=True)

    if source in REFERENCE_SOURCES and path.exists():
        with path.open(encoding="utf-8") as f:
            if any(json.loads(line)["source"] == source for line in f if line.strip()):
                return False

    record = {
        "source": source,
        "resource_key": key,
        "fetched_at": fetched_at.replace(tzinfo=None, microsecond=0).isoformat(),
        "payload": payload,
    }
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return True


def read_all(archive_dir: str | Path) -> Iterator[dict]:
    for path in sorted(Path(archive_dir).glob("*.jsonl")):
        with path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)


def load(con: duckdb.DuckDBPyConnection, archive_dir: str | Path) -> int:
    """Carrega o arquivo para `raw.ipma_payloads`, só o que ainda lá não está (idempotente).

    Devolve o número de linhas acrescentadas.
    """
    existing = {
        (source, key, fetched_at)
        for source, key, fetched_at in con.execute(
            "select source, resource_key, fetched_at from raw.ipma_payloads"
        ).fetchall()
    }
    added = 0
    for record in read_all(archive_dir):
        fetched_at = datetime.fromisoformat(record["fetched_at"])
        if (record["source"], record["resource_key"], fetched_at) in existing:
            continue
        con.execute(
            "insert into raw.ipma_payloads values (?, ?, ?, ?)",
            [record["source"], record["resource_key"], fetched_at, record["payload"]],
        )
        existing.add((record["source"], record["resource_key"], fetched_at))
        added += 1
    return added
