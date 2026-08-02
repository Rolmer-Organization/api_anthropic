import json
import redis
from app.configs.config import settings


class ConversationStore:
    """Responsavel por guardar e recuperar o historico de mensagens
    de cada sessao no Redis.

    Cada sessao vira uma lista no Redis com a chave 'chat:<session_id>'.
    Cada item da lista e um JSON no formato {"role": ..., "content": ...},
    o mesmo formato que a API da Anthropic espera no campo 'messages'.
    """

    def __init__(self):
        # decode_responses=True faz o Redis devolver str em vez de bytes
        self.redis = redis.Redis.from_url(
            settings.host_redis_url,
            decode_responses=True,
        )
        self.ttl_seconds = settings.redis_ttl_seconds

        # Fail-fast: valida a conexao na inicializacao, para a aplicacao
        # nao subir "saudavel" e so quebrar na primeira requisicao.
        try:
            self.redis.ping()
        except redis.ConnectionError as error:
            raise RuntimeError(
                f"Redis nao esta acessivel em '{settings.host_redis_url}'. "
                "Suba o Redis com 'docker compose up -d' (ou use o script run.ps1) "
                "e inicie a aplicacao novamente."
            ) from error

    def _key(self, session_id: str) -> str:
        return f"chat:{session_id}"

    def get_messages(self, session_id: str) -> list:
        """Recupera todo o historico da sessao, na ordem em que foi salvo."""
        raw_items = self.redis.lrange(self._key(session_id), 0, -1)
        return [json.loads(item) for item in raw_items]

    def append_message(self, session_id: str, role: str, content: str) -> None:
        """Adiciona uma mensagem ao final do historico da sessao e renova o TTL."""
        key = self._key(session_id)
        self.redis.rpush(key, json.dumps({"role": role, "content": content}))
        self.redis.expire(key, self.ttl_seconds)

    def clear_session(self, session_id: str) -> None:
        """Remove todo o historico da sessao do Redis, zerando o dialogo."""
        self.redis.delete(self._key(session_id))
