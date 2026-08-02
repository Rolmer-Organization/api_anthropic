from pathlib import Path

from anthropic import Anthropic
from app.configs.config import settings
from app.dtos.dtos import ChatResult, Usage

# Mapeia o nome do preset (recebido na requisicao) para o arquivo markdown
# que contem o texto do system prompt. Versionar o arquivo no nome (v1)
# permite evoluir os prompts sem perder as versoes anteriores.
SYSTEM_PRESETS = {

    "default":  "prompts/default.v1.md",
    "general":  "prompts/general_subject.md",
    "reviewer": "prompts/reviewer.v1.md",
    "tutor":    "prompts/tutor.v1.md",
    "resumo":   "prompts/resumo.v1.md",
}


# Mapeia cada modelo aceito pela API para o seu teto de max_tokens (output).
# Usado na validacao da requisicao: o cliente sempre informa o modelo, e o
# max_tokens que ele pedir precisa ficar abaixo do teto do modelo escolhido.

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

# Instrucao anexada ao system prompt quando o cliente pede json_only=true.
# So torna o JSON provavel - quem garante e a validacao no MessageHandler
# (_validate_json_result), que confere com json.loads antes de responder.
JSON_ONLY_INSTRUCTION = (
    "A partir de agora, responda usando somente um JSON valido: sem texto "
    "antes ou depois, sem blocos de codigo markdown (```), sem explicacoes "
    "adicionais. A resposta inteira deve ser um unico objeto JSON parseavel."
)

