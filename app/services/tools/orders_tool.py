class OrdersTool:
    """Implementa a tool 'orders' (ver TOOL_DEFINITIONS em tools_service.py).

    Ainda nao tem integracao real (nao ha sistema de pedidos conectado
    nesta POC) - devolve dado simulado, mas passando pelo mesmo caminho
    (execute -> texto) que uma integracao real seguiria. Trocar o mock por
    uma chamada HTTP real no futuro nao muda nada fora deste metodo.
    """

    def execute(self, tool_input: dict) -> str:
        order_id = tool_input.get("order_id", "desconhecido")
        return (
            f"Pedido {order_id}: status 'em transporte', previsao de entrega em 3 dias uteis. "
            "(dado simulado - esta POC ainda nao tem integracao real com um sistema de pedidos)"
        )
