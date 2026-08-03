# Modelos aceitos pela API da Anthropic e o teto de max_tokens (output) de
# cada um.
#
# Fica em configs/ - separado do AnthropicService e do handler de chat -
# porque duas partes independentes da aplicacao precisam dele:
#   - ChatRequest.validate (app/dtos/dtos.py), pra checar se o modelo pedido
#     e conhecido e se o max_tokens pedido cabe no teto do modelo;
#   - UiConfigHandler, pra expor a lista de modelos e a UI montar o seletor.
# Colocar a constante aqui evita que uma dessas partes precise importar da
# outra so por causa dela.
MODEL_MAX_TOKENS = {
    "claude-opus-5": 128_000,
    "claude-sonnet-5": 128_000,
    "claude-haiku-4-5": 64_000,
    "claude-opus-4-8": 128_000,
    "claude-opus-4-7": 128_000,
    "claude-opus-4-6": 128_000,
    "claude-sonnet-4-6": 128_000,
    "claude-fable-5": 128_000,
}
