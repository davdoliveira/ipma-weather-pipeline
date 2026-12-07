"""Ingestão: vai buscar os dados à API e guarda-os CRUS no DuckDB (camada `raw`).

Desenho ELT: aqui não se interpreta nada. Cada resposta fica numa linha de
`raw.ipma_payloads` (fonte, chave, momento da recolha, JSON original).
O dbt trata do resto. A tabela só cresce (append-only); duplicados resolvem-se no dbt.
"""

from __future__ import annotations

import json
import logging
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone

import duckdb

from . import archive
from .observations import city_coordinates, filter_observations, select_stations
from .client import (
    LOCATIONS_PATH,
    OBSERVATIONS_PATH,
    STATIONS_PATH,
    WEATHER_TYPES_PATH,
    IpmaClient,
    forecast_daily_path,
)

log = logging.getLogger(__name__)

RAW_DDL = """
create schema if not exists raw;
create table if not exists raw.ipma_payloads (
    source       varchar   not null,   -- locations | weather_types | forecast_daily
    resource_key varchar   not null,   -- caminho pedido à API
    fetched_at   timestamp not null,   -- UTC
    payload      json      not null    -- resposta original
);
"""


@dataclass
class IngestSummary:
    landed: int = 0
    failed: list[str] = field(default_factory=list)
    not_found: list[str] = field(default_factory=list)


def normalize(text: str) -> str:
    """'Évora ' -> 'evora' (sem acentos, minúsculas, sem espaços nas pontas)."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold().strip()


def resolve_cities(locations_payload: str, names: list[str]) -> tuple[list[tuple[int, str]], list[str]]:
    """Converte nomes de locais em `globalIdLocal`, usando a lista oficial do IPMA.

    Devolve (encontrados, nomes_não_encontrados). Aceita a lista com ou sem o envelope {"data": [...]}.
    """
    data = json.loads(locations_payload)
    items = data["data"] if isinstance(data, dict) else data
    index = {normalize(item["local"]): (int(item["globalIdLocal"]), item["local"]) for item in items}

    found: list[tuple[int, str]] = []
    missing: list[str] = []
    for name in names:
        hit = index.get(normalize(name))
        if hit:
            found.append(hit)
        else:
            missing.append(name)
    return found, missing


def connect(db_path: str) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(db_path)
    con.execute(RAW_DDL)
    return con


def land(con: duckdb.DuckDBPyConnection, source: str, key: str, payload: str, fetched_at: datetime) -> None:
    con.execute(
        "insert into raw.ipma_payloads values (?, ?, ?, ?)",
        [source, key, fetched_at.replace(tzinfo=None), payload],
    )


def run_ingest(
    con: duckdb.DuckDBPyConnection,
    client: IpmaClient,
    cities: list[str],
    pause: float = 0.2,
    now: datetime | None = None,
    archive_dir: str | None = None,
    stations_per_city: int = 3,
) -> IngestSummary:
    """Recolhe locais, tipos de tempo e a previsão diária das `cities` indicadas.

    Cada resposta é guardada na base (`raw`) e, se `archive_dir` for indicado, também no arquivo
    em ficheiros (ver `archive.py`), que é o que permite reconstruir a base mais tarde.
    """
    summary = IngestSummary()
    # sem microssegundos, para que a base e o arquivo (que guarda segundos) coincidam
    stamp = (now or datetime.now(timezone.utc)).replace(tzinfo=None, microsecond=0)

    def record(source: str, key: str, payload: str) -> None:
        land(con, source, key, payload, stamp)
        if archive_dir:
            archive.append(archive_dir, source, key, payload, stamp)

    locations = client.fetch(LOCATIONS_PATH)
    record("locations", LOCATIONS_PATH, locations)
    record("weather_types", WEATHER_TYPES_PATH, client.fetch(WEATHER_TYPES_PATH))
    summary.landed += 2

    found, summary.not_found = resolve_cities(locations, cities)
    for name in summary.not_found:
        log.warning("Local não encontrado na lista do IPMA: %s", name)

    # Observações das estações mais próximas das cidades (a API só devolve as últimas 24 horas)
    try:
        stations = client.fetch(STATIONS_PATH)
        record("stations", STATIONS_PATH, stations)
        chosen = select_stations(
            stations, city_coordinates(locations, [gid for gid, _ in found]), stations_per_city
        )
        observations = filter_observations(client.fetch(OBSERVATIONS_PATH), chosen)
        record("observations", OBSERVATIONS_PATH, observations)
        summary.landed += 2
        log.info("Observações guardadas para %d estações", len(chosen))
    except Exception as exc:  # observações a falhar não devem impedir as previsões
        log.error("Falhou a recolha de observações: %s", exc)
        summary.failed.append("observações")

    for global_id, name in found:
        path = forecast_daily_path(global_id)
        try:
            record("forecast_daily", path, client.fetch(path))
            summary.landed += 1
            log.info("Previsão guardada: %s (%d)", name, global_id)
        except Exception as exc:  # um local a falhar não deve parar os outros
            log.error("Falhou %s (%d): %s", name, global_id, exc)
            summary.failed.append(name)
        time.sleep(pause)

    return summary
