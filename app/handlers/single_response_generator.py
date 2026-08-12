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

    def __init__(self, service: AnthropicService, store: ConversationStore):
        self.service = service
        self.store = store
        self.response_builder = ChatResponseBuilder()

    def generate(self, chat_request: ChatRequest, messages: list, max_tokens: int | None, tools: list | None = None):
        result = self.call_service(
            messages,
            max_tokens,
            chat_request.preset_system_message,
            chat_request.json_only,
            chat_request.model,
            tools,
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
        tools: list | None = None,
    ) -> ChatResult:
        try:
            return self.service.send_message(
                messages,
                max_tokens=max_tokens,
                preset_system_message=preset_system_message,
                json_only=json_only,
                model=model,
                tools=tools,
            )
        except ANTHROPIC_TRANSLATABLE_ERRORS as e:
            raise translate_anthropic_error(e) from e

    def parse_json_result(self, text: str):

        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise InvalidJsonResponseError(
                "O modelo nao retornou um JSON valido para esta solicitacao. Tente novamente."
            ) from e

    def persist_exchange(self, session_id: str, user_message: str, assistant_text: str) -> None:
        self.store.append_message(session_id, "user", user_message)
        self.store.append_message(session_id, "assistant", assistant_text)
