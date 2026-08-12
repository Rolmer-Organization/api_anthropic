import anthropic
from flask import Response, stream_with_context

from app.services.anthropic_service import AnthropicService
from app.persistence.conversation_store import ConversationStore
from app.dtos.dtos import ChatRequest
from app.exceptions.exceptions import ChatError
from app.exceptions.anthropic_error_translator import translate_anthropic_error
from app.handlers.chat_response_builder import ChatResponseBuilder
from app.handlers.sse_formatter import format_sse_event

# Erros do SDK da Anthropic que a aplicacao sabe traduzir (ver
# anthropic_error_translator.py).
ANTHROPIC_TRANSLATABLE_ERRORS = (
    anthropic.BadRequestError,
    anthropic.APIConnectionError,
    anthropic.APIStatusError,
)


class StreamResponseGenerator:
    """Monta a resposta HTTP em modo streaming (Server-Sent Events): chama a
    Anthropic com a conversa ja pronta e converte os eventos do service em
    linhas SSE, persistindo a troca no evento final.
    """

    def __init__(self, service: AnthropicService, store: ConversationStore):
        self.service = service
        self.store = store
        self.response_builder = ChatResponseBuilder()

    def generate(self, chat_request: ChatRequest, messages: list, max_tokens: int | None, tools: list | None = None):
        """
        stream_with_context mantem o contexto de requisicao do Flask vivo
        enquanto o generator produz eventos - sem ele, o Flask encerraria o
        contexto assim que o handler retornasse, antes do stream terminar.
        """
        generator = self._stream_events(
            chat_request.session_id,
            chat_request.user_message,
            messages,
            max_tokens,
            chat_request.preset_system_message,
            chat_request.model,
            tools,
        )
        return Response(stream_with_context(generator), mimetype="text/event-stream")

    def _stream_events(
        self,
        session_id: str,
        user_message: str,
        messages: list,
        max_tokens: int | None,
        preset_system_message: str | None,
        model: str | None = None,
        tools: list | None = None,
    ):
        """Generator que converte os eventos do service em linhas SSE.

        Protocolo enviado ao cliente (um JSON por evento):
            - {"type": "delta", "text": "..."}            -> pedaco de texto gerado
            - {"type": "tool_use", "name", "input"}       -> modelo pediu para chamar uma tool
            - {"type": "tool_result", "name", "output"}   -> resultado que a tool devolveu
            - {"type": "done", ...}                       -> fim; inclui usage, stop_reason etc.
            - {"type": "error", "error": "..."}           -> falha durante o stream

        Detalhe importante: como o corpo e enviado aos poucos, o status 200
        e os headers ja foram mandados quando um erro acontece. Nao da mais
        para responder 400/502 - por isso qualquer erro (da API da Anthropic
        ou inesperado) vira um evento "error" dentro do proprio stream, em
        vez de propagar como excecao - o except Exception no final cobre
        inclusive um evento com formato que o service nunca deveria mandar
        (ver o ValueError abaixo), pra nunca deixar a conexao travada sem
        resposta nenhuma.

        A persistencia no Redis acontece so no evento final, com o texto
        completo - mesma regra do fluxo sem stream: nunca gravar mensagem
        sem resposta. Se o cliente desconectar no meio, nada e persistido.
        """
        try:
            for event in self.service.stream_message(
                messages,
                max_tokens=max_tokens,
                preset_system_message=preset_system_message,
                model=model,
                tools=tools,
            ):
                event_type = event.get("type")
                if event_type == "text":
                    yield format_sse_event({"type": "delta", "text": event["text"]})
                    continue
                if event_type == "tool_use":
                    yield format_sse_event({"type": "tool_use", "name": event["name"], "input": event["input"]})
                    continue
                if event_type == "tool_result":
                    yield format_sse_event({"type": "tool_result", "name": event["name"], "output": event["output"]})
                    continue
                if event_type != "result":
                    raise ValueError(f"Evento inesperado do AnthropicService: {event!r}")

                # Evento final: persiste e envia os metadados ao cliente
                result = event["result"]
                self.persist_exchange(session_id, user_message, result.text)

                body = self.response_builder.build_stream_done_event(session_id, result, preset_system_message)
                yield format_sse_event(body)

        except ANTHROPIC_TRANSLATABLE_ERRORS as e:
            translated_error = translate_anthropic_error(e)
            yield format_sse_event({"type": "error", "error": translated_error.message})
        except ChatError as e:
            yield format_sse_event({"type": "error", "error": e.message})
        except Exception:
            # Ultimo recurso: qualquer falha nao prevista acima (ex: evento
            # com formato inesperado) tambem vira um evento de erro, nunca
            # uma conexao que trava sem nenhuma resposta pro cliente.
            yield format_sse_event(
                {"type": "error", "error": "Erro inesperado ao processar a resposta do modelo. Tente novamente."}
            )

    def persist_exchange(self, session_id: str, user_message: str, assistant_text: str) -> None:
        """
        Persiste o par usuario/assistente somente apos o sucesso da chamada,
        garantindo que o historico nunca fique com mensagem sem resposta.
        """
        self.store.append_message(session_id, "user", user_message)
        self.store.append_message(session_id, "assistant", assistant_text)
