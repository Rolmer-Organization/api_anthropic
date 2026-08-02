from flask import request, jsonify
from app.services.anthropic_service import AnthropicService
from app.persistence.conversation_store import ConversationStore
from app.dtos.dtos import ChatRequest
from app.exceptions.exceptions import ChatError
from app.handlers.message_handler_auxiliar import MessageHandlerAuxiliar


class MessageHandler:
    """Responsavel pela requisicao HTTP: le o corpo, valida os dados
    e monta a resposta.
    Nao sabe como a Anthropic e chamada por dentro -
    isso e trabalho do AnthropicService. Tambem nao sabe como o historico
    e persistido - isso e trabalho do ConversationStore.

    As etapas do fluxo (validar, montar conversa, chamar a Anthropic,
    montar resposta, streaming etc.) ficam no MessageHandlerAuxiliar - esta
    classe so orquestra e mapeia as rotas HTTP.
    """

    def __init__(self, service: AnthropicService, store: ConversationStore):
        self.store = store
        self.auxiliar = MessageHandlerAuxiliar(service, store)

    # Essa classe tem dois metodos que sao mapeados para rotas HTTP no main.py:
    #     - handle_post: recebe uma mensagem do usuario, envia para a Anthropic e devolve a resposta
    #     - handle_reset: zera o historico da sessao sem enviar nenhuma mensagem

    def handle_post(self):
        """Valida o corpo da requisicao, monta o ChatRequest e delega todo o
        resto do fluxo (montar conversa, chamar a Anthropic, persistir e
        responder) para o MessageHandlerAuxiliar.

        O MessageHandlerAuxiliar sinaliza falha lancando ChatError (ou uma
        subclasse) - aqui, no limite HTTP da aplicacao, e o unico lugar que
        converte isso em jsonify(...) com o status code correto.
        """
        data = request.get_json(silent=True) or {}

        try:
            self.auxiliar.validate_request(data)
            chat_request = ChatRequest.from_dict(data)
            return self.auxiliar.process(chat_request)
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
