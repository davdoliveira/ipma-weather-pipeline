from __future__ import annotations

from pathlib import Path

import pytest
import requests

from ipma_pipeline.client import IpmaClient

FIXTURES = Path(__file__).parent / "fixtures"


class FakeResponse:
    def __init__(self, text: str, status: int = 200) -> None:
        self.text = text
        self.status_code = status

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


class FakeSession:
    """Substitui o requests.Session: responde com as fixtures, sem rede."""

    def __init__(self, overrides: dict[str, str | Exception] | None = None) -> None:
        self.overrides = overrides or {}
        self.calls: list[str] = []

    def _fixture_for(self, url: str) -> str:
        if url.endswith("distrits-islands.json"):
            return (FIXTURES / "locations.json").read_text(encoding="utf-8")
        if url.endswith("weather-type-classe.json"):
            return (FIXTURES / "weather_types.json").read_text(encoding="utf-8")
        if url.endswith("/stations.json"):
            return (FIXTURES / "stations.json").read_text(encoding="utf-8")
        if url.endswith("/observations.json"):
            return (FIXTURES / "observations.json").read_text(encoding="utf-8")
        gid = url.rsplit("/", 1)[-1].removesuffix(".json")
        return (FIXTURES / f"forecast_{gid}.json").read_text(encoding="utf-8")

    def get(self, url: str, timeout: float | None = None) -> FakeResponse:
        self.calls.append(url)
        for suffix, value in self.overrides.items():
            if url.endswith(suffix):
                if isinstance(value, Exception):
                    raise value
                return FakeResponse(value)
        return FakeResponse(self._fixture_for(url))


@pytest.fixture
def make_client():
    def _make(overrides=None) -> tuple[IpmaClient, FakeSession]:
        session = FakeSession(overrides)
        return IpmaClient(session=session, retries=3, backoff=0, sleep=lambda _s: None), session

    return _make
