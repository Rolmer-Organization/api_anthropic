from flask import request, jsonify
from app.services.anthropic_service import AnthropicService
from app.persistence.conversation_store import ConversationStore
from app.dtos.dtos import ChatRequest
from app.dtos.chat_request_validator import ChatRequestValidator
from app.exceptions.exceptions import ChatError
from app.handlers.chat_orchestrator import ChatOrchestrator


class MessageHandler:

    def __init__(self, service: AnthropicService, store: ConversationStore):
        self.store = store
        self.orchestrator = ChatOrchestrator(service, store)
        self.request_validator = ChatRequestValidator()

    def handle_post(self):

        data = request.get_json(silent=True) or {}

        try:
            self.request_validator.validate(data)
            chat_request = ChatRequest.from_dict(data)
            return self.orchestrator.process(chat_request)
        except ChatError as e:
            return jsonify({"error": e.message}), e.status_code

    def handle_reset(self):
        """Zera o historico da sessao sem enviar nenhuma mensagem a Anthropic."""
        data = request.get_json(silent=True) or {}
        session_id = data.get("session_id")

        if not session_id:
            return jsonify({"error": "Campo 'session_id' e obrigatorio no corpo JSON da requisicao"}), 400

        self.store.clear_session(session_id)

        return jsonify({
            "session_id": session_id,
            "status": "sessao zerada",
        })
