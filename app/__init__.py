"""
Pacote raiz da aplicacao Flask.

Cada especialidade fica na sua propria pasta:
    - handlers/    camada HTTP: le a requisicao Flask e monta a resposta
    - services/     integracao com a API da Anthropic
    - dtos/         estruturas de dados trocadas entre as camadas
    - persistence/  historico de conversa (Redis)
    - configs/      configuracao da aplicacao (variaveis de ambiente)
    - exceptions/   excecoes de dominio compartilhadas entre as camadas
"""
