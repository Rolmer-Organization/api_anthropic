import json

import anthropic
from dataclasses import asdict
from flask import Response, jsonify, stream_with_context
from app.services.anthropic_service import AnthropicService, MODEL_MAX_TOKENS
from app.persistence.conversation_store import ConversationStore
from app.dtos.dtos import ChatRequest, ChatResult
from app.exceptions.exceptions import (
    AnthropicApiError,
    AnthropicConnectionError,
    AnthropicRequestError,
    InvalidJsonResponseError,
    ValidationError,
)


class MessageHandlerAuxiliar:
    """Metodos de apoio usados pelo MessageHandler para processar a requisicao:
    validacao, montagem da conversa, chamada ao AnthropicService, streaming
    (SSE) e montagem da resposta.

    Nao mapeia nenhuma rota HTTP - isso e responsabilidade do MessageHandler,
    que delega o trabalho para esta classe.

    Falhas sao sinalizadas lancando excecoes de exceptions.py (ChatError e
    subclasses), nao devolvendo tuplas (resultado, erro) com jsonify - quem
    converte a excecao em resposta HTTP e o MessageHandler, no limite da
    aplicacao. Excecao e o caso do streaming: o gerador (_stream_events) ja
    mandou o status 200 quando um erro pode acontecer, entao ali o erro vira
    um evento SSE em vez de propagar.
    """

    def __init__(self, service: AnthropicService, store: ConversationStore):
        self.service = service
        self.store = store

    def process(self, chat_request: ChatRequest):
        """Orquestra o fluxo completo de POST /chat a partir de um ChatRequest
        ja validado:
            - zera a sessao, se pedido
            - monta a conversa
            - infere max_tokens a partir do modelo escolhido, se o cliente nao pediu um valor
            - chama a Anthropic (ou inicia o streaming)
            - persiste e responde

        O MessageHandler so precisa validar o corpo da requisicao, montar o
        ChatRequest e chamar este metodo.
        """
        if chat_request.reset:
            self.store.clear_session(chat_request.session_id)

        messages = self.build_conversation(chat_request.session_id, chat_request.user_message)

        # - o cliente sempre escolhe o modelo; max_tokens e opcional
        # - quando o cliente nao informa max_tokens, a aplicacao infere o teto
        #   do proprio modelo escolhido (MODEL_MAX_TOKENS), em vez de usar um
        #   valor fixo do config que nao tem relacao com o modelo
        max_tokens = chat_request.max_tokens
        if max_tokens is None:
            max_tokens = MODEL_MAX_TOKENS[chat_request.model]

        if chat_request.stream:
            return self.stream_response(
                chat_request.session_id,
                chat_request.user_message,
                messages,
                max_tokens,
                chat_request.preset_system_message,
                chat_request.model,
            )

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

        return self.build_response(
            chat_request.session_id, result, chat_request.preset_system_message, chat_request.json_only, parsed_json
        )

    def validate_request(self, data: dict) -> None:
        """Valida o corpo da requisicao. Lanca ValidationError com a mensagem
        adequada quando algo esta invalido; nao devolve nada quando os dados
        sao validos.
        """
        if not data.get("message"):
            raise ValidationError("Campo 'message' e obrigatorio no corpo JSON da requisicao")
        if not data.get("session_id"):
            raise ValidationError("Campo 'session_id' e obrigatorio no corpo JSON da requisicao")

        # - o modelo sempre e escolhido pelo cliente, sem valor padrao no config
        # - so aceitamos modelos com teto de max_tokens conhecido (MODEL_MAX_TOKENS),
        #   porque e esse teto que valida o max_tokens pedido logo abaixo
        model = data.get("model")
        if not model:
            raise ValidationError("Campo 'model' e obrigatorio no corpo JSON da requisicao")
        if model not in MODEL_MAX_TOKENS:
            raise ValidationError(f"Campo 'model' invalido. Valores validos: {', '.join(MODEL_MAX_TOKENS)}")

        # - Escolhi definir max_tokens como opcional, porque o AnthropicService ja tem um valor padrao no config.
        # - quando max_tokens e ausente, o AnthropicService usa o  valor do config
        # - bool é subclasse de int em Python, entao precisa ser rejeitado explicitamente
        # - quando presente, precisa ficar abaixo do teto do modelo escolhido (MODEL_MAX_TOKENS)
        max_tokens = data.get("max_tokens")
        if max_tokens is not None:
            if isinstance(max_tokens, bool) or not isinstance(max_tokens, int):
                raise ValidationError("Campo 'max_tokens' deve ser um numero inteiro")
            if max_tokens < 1:
                raise ValidationError("Campo 'max_tokens' deve ser maior que zero")
            model_ceiling = MODEL_MAX_TOKENS[model]
            if max_tokens >= model_ceiling:
                raise ValidationError(
                    f"Campo 'max_tokens' deve ser menor que o teto do modelo '{model}' ({model_ceiling})"
                )

        # - stream, reset e json_only sao flags opcionais; quando presentes, precisam ser boolean
        # - JSON tem tipo boolean nativo (true/false), entao nao aceitamos "true" como string
        for flag in ("stream", "reset", "json_only"):
            if flag in data and not isinstance(data.get(flag), bool):
                raise ValidationError(f"Campo '{flag}' deve ser boolean (true ou false)")

        # - json_only garante que a resposta e um JSON valido, validado no servidor antes
        #   de responder - isso so e possivel com a resposta completa em maos, entao nao
        #   da pra combinar com stream (o texto chega em pedacos, sem chance de validar
        #   antes de comecar a enviar ao cliente)
        if bool(data.get("json_only", False)) and bool(data.get("stream", False)):
            raise ValidationError("Os campos 'json_only' e 'stream' nao podem ser usados juntos")

    def build_conversation(self, session_id: str, user_message: str) -> list:
        """Monta a conversa em memoria
        - historico do papo no Redis + mensagem nova (dessa chamada)
        - não grava nada, por enquanto - a persistencia so acontece apos o sucesso total
        """
        messages = self.store.get_messages(session_id)
        messages.append({"role": "user", "content": user_message})
        return messages

    def call_service(
        self,
        messages: list,
        max_tokens: int | None,
        preset_system_message: str | None,
        json_only: bool = False,
        model: str | None = None,
    ) -> ChatResult:
        """Chama o AnthropicService e traduz erros da API para excecoes de
        dominio (exceptions.py). Devolve o ChatResult no sucesso.
        """
        try:
            return self.service.send_message(
                messages,
                max_tokens=max_tokens,
                preset_system_message=preset_system_message,
                json_only=json_only,
                model=model,
            )
        except anthropic.BadRequestError as e:
            # Requisicao invalida - ex: max_tokens acima do limite do modelo
            raise AnthropicRequestError(f"Requisicao rejeitada pela API da Anthropic: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise AnthropicConnectionError("Falha de conexao com a API da Anthropic. Tente novamente") from e
        except anthropic.APIStatusError as e:
            raise AnthropicApiError(f"Erro na API da Anthropic (status {e.status_code}). Tente novamente") from e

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
        nesse caso o handler nao persiste a troca (mesma regra do
        call_service: erro nao gera historico).
        """
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise InvalidJsonResponseError(
                "O modelo nao retornou um JSON valido para esta solicitacao. Tente novamente."
            ) from e

    def stream_response(
        self,
        session_id: str,
        user_message: str,
        messages: list,
        max_tokens: int | None,
        preset_system_message: str | None,
        model: str | None = None,
    ):
        """Monta a resposta HTTP em modo streaming (Server-Sent Events).

        stream_with_context mantem o contexto de requisicao do Flask vivo
        enquanto o generator produz eventos - sem ele, o Flask encerraria o
        contexto assim que o handler retornasse, antes do stream terminar.
        """
        generator = self._stream_events(
            session_id, user_message, messages, max_tokens, preset_system_message, model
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
    ):
        """Generator que converte os eventos do service em linhas SSE.

        Protocolo enviado ao cliente (um JSON por evento):
            - {"type": "delta", "text": "..."}  -> pedaco de texto gerado
            - {"type": "done", ...}             -> fim; inclui usage, stop_reason etc.
            - {"type": "error", "error": "..."} -> falha durante o stream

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
            ):
                event_type = event.get("type")
                if event_type == "text":
                    yield self._sse({"type": "delta", "text": event["text"]})
                    continue
                if event_type != "result":
                    raise ValueError(f"Evento inesperado do AnthropicService: {event!r}")

                # Evento final: persiste e envia os metadados ao cliente
                result = event["result"]
                self.persist_exchange(session_id, user_message, result.text)

                body = asdict(result)
                body.pop("text")  # o texto ja foi entregue nos deltas
                body["type"] = "done"
                body["session_id"] = session_id
                body["preset_system_message"] = preset_system_message
                yield self._sse(body)

        except anthropic.BadRequestError as e:
            yield self._sse({"type": "error", "error": f"Requisicao rejeitada pela API da Anthropic: {e.message}"})
        except anthropic.APIConnectionError:
            yield self._sse({"type": "error", "error": "Falha de conexao com a API da Anthropic. Tente novamente"})
        except anthropic.APIStatusError as e:
            yield self._sse({"type": "error", "error": f"Erro na API da Anthropic (status {e.status_code}). Tente novamente"})
        except Exception:
            # Ultimo recurso: qualquer falha nao prevista acima (ex: evento
            # com formato inesperado) tambem vira um evento de erro, nunca
            # uma conexao que trava sem nenhuma resposta pro cliente.
            yield self._sse({"type": "error", "error": "Erro inesperado ao processar a resposta do modelo. Tente novamente."})

    def _sse(self, payload: dict) -> str:
        """Formata um dict como evento SSE: linha 'data: <json>' + linha em branco.

        O json.dumps tambem garante que quebras de linha dentro do texto
        virem '\\n' escapado - obrigatorio, porque no protocolo SSE uma
        linha em branco significa 'fim do evento'.
        """
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    def persist_exchange(self, session_id: str, user_message: str, assistant_text: str) -> None:
        """
        Persiste o par usuario/assistente somente apos o sucesso da chamada,
        garantindo que o historico nunca fique com mensagem sem resposta.
        """
        self.store.append_message(session_id, "user", user_message)
        self.store.append_message(session_id, "assistant", assistant_text)

    def build_response(
        self,
        session_id: str,
        result: ChatResult,
        preset_system_message: str | None,
        json_only: bool = False,
        parsed_json=None,
    ):
        """
        Monta o JSON de resposta devolvido ao cliente a partir do DTO.
            - asdict converte o dataclass (incluindo o Usage aninhado) em dict
            - serializavel; o campo text vira "response" no corpo HTTP.

        Quando json_only e True, 'response' recebe o objeto ja parseado
        (parsed_json), nao a string crua - assim o Flask serializa como JSON
        aninhado de verdade, em vez de uma string com aspas escapadas.

        Esse e o unico ponto (alem de _sse) onde a classe monta resposta -
        aqui o jsonify e legitimo porque e sucesso de verdade sendo
        serializado, nao sinalizacao de erro (essa virou excecao).
        """
        body = asdict(result)
        raw_text = body.pop("text")
        body["response"] = parsed_json if json_only else raw_text
        body["session_id"] = session_id
        body["preset_system_message"] = preset_system_message
        return jsonify(body)
