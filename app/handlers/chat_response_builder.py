from dataclasses import asdict

from app.dtos.dtos import ChatResult


class ChatResponseBuilder:
    """Monta o dicionario de resposta enviado ao cliente a partir de um
    ChatResult (a resposta bruta que veio do AnthropicService).

    Existe porque a resposta tradicional (JSON no corpo HTTP) e o evento
    final do streaming (SSE 'done') precisam basicamente dos mesmos dados -
    usage, stop_reason, session_id, preset_system_message etc. - so a forma
    de entrega muda. Sem esta classe, esse mesmo conjunto de campos ficava
    montado em dois lugares diferentes, com risco de um mudar sem o outro
    acompanhar.
    """

    def build_json_response(
        self,
        session_id: str,
        result: ChatResult,
        preset_system_message: str | None,
        json_only: bool = False,
        parsed_json=None,
    ) -> dict:
        """Corpo da resposta tradicional (POST /chat sem stream).

        Quando json_only e True, 'response' recebe o objeto ja parseado
        (parsed_json), nao a string crua - assim o Flask serializa como
        JSON aninhado de verdade, em vez de uma string com aspas escapadas.
        """
        body = self._base_body(session_id, result, preset_system_message)
        body["response"] = parsed_json if json_only else result.text
        return body

    def build_stream_done_event(
        self,
        session_id: str,
        result: ChatResult,
        preset_system_message: str | None,
    ) -> dict:
        """Corpo do evento SSE final ('done') do streaming.

        Nao tem campo 'response' porque o texto ja foi entregue aos poucos,
        nos eventos 'delta' anteriores a este.
        """
        body = self._base_body(session_id, result, preset_system_message)
        body["type"] = "done"
        return body

    def _base_body(self, session_id: str, result: ChatResult, preset_system_message: str | None) -> dict:
        """Campos comuns aos dois formatos: os dados do ChatResult (menos o
        texto, que cada formato posiciona de um jeito diferente) mais os
        dados da sessao.
        """
        body = asdict(result)
        body.pop("text")
        body["session_id"] = session_id
        body["preset_system_message"] = preset_system_message
        return body
