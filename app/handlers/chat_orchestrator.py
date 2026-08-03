from app.configs.models import MODEL_MAX_TOKENS
from app.services.anthropic_service import AnthropicService
from app.persistence.conversation_store import ConversationStore
from app.dtos.dtos import ChatRequest
from app.handlers.single_response_generator import SingleResponseGenerator
from app.handlers.stream_response_generator import StreamResponseGenerator


class ChatOrchestrator:
    # Decide o formato da resposta (stream ou nao) e prepara o que e comum
    # aos dois: reset de sessao, historico da conversa e max_tokens.
    #
    # A parte especifica de cada formato - chamar o service, tratar erro,
    # persistir a troca e montar o corpo da resposta - fica em
    # SingleResponseGenerator e StreamResponseGenerator. Essa classe so
    # decide qual dos dois usar.

    def __init__(self, service: AnthropicService, store: ConversationStore):
        self.store = store
        self.single_response_generator = SingleResponseGenerator(service, store)
        self.stream_response_generator = StreamResponseGenerator(service, store)

    def process(self, chat_request: ChatRequest):

        if chat_request.reset:
            self.store.clear_session(chat_request.session_id)

        messages = self.build_conversation(chat_request.session_id, chat_request.user_message)

        max_tokens = chat_request.max_tokens
        if max_tokens is None:
            max_tokens = MODEL_MAX_TOKENS[chat_request.model]

        if chat_request.stream:
            return self.stream_response_generator.generate(chat_request, messages, max_tokens)

        return self.single_response_generator.generate(chat_request, messages, max_tokens)

    def build_conversation(self, session_id: str, user_message: str) -> list:
        """Monta a conversa em memoria
        - historico do papo no Redis + mensagem nova (dessa chamada)
        - não grava nada, por enquanto - a persistencia so acontece apos o sucesso total
        """
        messages = self.store.get_messages(session_id)
        messages.append({"role": "user", "content": user_message})
        return messages
