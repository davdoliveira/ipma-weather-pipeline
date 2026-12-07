"""Cliente mínimo da API aberta do IPMA: https://api.ipma.pt/open-data

Devolve sempre o texto JSON validado, sem o transformar. A transformação é feita depois,
em SQL (dbt), para que uma alteração de formato da API só obrigue a mudar o SQL.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable

import requests

BASE_URL = "https://api.ipma.pt/open-data"
LOCATIONS_PATH = "distrits-islands.json"
WEATHER_TYPES_PATH = "weather-type-classe.json"
STATIONS_PATH = "observation/meteorology/stations/stations.json"
OBSERVATIONS_PATH = "observation/meteorology/stations/observations.json"

log = logging.getLogger(__name__)


def forecast_daily_path(global_id_local: int) -> str:
    return f"forecast/meteorology/cities/daily/{global_id_local}.json"


class IpmaClient:
    def __init__(
        self,
        session: requests.Session | None = None,
        base_url: str = BASE_URL,
        timeout: float = 30,
        retries: int = 3,
        backoff: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.session = session or requests.Session()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self._sleep = sleep

    def fetch(self, path: str) -> str:
        """Faz GET a `path` e devolve o corpo (texto JSON válido). Tenta de novo em caso de erro."""
        url = f"{self.base_url}/{path.lstrip('/')}"
        for attempt in range(1, self.retries + 1):
            try:
                response = self.session.get(url, timeout=self.timeout)
                response.raise_for_status()
                json.loads(response.text)  # só valida; não altera o conteúdo
                return response.text
            except (requests.RequestException, ValueError) as exc:
                if attempt == self.retries:
                    log.error("Falhou %s após %d tentativas: %s", url, attempt, exc)
                    raise
                wait = self.backoff * attempt
                log.warning("Erro em %s (tentativa %d/%d): %s. Nova tentativa em %.0fs",
                            url, attempt, self.retries, exc, wait)
                self._sleep(wait)
        raise AssertionError("inalcançável")
