from flask import jsonify
from app.services.anthropic_service import MODEL_MAX_TOKENS


class UiConfigHandler:
    """Responsavel pelas requisicoes HTTP que expoem metadados e configuracoes
    para a interface grafica se montar (ex.: modelos disponiveis, presets).

    Nao tem nenhuma relacao com o fluxo de conversa - isso e trabalho do
    MessageHandler. Fica separado justamente para o MessageHandler nao
    acumular responsabilidades que nao sao sobre processar mensagens.
    """

    # Essa classe tem um metodo mapeado para rota HTTP no main.py:
    #     - handle_list_models: lista os modelos aceitos, para a UI montar o seletor de modelo

    def handle_list_models(self):
        """Lista os modelos aceitos pela API e o teto de max_tokens de cada um.

        A UI usa essa lista para montar o seletor de modelo - assim o front-end
        nao precisa duplicar o dict MODEL_MAX_TOKENS do anthropic_service.
        """
        models = [
            {"id": model_id, "max_tokens": max_tokens}
            for model_id, max_tokens in MODEL_MAX_TOKENS.items()
        ]
        return jsonify({"models": models})