class AnthropicService:
    # Responsavel por toda a comunicacao com a API da Anthropic.
    # Nao sabe nada sobre HTTP, Flask ou requisicoes - apenas recebe
    # uma mensagem de texto e devolve a resposta do modelo.

    def __init__(self):
        self.client = Anthropic(api_key=settings.anthropic_api_key)
        self.model = settings.anthropic_model
        self.max_tokens = settings.max_tokens

        # Fail-fast: se o preset default do config nao existe no mapa,
        # a aplicacao quebra na inicializacao com mensagem clara, em vez
        # de estourar KeyError na primeira requisicao.
        if settings.default_system_preset not in SYSTEM_PRESETS:
            raise RuntimeError(
                f"DEFAULT_SYSTEM_PRESET='{settings.default_system_preset}' nao existe. "
                f"Valores validos: {', '.join(SYSTEM_PRESETS)}"
            )
        self.default_system_preset = settings.default_system_preset

    def send_message(
        self,
        messages: list,
        max_tokens: int | None = None,
        preset_system_message: str | None = None,
        json_only: bool = False,
        model: str | None = None,
    ) -> ChatResult:
        """Recebe a conversa completa (historico + mensagem nova) no formato
        [{"role": "user"|"assistant", "content": "..."}] e devolve a resposta
        junto com os metadados retornados pela Anthropic (stop_reason, usage etc.).

        max_tokens e opcional - quando None, usa o valor definido no config.
        preset_system_message escolhe o system prompt (ver SYSTEM_PRESETS);
        qualquer valor invalido, nulo ou ausente cai no prompt default.
        json_only, quando True, anexa a instrucao de resposta-somente-JSON
        ao system prompt (ver _load_system_prompt) - quem valida de fato o
        resultado e o MessageHandler, depois que a resposta completa chega.
        model e opcional - quando None, usa o valor definido no config; a
        requisicao HTTP sempre informa o modelo (ver MessageHandlerAuxiliar).
        """
        response = self.client.messages.create(
            model=model if model is not None else self.model,
            max_tokens=max_tokens if max_tokens is not None else self.max_tokens,
            system=self._load_system_prompt(preset_system_message, json_only),
            messages=self._apply_message_cache(messages)
        )

        # content e uma lista de blocos - extrai o texto verificando o tipo
        text = next((b.text for b in response.content if b.type == "text"), "")

        return self._build_result(text, response)

    def stream_message(
        self,
        messages: list,
        max_tokens: int | None = None,
        preset_system_message: str | None = None,
        model: str | None = None,
    ):
        """Versao streaming do send_message: e um generator.

        Em vez de esperar a resposta completa, produz eventos conforme o
        modelo gera o texto:
            - {"type": "text", "text": "..."} para cada pedaco de texto
            - {"type": "result", "result": ChatResult} uma unica vez, no final,
              com o texto completo e os metadados (usage, stop_reason etc.)

        O SDK cuida do protocolo de streaming da Anthropic; aqui so
        percorremos stream.text_stream e, ao final, pegamos a mensagem
        acumulada com get_final_message().
        """
        with self.client.messages.stream(
            model=model if model is not None else self.model,
            max_tokens=max_tokens if max_tokens is not None else self.max_tokens,
            system=self._load_system_prompt(preset_system_message),
            messages=self._apply_message_cache(messages),
        ) as stream:
            for text_chunk in stream.text_stream:
                yield {"type": "text", "text": text_chunk}
            final_message = stream.get_final_message()

        text = next((b.text for b in final_message.content if b.type == "text"), "")
        yield {"type": "result", "result": self._build_result(text, final_message)}

    def _load_system_prompt(self, preset_system_message: str | None, json_only: bool = False) -> list:
        """Resolve o preset para o arquivo correspondente e devolve o conteudo
        no formato de blocos que o campo 'system' aceita, com cache_control.

        Presets desconhecidos, nulos ou ausentes caem no arquivo default -
        a API nunca rejeita a requisicao por causa do preset.
        Os caminhos sao relativos a pasta deste arquivo, entao funciona
        independente do diretorio de onde a aplicacao foi iniciada.

        Quando json_only e True, um segundo bloco com a instrucao de
        resposta-somente-JSON e anexado apos o preset - isso cria uma
        entrada de cache propria para essa variante, sem invalidar o cache
        das chamadas sem json_only (que continuam com o preset sozinho).

        O cache_control marca o ultimo bloco como ponto de cache (prefix
        caching): a primeira chamada grava o prefixo no cache da Anthropic e
        as seguintes, com a mesma combinacao de preset + json_only, leem de
        la com custo reduzido. O resultado aparece na resposta em
        usage.cache_creation_input_tokens (gravou) e
        usage.cache_read_input_tokens (leu).
        """
        relative_path = SYSTEM_PRESETS.get(
            preset_system_message,
            SYSTEM_PRESETS[self.default_system_preset],
        )
        prompt_file = Path(__file__).parent / relative_path
        blocks = [{"type": "text", "text": prompt_file.read_text(encoding="utf-8")}]

        if json_only:
            blocks.append({"type": "text", "text": JSON_ONLY_INSTRUCTION})

        blocks[-1]["cache_control"] = {"type": "ephemeral"}
        return blocks

    def _apply_message_cache(self, messages: list) -> list:
        """Marca a ultima mensagem da conversa como ponto de cache.

        O cache da Anthropic e um prefix match: colocar o breakpoint no fim
        da mensagem mais recente faz cada nova requisicao reaproveitar todo
        o historico anterior (system + mensagens antigas) que ja foi cacheado
        na chamada passada, pagando preco cheio so pelo trecho novo.

        A transformacao acontece aqui, na hora do envio, para nao vazar o
        formato de blocos para o ConversationStore - o historico no Redis
        continua sendo texto puro. Por isso a lista e copiada em vez de
        mutada: o chamador nao ve a mensagem modificada.
        """
        if not messages:
            return messages

        cached_messages = list(messages)
        last = dict(cached_messages[-1])
        last["content"] = [
            {
                "type": "text",
                "text": last["content"],
                "cache_control": {"type": "ephemeral"},
            }
        ]
        cached_messages[-1] = last
        return cached_messages

    def _build_result(self, text: str, response) -> ChatResult:

        return ChatResult(
            text=text,
            id=response.id,
            model=response.model,
            stop_reason=response.stop_reason,
            usage=Usage(
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                cache_read_input_tokens=response.usage.cache_read_input_tokens,
                cache_creation_input_tokens=response.usage.cache_creation_input_tokens,
            ),
        )
