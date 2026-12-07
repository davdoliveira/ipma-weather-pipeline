"""Escolha das estações meteorológicas e filtragem das observações.

O ficheiro completo de observações do IPMA tem ~1 MB e cobre só as últimas 24 horas. Guardá-lo inteiro
duas vezes por dia daria centenas de MB por ano no Git. Por isso guardam-se apenas as observações das
estações mais próximas das cidades recolhidas. A lista completa de estações é arquivada sem alterações.
"""

from __future__ import annotations

import json
import math


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância em km entre dois pontos (latitude/longitude em graus)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dlmb = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def city_coordinates(locations_payload: str, global_ids: list[int]) -> list[tuple[float, float]]:
    """(latitude, longitude) dos locais indicados, a partir da lista oficial de locais."""
    data = json.loads(locations_payload)
    items = data["data"] if isinstance(data, dict) else data
    wanted = set(global_ids)
    return [
        (float(i["latitude"]), float(i["longitude"]))
        for i in items
        if int(i["globalIdLocal"]) in wanted
    ]


def select_stations(
    stations_payload: str, points: list[tuple[float, float]], per_point: int
) -> set[str]:
    """IDs das `per_point` estações mais próximas de cada ponto (união, sem repetidos)."""
    data = json.loads(stations_payload)
    features = data["features"] if isinstance(data, dict) else data
    stations = [
        (str(f["properties"]["idEstacao"]), f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0])
        for f in features
    ]  # GeoJSON: coordinates = [longitude, latitude]
    chosen: set[str] = set()
    for lat, lon in points:
        nearest = sorted(stations, key=lambda s: haversine_km(lat, lon, s[1], s[2]))[:per_point]
        chosen.update(sid for sid, _, _ in nearest)
    return chosen


def filter_observations(observations_payload: str, station_ids: set[str]) -> str:
    """Mantém só as estações escolhidas. Formato igual ao original: {"<hora>": {"<estação>": {...}}}."""
    data = json.loads(observations_payload)
    out: dict[str, dict] = {}
    for timestamp, stations in data.items():
        if not isinstance(stations, dict):
            continue
        kept = {sid: values for sid, values in stations.items() if sid in station_ids}
        if kept:
            out[timestamp] = kept
    return json.dumps(out, ensure_ascii=False)
