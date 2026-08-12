from app.configs.models import MODEL_MAX_TOKENS
from app.exceptions.exceptions import ValidationError


class ChatRequestValidator:
    """Valida o corpo bruto (dict) do POST /chat, antes dele virar um
    ChatRequest.

    Fica em classe separada dos DTOs (ver dtos.py) de proposito: ChatRequest
    e um envelope de dados, sem comportamento - quem decide se os dados sao
    validos e sabe o motivo de cada regra e esta classe.
    """

    def validate(self, data: dict) -> None:
        """Lanca ValidationError com a mensagem adequada quando algo esta
        invalido no corpo da requisicao; nao devolve nada quando os dados
        sao validos.

        Sempre chamar antes de ChatRequest.from_dict(data) - e essa ordem
        que garante que from_dict nunca precisa lidar com dado invalido.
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

        # - max_tokens e opcional porque o AnthropicService ja tem um valor padrao no config
        # - bool e subclasse de int em Python, entao precisa ser rejeitado explicitamente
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

        # - tools e opcional; quando presente, precisa ser uma lista de nomes (string)
        # - nomes desconhecidos nao sao rejeitados aqui: quem filtra e o ToolsService,
        #   que so conhece os nomes com declaracao definida (calc, weather, orders)
        tools = data.get("tools")
        if tools is not None:
            if not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
                raise ValidationError("Campo 'tools' deve ser uma lista de strings")
