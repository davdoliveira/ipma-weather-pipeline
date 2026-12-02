"""Uso:
    python -m ipma_pipeline ingest              # só recolhe dados para a camada raw
    python -m ipma_pipeline transform           # só corre o dbt (modelos + testes)
    python -m ipma_pipeline run                 # ingest + transform
    python -m ipma_pipeline query "select ..."  # consulta SQL de leitura
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

import duckdb

from .client import IpmaClient
from .ingest import connect, run_ingest

DEFAULT_CITIES = "Coimbra,Lisboa,Porto,Faro,Braga"


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--db", default=os.environ.get("IPMA_DUCKDB_PATH", "data/ipma.duckdb"),
                   help="Ficheiro DuckDB (env IPMA_DUCKDB_PATH)")


def _add_cities(p: argparse.ArgumentParser) -> None:
    p.add_argument("--cities", default=os.environ.get("IPMA_CITIES", DEFAULT_CITIES),
                   help="Nomes de locais separados por vírgulas (env IPMA_CITIES)")


def do_ingest(db: str, cities_arg: str) -> bool:
    cities = [c.strip() for c in cities_arg.split(",") if c.strip()]
    con = connect(db)
    summary = run_ingest(con, IpmaClient(), cities)
    con.close()
    logging.info("Ingestão: %d respostas guardadas, %d falhas, %d locais não encontrados",
                 summary.landed, len(summary.failed), len(summary.not_found))
    return not summary.failed


def do_query(db: str, sql: str) -> None:
    con = duckdb.connect(db, read_only=True)
    cur = con.execute(sql)
    headers = [d[0] for d in cur.description]
    rows = [["" if v is None else str(v) for v in r] for r in cur.fetchall()]
    con.close()
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(headers)]
    print("  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(v.ljust(w) for v, w in zip(r, widths)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ipma_pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, help_text in [("ingest", "Recolhe dados do IPMA para a camada raw"),
                            ("transform", "Corre o dbt: modelos e testes de qualidade"),
                            ("run", "ingest + transform")]:
        p = sub.add_parser(name, help=help_text)
        _add_common(p)
        if name != "transform":
            _add_cities(p)

    q = sub.add_parser("query", help="Executa uma consulta SQL (só leitura) e mostra o resultado")
    _add_common(q)
    q.add_argument("sql")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.command == "query":
        do_query(args.db, args.sql)
        return 0

    ok = True
    if args.command in ("ingest", "run"):
        ok = do_ingest(args.db, args.cities)
    if args.command in ("transform", "run"):
        from .transform import dbt_build
        # mesmo que haja falhas parciais na ingestão, transforma o que chegou
        ok = dbt_build(args.db) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
