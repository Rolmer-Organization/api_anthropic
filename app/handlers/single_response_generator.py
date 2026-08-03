import json

import anthropic
from flask import jsonify

from app.services.anthropic_service import AnthropicService
from app.persistence.conversation_store import ConversationStore
from app.dtos.dtos import ChatRequest, ChatResult
from app.exceptions.exceptions import InvalidJsonResponseError
from app.exceptions.anthropic_error_translator import translate_anthropic_error
from app.handlers.chat_response_builder import ChatResponseBuilder

# Erros do SDK da Anthropic que a aplicacao sabe traduzir (ver
# anthropic_error_translator.py).
ANTHROPIC_TRANSLATABLE_ERRORS = (
    anthropic.BadRequestError,
    anthropic.APIConnectionError,
    anthropic.APIStatusError,
)


class SingleResponseGenerator:
    """Monta a resposta HTTP tradicional (sem streaming): chama a Anthropic
    com a conversa ja pronta, valida o JSON quando 'json_only' e pedido,
    persiste a troca e devolve o corpo da resposta.
    """

    def __init__(self, service: AnthropicService, store: ConversationStore):
        self.service = service
        self.store = store
        self.response_builder = ChatResponseBuilder()

    def generate(self, chat_request: ChatRequest, messages: list, max_tokens: int | None):
        result = self.call_service(
            messages,
            max_tokens,
            chat_request.preset_system_message,
            chat_request.json_only,
            chat_request.model,
        )

        parsed_json = None
        if chat_request.json_only:
            parsed_json = self.parse_json_result(result.text)

        self.persist_exchange(chat_request.session_id, chat_request.user_message, result.text)

        body = self.response_builder.build_json_response(
            chat_request.session_id, result, chat_request.preset_system_message, chat_request.json_only, parsed_json
        )
        return jsonify(body)

    def call_service(
        self,
        messages: list,
        max_tokens: int | None,
        preset_system_message: str | None,
        json_only: bool = False,
        model: str | None = None,
    ) -> ChatResult:
        """Chama o AnthropicService e traduz erros da API para excecoes de
        dominio (ver anthropic_error_translator.py). Devolve o ChatResult
        no sucesso.
        """
        try:
            return self.service.send_message(
                messages,
                max_tokens=max_tokens,
                preset_system_message=preset_system_message,
                json_only=json_only,
                model=model,
            )
        except ANTHROPIC_TRANSLATABLE_ERRORS as e:
            raise translate_anthropic_error(e) from e

    def parse_json_result(self, text: str):
        """Garante o requisito de 'json_only': faz o parse do texto devolvido
        pelo modelo e devolve o objeto Python correspondente (dict/list),
        nao a string crua.

        Isso importa porque a resposta HTTP final e montada com jsonify: se
        colocassemos a string crua no campo 'response', o Flask a serializaria
        como uma string com aspas escapadas (JSON dentro de JSON, tipo
        "{\\"a\\": 1}"). Usando o objeto ja parseado, 'response' vira JSON
        aninhado de verdade, sem escapes.

        A instrucao no system prompt torna o JSON provavel, mas nao garantido -
        quem garante e esse parse. Lanca InvalidJsonResponseError na falha;
        nesse caso o resultado nao e persistido (mesma regra do call_service:
        erro nao gera historico).
        """
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise InvalidJsonResponseError(
                "O modelo nao retornou um JSON valido para esta solicitacao. Tente novamente."
            ) from e

    def persist_exchange(self, session_id: str, user_message: str, assistant_text: str) -> None:
        """
        Persiste o par usuario/assistente somente apos o sucesso da chamada,
        garantindo que o historico nunca fique com mensagem sem resposta.
        """
        self.store.append_message(session_id, "user", user_message)
        self.store.append_message(session_id, "assistant", assistant_text)
