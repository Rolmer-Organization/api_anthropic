class ChatError(Exception):
    """Erro de dominio do fluxo de chat, sempre com um status HTTP associado.

    Os metodos do MessageHandlerAuxiliar sinalizam falha lancando uma
    excecao dessas, em vez de devolver tuplas (resultado, erro) montadas
    com jsonify. Isso tira o Flask de dentro da classe: ela vira testavel
    sem contexto de aplicacao, e quem converte a excecao em jsonify(...) e
    o handler HTTP, no limite da aplicacao (MessageHandler.handle_post).
    """

    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ValidationError(ChatError):
    """Corpo da requisicao invalido (campo ausente, tipo errado etc)."""

    def __init__(self, message: str):
        super().__init__(message, 400)


class AnthropicRequestError(ChatError):
    """A Anthropic rejeitou a requisicao - ex: max_tokens acima do limite do modelo."""

    def __init__(self, message: str):
        super().__init__(message, 400)


class AnthropicConnectionError(ChatError):
    """Falha de rede ao tentar falar com a API da Anthropic."""

    def __init__(self, message: str):
        super().__init__(message, 503)


class AnthropicApiError(ChatError):
    """Erro na API da Anthropic que nao e nem BadRequest nem falha de conexao."""

    def __init__(self, message: str):
        super().__init__(message, 502)


class InvalidJsonResponseError(ChatError):
    """O modelo nao devolveu um JSON valido quando json_only foi pedido."""

    def __init__(self, message: str):
        super().__init__(message, 502)


class ToolLoopLimitExceededError(ChatError):
    """O modelo pediu tool_use rodadas demais seguidas para a mesma
    mensagem, sem nunca chegar numa resposta final.

    E uma trava de seguranca do AnthropicService (ver MAX_TOOL_LOOP_ITERATIONS
    em anthropic_service.py), nao um erro devolvido pela API - por isso usa
    502 (mesmo status de AnthropicApiError): do ponto de vista do cliente,
    o efeito e o mesmo, a conversa com o modelo nao terminou normalmente.
    """

    def __init__(self, message: str):
        super().__init__(message, 502)
