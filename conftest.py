"""
Garante que o pytest encontre os modulos do projeto (anthropic_service,
config etc.) independente de onde o comando 'pytest' for executado -
sem isso, os testes em tests/evals/ nao conseguiriam importar
'anthropic_service' porque ele fica na raiz, fora da pasta de testes.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
