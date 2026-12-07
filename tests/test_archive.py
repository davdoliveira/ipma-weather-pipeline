import json
from datetime import datetime

import pytest

from ipma_pipeline import archive
from ipma_pipeline.ingest import connect, run_ingest
from tests.conftest import FIXTURES

DIA1 = datetime(2026, 12, 2, 9, 40)
DIA1_TARDE = datetime(2026, 12, 2, 19, 40)
DIA2 = datetime(2026, 12, 3, 9, 40)


@pytest.fixture
def con(tmp_path):
    connection = connect(str(tmp_path / "t.duckdb"))
    yield connection
    connection.close()


def linhas(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()]


def test_append_writes_one_json_line_per_response_with_original_payload(tmp_path):
    original = (FIXTURES / "forecast_1060300.json").read_text(encoding="utf-8")

    assert archive.append(tmp_path, "forecast_daily", "k", original, DIA1) is True

    [rec] = linhas(tmp_path / "2026-12-02.jsonl")
    assert rec["payload"] == original                      # texto original, intacto
    assert rec["fetched_at"] == "2026-12-02T09:40:00"


def test_reference_data_is_archived_only_once_per_day(tmp_path):
    assert archive.append(tmp_path, "locations", "k", "{}", DIA1) is True
    assert archive.append(tmp_path, "locations", "k", "{}", DIA1_TARDE) is False   # já existe hoje
    assert archive.append(tmp_path, "forecast_daily", "a", "{}", DIA1) is True
    assert archive.append(tmp_path, "forecast_daily", "a", "{}", DIA1_TARDE) is True  # previsões: sempre

    assert [r["source"] for r in linhas(tmp_path / "2026-12-02.jsonl")] == [
        "locations", "forecast_daily", "forecast_daily"]


def test_ingest_with_archive_dir_writes_files(tmp_path, con, make_client):
    client, _ = make_client()

    run_ingest(con, client, ["Coimbra", "Lisboa"], pause=0, now=DIA1, archive_dir=str(tmp_path))

    fontes = [r["source"] for r in linhas(tmp_path / "2026-12-02.jsonl")]
    assert sorted(fontes) == ["forecast_daily", "forecast_daily", "locations", "observations", "stations", "weather_types"]


def test_load_rebuilds_raw_from_archive_and_is_idempotent(tmp_path, make_client):
    arq = tmp_path / "raw"
    origem = connect(str(tmp_path / "origem.duckdb"))
    client, _ = make_client()
    run_ingest(origem, client, ["Coimbra", "Lisboa"], pause=0, now=DIA1, archive_dir=str(arq))
    run_ingest(origem, client, ["Coimbra", "Lisboa"], pause=0, now=DIA2, archive_dir=str(arq))
    origem.close()

    novo = connect(str(tmp_path / "novo.duckdb"))
    assert archive.load(novo, arq) == 12         # 2 dias x (locais, tipos, estações, observações, 2 previsões)
    assert archive.load(novo, arq) == 0          # repetir não duplica
    total = novo.execute("select count(*) from raw.ipma_payloads").fetchone()[0]
    novo.close()
    assert total == 12


def test_load_does_not_duplicate_what_ingest_already_wrote_to_the_same_db(tmp_path, con, make_client):
    client, _ = make_client()
    run_ingest(con, client, ["Coimbra"], pause=0, now=DIA1, archive_dir=str(tmp_path / "raw"))

    antes = con.execute("select count(*) from raw.ipma_payloads").fetchone()[0]
    assert archive.load(con, tmp_path / "raw") == 0
    assert con.execute("select count(*) from raw.ipma_payloads").fetchone()[0] == antes
