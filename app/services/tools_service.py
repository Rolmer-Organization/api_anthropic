from typing import Any

# Declaracao de cada tool no formato esperado pelo parametro `tools` da
# Anthropic (client.messages.create(tools=[...])). As chaves ("calc",
# "weather", "orders") sao os mesmos values dos checkboxes em
# index.html - e o que chega no array `tools` da requisicao.
TOOL_DEFINITIONS: dict[str, dict[str, Any]] = {
    "calc": {
        "name": "calc",
        "description": (
            "Calculadora segura. Avalia uma expressao matematica (soma, "
            "subtracao, multiplicacao, divisao, parenteses) e devolve o "
            "resultado numerico. Nao executa codigo arbitrario."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Expressao matematica a ser calculada, ex: '2 + 2 * (3 - 1)'.",
                },
            },
            "required": ["expression"],
        },
    },
    "weather": {
        "name": "weather",
        "description": (
            "Homem do tempo. Devolve uma sugestão de atividade, basedada na previsao ou condicao climatica atual "
            "para uma localizacao informada."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "Cidade (e opcionalmente estado/pais) para consultar o clima, ex: 'Sao Paulo, BR'.",
                },
                "unit": {
                    "type": "string",
                    "enum": ["celsius", "fahrenheit"],
                    "description": "Unidade de temperatura desejada na resposta.",
                },
            },
            "required": ["location"],
        },
    },
    "orders": {
        "name": "orders",
        "description": (
            "Analista de pedidos. Consulta informacoes de um pedido "
            "(status, itens, entrega) a partir do identificador do pedido."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "Identificador do pedido a ser consultado.",
                },
                "question": {
                    "type": "string",
                    "description": "O que o usuario quer saber sobre o pedido, ex: 'quando chega'.",
                },
            },
            "required": ["order_id"],
        },
    },
}


class ToolsService:
    """Prepara a lista de tools enviada para a Anthropic a partir dos
    nomes de tools escolhidos pelo usuario na requisicao (checkboxes de
    index.html: calc, weather, orders).

    Fica em classe separada do AnthropicService porque a responsabilidade
    aqui e outra: traduzir "quais tools o usuario marcou" em "declaracoes
    de tool no formato da API", sem saber nada sobre chamada HTTP ao
    modelo.
    """

    def build(self, tools: list[str] | None) -> list[dict[str, Any]]:
        """Monta as declaracoes de tool a partir do array `tools` da
        requisicao.

        Nomes desconhecidos ou repetidos sao ignorados silenciosamente -
        quem define os nomes validos e o front-end (index.html), entao
        aqui so filtramos contra TOOL_DEFINITIONS em vez de validar e
        lancar erro.
        """
        if not tools:
            return []

        seen: set[str] = set()
        declarations: list[dict[str, Any]] = []

        for tool_name in tools:
            if tool_name in TOOL_DEFINITIONS and tool_name not in seen:
                seen.add(tool_name)
                declarations.append(TOOL_DEFINITIONS[tool_name])

        return declarations
