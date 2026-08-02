from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracao central da aplicacao, carregada das variaveis de
    ambiente e do arquivo .env. Campos sem valor default sao obrigatorios:
    se faltarem, a aplicacao falha na inicializacao com erro claro.
    """

    anthropic_api_key: str
    anthropic_model: str = "claude-opus-4-8"
    max_tokens: int = 1000

    # Preset de system prompt usado quando a request nao envia um valido.
    # Deve ser uma chave existente em SYSTEM_PRESETS (anthropic_service.py).
    default_system_preset: str = "default"

    host_redis_url: str = "redis://localhost:6379"
    redis_ttl_seconds: int = 3600

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # ignora variaveis do .env que nao sao campos desta classe
    )


settings = Settings()
