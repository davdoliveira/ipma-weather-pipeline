import json
from datetime import datetime

import pytest

from ipma_pipeline.ingest import connect, normalize, resolve_cities, run_ingest
from tests.conftest import FIXTURES

NOW = datetime(2026, 12, 2, 9, 40)


@pytest.fixture
def con(tmp_path):
    connection = connect(str(tmp_path / "t.duckdb"))
    yield connection
    connection.close()


def test_normalize_removes_accents_and_case():
    assert normalize("  Évora ") == "evora"
    assert normalize("PONTA DELGADA") == "ponta delgada"


def test_resolve_cities_ignores_case_and_reports_missing():
    payload = (FIXTURES / "locations.json").read_text(encoding="utf-8")

    found, missing = resolve_cities(payload, ["coimbra", "LISBOA", "Atlantida"])

    assert found == [(1060300, "Coimbra"), (1110600, "Lisboa")]
    assert missing == ["Atlantida"]


def test_resolve_cities_accepts_list_without_envelope():
    bare = json.dumps(json.loads((FIXTURES / "locations.json").read_text(encoding="utf-8"))["data"])

    found, _ = resolve_cities(bare, ["Faro"])

    assert found == [(1080500, "Faro")]


def test_run_ingest_lands_raw_payloads(con, make_client):
    client, _ = make_client()

    summary = run_ingest(con, client, ["Coimbra", "Lisboa"], pause=0, now=NOW)

    assert summary.landed == 6 and not summary.failed and not summary.not_found
    rows = dict(con.execute("select source, count(*) from raw.ipma_payloads group by source").fetchall())
    assert rows == {"locations": 1, "weather_types": 1, "stations": 1, "observations": 1, "forecast_daily": 2}


def test_run_ingest_keeps_original_json_untouched(con, make_client):
    client, _ = make_client()
    run_ingest(con, client, ["Coimbra"], pause=0, now=NOW)

    stored = con.execute(
        "select payload from raw.ipma_payloads where source = 'forecast_daily'"
    ).fetchone()[0]

    assert json.loads(stored) == json.loads((FIXTURES / "forecast_1060300.json").read_text(encoding="utf-8"))


def test_one_failing_city_does_not_stop_the_others(con, make_client):
    client, _ = make_client({"1110600.json": RuntimeError("boom")})

    summary = run_ingest(con, client, ["Coimbra", "Lisboa"], pause=0, now=NOW)

    assert summary.failed == ["Lisboa"]
    count = con.execute("select count(*) from raw.ipma_payloads where source = 'forecast_daily'").fetchone()[0]
    assert count == 1


def test_unknown_city_is_reported_not_fatal(con, make_client):
    client, _ = make_client()

    summary = run_ingest(con, client, ["Coimbra", "Atlantida"], pause=0, now=NOW)

    assert summary.not_found == ["Atlantida"]
    assert not summary.failed


def test_query_command_prints_table(tmp_path, capsys):
    from ipma_pipeline.__main__ import do_query

    db = str(tmp_path / "q.duckdb")
    connect(db).close()
    do_query(db, "select 1 as a, 'x' as b")

    out = capsys.readouterr().out.splitlines()
    assert out[0].split() == ["a", "b"]
    assert out[2].split() == ["1", "x"]
