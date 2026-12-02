"""Teste de ponta a ponta: ingestão (com fixtures) + `dbt build` a sério sobre DuckDB.

Verifica que o SQL dos modelos funciona, que os testes de qualidade de dados passam,
que repetir a ingestão não duplica factos e que novos instantâneos acrescentam histórico.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import pytest

from ipma_pipeline import transform
from ipma_pipeline.ingest import connect, run_ingest
from tests.conftest import FIXTURES

DBT_DIR = Path(__file__).resolve().parents[1] / "dbt_project"


def ingest(db: str, make_client, now: datetime, overrides=None) -> None:
    con = connect(db)
    client, _ = make_client(overrides)
    run_ingest(con, client, ["Coimbra", "Lisboa"], pause=0, now=now)
    con.close()  # o DuckDB só aceita um processo a escrever de cada vez


def dbt_build(db: str, tmp_path: Path) -> bool:
    return transform.dbt_build(db, target_path=tmp_path / "target", log_path=tmp_path / "logs")


def query(db: str, sql: str):
    # sem read_only: o dbt pode ainda ter a base aberta neste processo, e o DuckDB exige a mesma configuração
    con = duckdb.connect(db)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


@pytest.fixture
def db(tmp_path) -> str:
    return str(tmp_path / "e2e.duckdb")


def test_full_pipeline_builds_and_passes_all_data_tests(db, tmp_path, make_client):
    ingest(db, make_client, datetime(2026, 12, 2, 9, 40))

    result = dbt_build(db, tmp_path)

    assert result, "dbt build falhou (ver o output acima)"
    assert query(db, "select count(*) from main_marts.fact_forecast_daily") == [(10,)]  # 2 locais x 5 dias


def test_missing_values_become_null(db, tmp_path, make_client):
    ingest(db, make_client, datetime(2026, 12, 2, 9, 40))
    assert dbt_build(db, tmp_path)

    # no fixture de Coimbra, 2026-12-05 tem precipProb = "-99.0" (sem valor)
    rows = query(db, """
        select precip_prob_pct from main_marts.fact_forecast_daily
        where location_id = 1060300 and forecast_date = date '2026-12-05'
    """)
    assert rows == [(None,)]


def test_horizon_and_joins(db, tmp_path, make_client):
    ingest(db, make_client, datetime(2026, 12, 2, 9, 40))
    assert dbt_build(db, tmp_path)

    rows = query(db, """
        select d.location_name, f.horizon_days, w.description_pt
        from main_marts.fact_forecast_daily f
        join main_marts.dim_location d using (location_id)
        join main_marts.dim_weather_type w using (weather_type_id)
        where f.location_id = 1060300 and f.forecast_date = date '2026-12-04'
    """)
    assert rows == [("Coimbra", 2, "Chuva fraca")]


def test_running_ingest_twice_does_not_duplicate_facts(db, tmp_path, make_client):
    ingest(db, make_client, datetime(2026, 12, 2, 9, 40))
    ingest(db, make_client, datetime(2026, 12, 2, 18, 0))  # mesma previsão (mesmo dataUpdate), recolhida de novo

    assert dbt_build(db, tmp_path)

    assert query(db, "select count(*) from main_marts.fact_forecast_daily") == [(10,)]
    assert query(db, "select count(*) from raw.ipma_payloads where source = 'forecast_daily'") == [(4,)]


def test_new_snapshot_adds_history(db, tmp_path, make_client):
    ingest(db, make_client, datetime(2026, 12, 2, 9, 40))

    # No dia seguinte o IPMA publica um novo instantâneo: dataUpdate novo e dias previstos
    # deslocados um dia (a previsão começa sempre no próprio dia da atualização).
    def proximo_dia(gid: int) -> str:
        payload = json.loads((FIXTURES / f"forecast_{gid}.json").read_text(encoding="utf-8"))
        payload["dataUpdate"] = "2026-12-03T09:31:02"
        for item in payload["data"]:
            item["forecastDate"] = (date.fromisoformat(item["forecastDate"]) + timedelta(days=1)).isoformat()
        return json.dumps(payload)

    novo = {f"{gid}.json": proximo_dia(gid) for gid in (1060300, 1110600)}
    ingest(db, make_client, datetime(2026, 12, 3, 9, 40), overrides=novo)

    assert dbt_build(db, tmp_path)

    assert query(db, "select count(*) from main_marts.fact_forecast_daily") == [(20,)]
    horizons = query(db, """
        select horizon_days from main_marts.fact_forecast_daily
        where location_id = 1060300 and forecast_date = date '2026-12-04' order by data_update
    """)
    assert horizons == [(2,), (1,)]  # a mesma data prevista, vista com 2 dias e com 1 dia de antecedência


def test_rebuilding_from_archive_gives_same_facts(db, tmp_path, make_client):
    """O arquivo em ficheiros é a fonte de verdade: apagar a base e reconstruí-la dá o mesmo resultado."""
    from ipma_pipeline import archive

    arquivo = tmp_path / "raw"
    conn = connect(str(tmp_path / "descartavel.duckdb"))
    client, _ = make_client()
    run_ingest(conn, client, ["Coimbra", "Lisboa"], pause=0, now=datetime(2026, 12, 2, 9, 40), archive_dir=str(arquivo))
    run_ingest(conn, client, ["Coimbra", "Lisboa"], pause=0, now=datetime(2026, 12, 2, 19, 40), archive_dir=str(arquivo))
    conn.close()

    nova = connect(db)
    archive.load(nova, arquivo)
    nova.close()

    assert dbt_build(db, tmp_path)
    assert query(db, "select count(*) from main_marts.fact_forecast_daily") == [(10,)]  # 2 recolhas, mesma previsão
