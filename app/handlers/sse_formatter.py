import json


def format_sse_event(payload: dict) -> str:
    """Formata um dict como uma linha de evento SSE (Server-Sent Events).

    O protocolo SSE espera 'data: <conteudo>' seguido de uma linha em
    branco - e essa linha em branco que sinaliza pro cliente 'fim deste
    evento'.

    json.dumps tambem garante que quebras de linha dentro do texto virem
    '\\n' escapado, para nao serem confundidas com o fim do evento.
    """
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
