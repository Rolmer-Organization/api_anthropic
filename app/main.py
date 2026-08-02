from flask import Flask, render_template
from app.services.anthropic_service import AnthropicService
from app.persistence.conversation_store import ConversationStore
from app.handlers.message_handler import MessageHandler
from app.handlers.ui_config_handler import UiConfigHandler

app = Flask(__name__)

# instancia os objetos que serao usados para tratar as requisicoes HTTP.
service = AnthropicService()
store = ConversationStore()
handler = MessageHandler(service, store)
ui_config_handler = UiConfigHandler()

# Mapeia as rotas da API para os metodos do MessageHandler e do UiConfigHandler.
# Cada rota e um endpoint HTTP.
app.add_url_rule("/api/message", view_func=handler.handle_post, methods=["POST"])
app.add_url_rule("/api/session/reset", view_func=handler.handle_reset, methods=["POST"])
app.add_url_rule("/api/models", view_func=ui_config_handler.handle_list_models, methods=["GET"])
app.add_url_rule("/", view_func=lambda: render_template("index.html"))

# Roda o servidor Flask na porta 5000. O debug=True faz o servidor reiniciar automaticamente
if __name__ == "__main__":
    app.run(debug=True, port=5000)
