"""
Funcoes de grading code-based para os testes de avaliacao de prompt (evals).

Cada funcao recebe o texto da resposta do modelo e devolve uma lista de
motivos de falha - vazia quando a resposta passou no criterio. O runner
(test_prompt_evals.py) acumula as falhas de todos os graders de um caso
antes de dar assert, para o pytest mostrar todos os criterios que
quebraram de uma vez, nao so o primeiro.

Os criterios aqui vem das regras explicitas em prompts/*.md - nao sao
inventados; cada grader cita o preset e a regra que esta checando.
"""
import json
import re


def grade_resumo_estrutura(text: str) -> list[str]:
    """Preset 'resumo' (prompts/resumo.v1.md): resposta deve ter as 3
    secoes do formato - Resumo em uma frase, Pontos principais, Termos-chave.
    """
    failures = []
    for secao in ("Resumo em uma frase", "Pontos principais", "Termos-chave"):
        if secao not in text:
            failures.append(f"secao obrigatoria ausente: '{secao}'")
    return failures


def grade_resumo_pontos_principais_count(text: str, minimo: int = 3, maximo: int = 7) -> list[str]:
    """Preset 'resumo': a secao 'Pontos principais' deve ter entre 3 e 7 itens.

    Aceita tanto lista com marcador (-, *) quanto numerada (1., 2., ...),
    ja que o preset nao especifica o estilo do marcador.
    """
    match = re.search(r"Pontos principais.*?(?=Termos-chave|\Z)", text, re.DOTALL)
    if not match:
        return ["nao foi possivel localizar a secao 'Pontos principais' para contar os itens"]

    itens = re.findall(r"^\s*(?:[-*]|\d+\.)\s+\S", match.group(0), re.MULTILINE)
    count = len(itens)
    if not (minimo <= count <= maximo):
        return [f"'Pontos principais' tem {count} item(ns), esperado entre {minimo} e {maximo}"]
    return []


def grade_reviewer_tem_severidade(text: str) -> list[str]:
    """Preset 'reviewer' (prompts/reviewer.v1.md): todo problema apontado
    deve vir com uma tag '**[Gravidade: alta|media|baixa]**'.
    """
    if not re.search(r"\*\*\[Gravidade:\s*(alta|m[eé]dia|baixa)\]", text, re.IGNORECASE):
        return ["nenhuma tag de gravidade encontrada (esperado '**[Gravidade: alta|media|baixa]**')"]
    return []


def grade_json_valido(text: str) -> list[str]:
    """Feature json_only: o texto inteiro da resposta deve ser um JSON parseavel,
    sem texto adicional antes ou depois.
    """
    try:
        json.loads(text)
    except json.JSONDecodeError as e:
        return [f"resposta nao e JSON valido: {e}"]
    return []
