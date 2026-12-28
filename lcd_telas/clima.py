"""Temperatura mínima e máxima do dia pelo Open-Meteo (gratuito, sem chave de API).

A cidade é resolvida uma vez pelo geocoding do Open-Meteo; aceita também "lat,lon".
Só a cidade (ou as coordenadas) sai da máquina.
"""
import json
import logging
import re
import threading
import urllib.parse
import urllib.request

log = logging.getLogger("lcd-telas")

GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
PREVISAO = "https://api.open-meteo.com/v1/forecast"
INTERVALO = 30 * 60  # previsão diária: meia hora basta
TIMEOUT = 10


def _json(url: str, params: dict) -> dict:
    with urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(params)}", timeout=TIMEOUT) as r:
        return json.load(r)


def coordenadas(local: str) -> tuple[float, float]:
    partes = [p.strip() for p in local.split(",")]
    if len(partes) == 2:
        try:
            return float(partes[0]), float(partes[1])
        except ValueError:
            pass
    # "Brasília-DF" ou "Brasília, DF": o geocoding só entende o nome da cidade.
    for nome in dict.fromkeys([local, re.split(r"\s*[-,/]\s*", local)[0]]):
        achados = _json(GEOCODING, {"name": nome, "count": 1, "language": "pt", "format": "json"}).get("results")
        if achados:
            return achados[0]["latitude"], achados[0]["longitude"]
    raise ValueError(f"cidade não encontrada no Open-Meteo: {local}")


class Clima:
    """Atualiza em thread; `minima`/`maxima` ficam None até a primeira resposta."""

    def __init__(self, local: str):
        self.local = local
        self.minima: float | None = None
        self.maxima: float | None = None
        self._parar = threading.Event()
        threading.Thread(target=self._rodar, daemon=True, name="clima").start()

    def _rodar(self) -> None:
        coords = None
        while not self._parar.is_set():
            try:
                coords = coords or coordenadas(self.local)
                dia = _json(PREVISAO, {"latitude": coords[0], "longitude": coords[1], "timezone": "auto",
                                       "daily": "temperature_2m_min,temperature_2m_max", "forecast_days": 1})["daily"]
                self.minima, self.maxima = dia["temperature_2m_min"][0], dia["temperature_2m_max"][0]
                espera = INTERVALO
            except (OSError, ValueError, KeyError, IndexError) as e:
                log.warning("clima: %s; tentando de novo em 5 min", e)
                espera = 5 * 60
            self._parar.wait(espera)

    def parar(self) -> None:
        self._parar.set()
