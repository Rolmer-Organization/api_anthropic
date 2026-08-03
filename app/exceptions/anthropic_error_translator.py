import anthropic

from app.exceptions.exceptions import (
    AnthropicApiError,
    AnthropicConnectionError,
    AnthropicRequestError,
    ChatError,
)


def translate_anthropic_error(error: Exception) -> ChatError:
    """Traduz uma excecao do SDK da Anthropic para a excecao de dominio
    (ChatError) correspondente.

    Usada tanto pelo SingleResponseGenerator quanto pelo
    StreamResponseGenerator - os dois capturam os mesmos tipos de erro do
    SDK, mas fazem coisas diferentes com a excecao traduzida (um levanta,
    o outro manda como evento SSE). A traducao em si, porem, e sempre a
    mesma - por isso vive num unico lugar, em vez de duplicada nos dois.

    IMPORTANTE: BadRequestError e uma subclasse de APIStatusError no SDK da
    Anthropic, entao a checagem mais especifica precisa vir antes da mais
    generica.
    """
    if isinstance(error, anthropic.BadRequestError):
        return AnthropicRequestError(f"Requisicao rejeitada pela API da Anthropic: {error.message}")
    if isinstance(error, anthropic.APIConnectionError):
        return AnthropicConnectionError("Falha de conexao com a API da Anthropic. Tente novamente")
    if isinstance(error, anthropic.APIStatusError):
        return AnthropicApiError(f"Erro na API da Anthropic (status {error.status_code}). Tente novamente")

    # So chega aqui se for chamada com um tipo de erro que os pontos de
    # chamada nao deveriam estar capturando - re-lanca sem alterar, em vez
    # de mascarar um erro que esta funcao nao sabe traduzir.
    raise error
