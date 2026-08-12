from dataclasses import dataclass, field


@dataclass(frozen=True)
class Usage:
    """Contagem de tokens retornada pela Anthropic para uma chamada."""
    input_tokens: int
    output_tokens: int
    cache_read_input_tokens: int
    cache_creation_input_tokens: int


@dataclass(frozen=True)
class ChatRequest:
    """
    Retrato imutavel do corpo JSON de POST /chat, ja com os campos
    extraidos e tipados.

    E so um envelope de dados - nao valida nada sozinho. Construido depois
    que ChatRequestValidator.validate(data) confirma que o corpo e valido
    (ver app/dtos/chat_request_validator.py) - assim from_dict (e quem
    recebe o ChatRequest pronto) pode confiar nos tipos sem checar de novo.
    """
    session_id: str
    user_message: str
    model: str
    preset_system_message: str | None = None
    max_tokens: int | None = None
    json_only: bool = False
    stream: bool = False
    reset: bool = False
    tools: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "ChatRequest":
        return cls(
            session_id=data.get("session_id"),
            user_message=data.get("message"),
            model=data.get("model"),
            preset_system_message=data.get("preset_system_message"),
            max_tokens=data.get("max_tokens"),
            json_only=bool(data.get("json_only", False)),
            stream=bool(data.get("stream", False)),
            reset=bool(data.get("reset", False)),
            tools=data.get("tools") or [],
        )


@dataclass(frozen=True)
class ChatResult:
    """
    Retrato imutavel da resposta do modelo, devolvido pelo AnthropicService.

    E o contrato explicito entre o service e o handler: o handler acessa
    atributos tipados (result.text) em vez de chaves de dict (result["text"]).
    """
    text: str
    id: str
    model: str
    stop_reason: str
    usage: Usage
