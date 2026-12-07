import json
from datetime import datetime

import pytest

from ipma_pipeline import archive
from ipma_pipeline.ingest import connect, run_ingest
from ipma_pipeline.observations import (
    city_coordinates,
    filter_observations,
    haversine_km,
    select_stations,
)
from tests.conftest import FIXTURES

NOW = datetime(2026, 12, 2, 23, 40)


def ler(nome: str) -> str:
    return (FIXTURES / nome).read_text(encoding="utf-8")


def test_haversine_known_distance():
    # Lisboa -> Porto em linha reta: ~274 km
    assert haversine_km(38.7223, -9.1393, 41.1579, -8.6291) == pytest.approx(274, abs=3)
    assert haversine_km(40.0, -8.0, 40.0, -8.0) == 0


def test_select_stations_picks_nearest_to_each_city_and_uses_lon_lat_order():
    coimbra, lisboa = city_coordinates(ler("locations.json"), [1060300, 1110600])

    escolhidas = select_stations(ler("stations.json"), [coimbra, lisboa], per_point=1)

    # se a ordem [lon, lat] do GeoJSON fosse trocada, estas não seriam as escolhidas
    assert escolhidas == {"9000001", "9000002"}


def test_select_stations_per_point_adds_more_stations():
    coimbra = city_coordinates(ler("locations.json"), [1060300])

    assert len(select_stations(ler("stations.json"), coimbra, per_point=3)) == 3


def test_filter_observations_keeps_original_shape_and_only_chosen_stations():
    filtrado = json.loads(filter_observations(ler("observations.json"), {"9000001"}))

    assert len(filtrado) == 36
    assert all(list(estacoes) == ["9000001"] for estacoes in filtrado.values())
    original = json.loads(ler("observations.json"))
    assert filtrado["2026-12-02T14:00"]["9000001"] == original["2026-12-02T14:00"]["9000001"]  # valores intactos


def test_filter_observations_drops_hours_without_chosen_stations():
    assert json.loads(filter_observations(ler("observations.json"), {"0000000"})) == {}


def test_ingest_archives_only_nearby_stations_but_all_stations_list(tmp_path, make_client):
    con = connect(str(tmp_path / "t.duckdb"))
    client, _ = make_client()

    run_ingest(con, client, ["Coimbra", "Lisboa"], pause=0, now=NOW, archive_dir=str(tmp_path / "raw"),
               stations_per_city=1)
    con.close()

    registos = {r["source"]: r for r in archive.read_all(tmp_path / "raw") if r["source"] != "forecast_daily"}
    obs = json.loads(registos["observations"]["payload"])
    estacoes = {sid for hora in obs.values() for sid in hora}
    assert estacoes == {"9000001", "9000002"}                       # Tavira, Olhão, Ponte de Sôr ficaram de fora
    assert registos["stations"]["payload"] == ler("stations.json")  # lista de estações: intacta


def test_observations_failure_does_not_stop_forecasts(tmp_path, make_client):
    con = connect(str(tmp_path / "t.duckdb"))
    client, _ = make_client({"/observations.json": RuntimeError("boom")})

    summary = run_ingest(con, client, ["Coimbra"], pause=0, now=NOW)

    assert summary.failed == ["observações"]
    fontes = dict(con.execute("select source, count(*) from raw.ipma_payloads group by 1").fetchall())
    assert fontes["forecast_daily"] == 1 and "observations" not in fontes
    con.close()
