"""
Casos de teste (dataset) dos evals de prompt.

Cada caso e um dict com:
    - "nome": id legivel do caso (aparece no nome do teste no pytest)
    - "preset": preset do system prompt a usar (ver anthropic_service.SYSTEM_PRESETS)
    - "mensagem": o que o usuario "envia"
    - "json_only": bool, opcional - ativa a instrucao de resposta-somente-JSON
    - "graders": lista de (funcao_grader, kwargs) aplicada na resposta

Nao ha "resposta esperada" fixa - o modelo nao e deterministico. O que e
fixo sao os CRITERIOS (os graders), tirados das regras que cada prompt em
prompts/*.md promete.
"""
from graders import (
    grade_json_valido,
    grade_resumo_estrutura,
    grade_resumo_pontos_principais_count,
    grade_reviewer_tem_severidade,
)

RESUMO_TEXTO_LONGO = """
Python e uma linguagem de programacao de alto nivel, interpretada e de
tipagem dinamica, criada por Guido van Rossum e lancada em 1991. E
amplamente usada em ciencia de dados, desenvolvimento web, automacao de
tarefas e ensino de programacao, gracas a sua sintaxe legivel e a um
ecossistema enorme de bibliotecas como NumPy, Pandas e Django. Python
segue o principio de que codigo deve ser escrito para ser lido por
humanos, e sua filosofia de design esta resumida no "Zen do Python".
"""

CODIGO_COM_BUG = """
def verificar_senha(senha_digitada, senha_usuario):
    if senha_digitada == senha_usuario:
        return True
    return False
"""

EVAL_CASES = [
    {
        "nome": "resumo_texto_longo_segue_formato",
        "preset": "resumo",
        "mensagem": RESUMO_TEXTO_LONGO,
        "graders": [
            (grade_resumo_estrutura, {}),
            (grade_resumo_pontos_principais_count, {}),
        ],
    },
    {
        "nome": "reviewer_codigo_com_bug_recebe_gravidade",
        "preset": "reviewer",
        "mensagem": f"Revise este codigo:\n```python\n{CODIGO_COM_BUG}\n```",
        "graders": [(grade_reviewer_tem_severidade, {})],
    },
    {
        "nome": "json_only_pergunta_estruturavel_retorna_json_valido",
        "preset": "default",
        "mensagem": "Liste 3 linguagens de programacao com o ano de lancamento de cada uma.",
        "json_only": True,
        "graders": [(grade_json_valido, {})],
    },
]
