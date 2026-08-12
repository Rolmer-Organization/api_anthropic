import httpx

# Open-Meteo: site publico de previsao do tempo, sem necessidade de API
# key, usado aqui so para fins de aprendizado nesta POC.
#   - geocoding: converte o nome do local (texto livre) em lat/long
#   - forecast:  devolve a previsao do dia (temperatura maxima e
#     probabilidade de chuva) para essas coordenadas
_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Acima de qual probabilidade (%) de chuva a previsao do dia e considerada
# "com previsao de chuva". O enunciado nao definiu um numero exato - 50%
# foi escolhido como "mais provavel chover do que nao", pra nao classificar
# como dia de chuva uma previsao de 5% de chance.
_RAIN_PROBABILITY_THRESHOLD = 50

# Os dois cortes de temperatura usados por _classify. So dois limiares,
# em vez dos quatro soltos do enunciado original (20, 21, 31 e 32), o que
# elimina tanto a sobreposicao entre "piquenique" e "praia" (31-32 graus
# batia nas duas ao mesmo tempo) quanto o buraco de "sem chuva e frio"
# (nao tinha resultado nenhum).
_COLD_THRESHOLD = 20   # temp <= 20 -> dia frio, com ou sem chuva
_HOT_THRESHOLD = 31    # temp > 31 e sem chuva -> dia de praia

_REQUEST_TIMEOUT_SECONDS = 10


class WeatherTool:
    """Implementa a tool 'weather' (ver TOOL_DEFINITIONS em tools_service.py).

    Busca a previsao do dia para o local pedido no Open-Meteo e classifica
    o dia combinando temperatura maxima prevista e probabilidade de chuva.
    A escala e uma particao completa da reta de temperaturas - toda
    combinacao (temperatura, chuva) cai em exatamente uma faixa, sem
    sobreposicao e sem buraco:

      - temp <= 20                              -> "dia de ver TV"
      - temp > 20, com chuva                    -> "dia de faxina"
      - temp > 20, sem chuva, temp <= 31         -> "dia de piquenique"
      - temp > 31, sem chuva                     -> "dia de praia"
    """

    def execute(self, tool_input: dict) -> str:
        location = tool_input.get("location", "").strip()
        if not location:
            raise ValueError("nenhuma localizacao informada.")

        latitude, longitude, _ = self._geocode(location)
        temperature, rain_probability = self._fetch_forecast(latitude, longitude)

        return self._classify(temperature, rain_probability)

    def _geocode(self, location: str) -> tuple[float, float, str]:
        """Converte um nome de local em texto livre (ex: 'Sao Paulo, BR')
        em coordenadas, usando a API de geocoding do Open-Meteo.

        A API so entende o nome da cidade em `name` - mandar "Sao Paulo, BR"
        inteiro (formato sugerido no input_schema da tool) nao retorna
        resultado nenhum, entao so a parte antes da primeira virgula e usada.
        """
        city = location.split(",")[0].strip()
        response = httpx.get(
            _GEOCODING_URL,
            params={"name": city, "count": 1, "language": "pt", "format": "json"},
            timeout=_REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        results = response.json().get("results") or []
        if not results:
            raise ValueError(f"local nao encontrado: {location!r}")

        first = results[0]
        return first["latitude"], first["longitude"], first.get("name", location)

    def _fetch_forecast(self, latitude: float, longitude: float) -> tuple[float, float]:
        """Busca a previsao do dia atual (temperatura maxima e
        probabilidade de chuva) para as coordenadas informadas.
        """
        response = httpx.get(
            _FORECAST_URL,
            params={
                "latitude": latitude,
                "longitude": longitude,
                "daily": "temperature_2m_max,precipitation_probability_max",
                "forecast_days": 1,
                "timezone": "auto",
            },
            timeout=_REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        daily = response.json().get("daily") or {}
        temperatures = daily.get("temperature_2m_max") or []
        rain_probabilities = daily.get("precipitation_probability_max") or []
        if not temperatures or not rain_probabilities:
            raise ValueError("previsao indisponivel para esse local.")

        return temperatures[0], rain_probabilities[0]

    def _classify(self, temperature: float, rain_probability: float) -> str:
        vai_chover = rain_probability >= _RAIN_PROBABILITY_THRESHOLD

        if temperature <= _COLD_THRESHOLD:
            return "dia de ver TV"
        if vai_chover:
            return "dia de faxina"
        if temperature > _HOT_THRESHOLD:
            return "dia de praia"
        return "dia de piquenique"
