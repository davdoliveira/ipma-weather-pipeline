import pytest
import requests

from ipma_pipeline.client import IpmaClient
from tests.conftest import FakeResponse


class FlakySession:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def get(self, url, timeout=None):
        self.calls += 1
        if self.calls <= self.failures:
            return FakeResponse("erro", status=503)
        return FakeResponse('{"ok": true}')


def test_fetch_retries_and_then_succeeds():
    session = FlakySession(failures=2)
    client = IpmaClient(session=session, retries=3, sleep=lambda _s: None)

    assert client.fetch("x.json") == '{"ok": true}'
    assert session.calls == 3


def test_fetch_gives_up_after_all_retries():
    session = FlakySession(failures=10)
    client = IpmaClient(session=session, retries=3, sleep=lambda _s: None)

    with pytest.raises(requests.HTTPError):
        client.fetch("x.json")
    assert session.calls == 3


def test_fetch_rejects_invalid_json():
    class BadJson:
        def get(self, url, timeout=None):
            return FakeResponse("<html>não é json</html>")

    client = IpmaClient(session=BadJson(), retries=2, sleep=lambda _s: None)
    with pytest.raises(ValueError):
        client.fetch("x.json")
