"""
Testes de avaliacao de prompt (evals): chamam a API real da Anthropic
(sem mock) e avaliam a resposta contra criterios derivados das regras
de cada preset em prompts/*.md - ver datasets.py para os casos e
graders.py para os criterios.

Marcados com @pytest.mark.eval - custam tokens e sao mais lentos que um
teste unitario comum. Para rodar so estes:
    pytest -m eval
Para rodar tudo, exceto estes, quando a suite tiver testes rapidos tambem:
    pytest -m "not eval"
"""
import pytest

from app.services.anthropic_service import AnthropicService
from datasets import EVAL_CASES

pytestmark = pytest.mark.eval

# Folga de tokens acima do default do config (1000), para respostas mais
# longas (ex.: reviewer com varios problemas) nao serem cortadas no meio
# e causarem falha por JSON incompleto ou secao faltando, sem relacao com
# a qualidade real do prompt.
EVAL_MAX_TOKENS = 2000


@pytest.fixture(scope="module")
def service() -> AnthropicService:
    return AnthropicService()


@pytest.mark.parametrize("case", EVAL_CASES, ids=[c["nome"] for c in EVAL_CASES])
def test_prompt_eval(service: AnthropicService, case: dict):
    result = service.send_message(
        messages=[{"role": "user", "content": case["mensagem"]}],
        max_tokens=EVAL_MAX_TOKENS,
        preset_system_message=case["preset"],
        json_only=case.get("json_only", False),
    )

    failures = []
    for grader, kwargs in case["graders"]:
        failures.extend(grader(result.text, **kwargs))

    assert not failures, (
        f"Preset '{case['preset']}' falhou em {len(failures)} criterio(s):\n"
        + "\n".join(f"  - {f}" for f in failures)
        + f"\n\nResposta do modelo:\n{result.text}"
    )
