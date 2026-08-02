# O que é este artefato
Essa api pretende ser um assistente para programação com base em IA, usando a API da Anthropic, baseado no modelo cliente-servidor: o usuário faz perguntas e recebe respostas via HTTP.

# Como funciona
Quando um usuário envia uma mensagem, ela fica guardada em um Redis, associada a uma sessão (`session_id`).
Cada vez que a API recebe uma resposta da Anthropic, essa resposta também fica guardada no Redis, na mesma sessão.
A cada nova requisição, esta ferramenta envia à API da Anthropic todo o histórico de mensagens daquela sessão (não só a mensagem atual), para que o modelo tenha o contexto completo da conversa.

Para continuar uma conversa, o cliente reusa o mesmo `session_id` entre requisições — cada sessão vira uma chave própria no Redis (`chat:<session_id>`), então sessões diferentes nunca se misturam.

Para zerar o diálogo de uma sessão (descartar o histórico e recomeçar do zero mantendo o mesmo `session_id`), o cliente envia o parâmetro `reset` com valor `true` na requisição. Esse parâmetro não é obrigatório e seu valor default é `false`, ou seja, por padrão o histórico da sessão é mantido.

Cada sessão expira automaticamente após um período de inatividade (TTL), configurável via variável de ambiente (ver seção de configuração abaixo). Toda nova mensagem renova esse prazo.

# Endpoint da API

## POST /api/message

**Corpo da requisição (JSON):**

```json
{
  "message": "sua pergunta aqui",
  "session_id": "algum-identificador-de-sessao",
  "reset": false,
  "preset_system_message": "tutor"
}
```

- `message` (obrigatório): texto da mensagem do usuário.
- `session_id` (obrigatório): identificador da sessão/conversa. Use o mesmo valor entre requisições para manter o contexto.
- `reset` (opcional, default `false`): quando `true`, descarta o histórico anterior da sessão antes de processar a mensagem atual, começando o diálogo do zero (o `session_id` continua o mesmo).
- `preset_system_message` (opcional): escolhe o system prompt usado na chamada. Valores aceitos: `default` (assistente de programação genérico), `reviewer` (revisor de código), `tutor` (tutor de programação) e `resumo` (resumidor de textos técnicos). Qualquer valor inválido, nulo ou ausente usa o preset configurado em `DEFAULT_SYSTEM_PRESET`. Os textos ficam em arquivos versionados na pasta `prompts/` (ex.: `prompts/tutor.v1.md`), mapeados no dicionário `SYSTEM_PRESETS` em `anthropic_service.py`.
- `stream` (opcional, default `false`): quando `true`, a resposta vem em streaming via Server-Sent Events (SSE) — o texto chega em pedaços, conforme o modelo gera, em vez de um JSON único ao final. Ver seção "Resposta em streaming" abaixo.

**Resposta (200):**

```json
{
  "response": "resposta gerada pelo modelo",
  "session_id": "algum-identificador-de-sessao"
}
```

**Resposta de erro (400):** quando `message` ou `session_id` não são enviados no corpo da requisição.

**Exemplo com curl:**

```bash
curl -X POST http://localhost:5000/api/message \
  -H "Content-Type: application/json" \
  -d '{"message": "Ola, tudo bem?", "session_id": "sessao-teste-1"}'
```

Para zerar o histórico da sessão antes de enviar a mensagem:

```bash
curl -X POST http://localhost:5000/api/message \
  -H "Content-Type: application/json" \
  -d '{"message": "Vamos comecar de novo", "session_id": "sessao-teste-1", "reset": true}'
```

# Resposta em streaming

Com `"stream": true` no corpo da requisição, a resposta muda de um JSON único para `Content-Type: text/event-stream` (SSE). A conexão fica aberta e o servidor envia um evento por linha `data:`, cada um contendo um JSON:

```
data: {"type": "delta", "text": "Olá"}

data: {"type": "delta", "text": ", tudo bem?"}

data: {"type": "done", "id": "msg_...", "model": "...", "stop_reason": "end_turn", "usage": {...}, "session_id": "sessao-teste-1"}
```

- `delta`: um pedaço do texto gerado. Concatenados na ordem, formam a resposta completa.
- `done`: último evento; traz os metadados (usage, stop_reason) — o texto não é repetido.
- `error`: enviado no lugar de `done` se a chamada à Anthropic falhar no meio do stream. Como o status 200 e os headers já foram enviados quando o stream começou, erros não podem mais virar 400/502 — chegam como evento.

A persistência no Redis só acontece no evento `done`, com o texto completo — mesma garantia do fluxo normal (nunca gravar pergunta sem resposta).

## Como visualizar

**Postman:** faça o POST normalmente com `"stream": true` no corpo. Quando a resposta tem `Content-Type: text/event-stream`, o Postman (versão 10.6+) mostra os eventos chegando um a um no painel de resposta, em tempo real.

**curl** (o `-N` desliga o buffer, mostrando os eventos conforme chegam):

```bash
curl -N -X POST http://localhost:5000/api/message \
  -H "Content-Type: application/json" \
  -d '{"message": "Conte ate 20, um numero por linha", "session_id": "sessao-teste-1", "stream": true}'
```

# Configuração

Crie um arquivo `.env` na raiz do projeto com, pelo menos, a chave da Anthropic:

```
ANTHROPIC_API_KEY=sua-chave-aqui
```

Outras variáveis são opcionais (têm valor default):

| Variável              | Default                  | Descrição                                        |
|-----------------------|--------------------------|--------------------------------------------------|
| ANTHROPIC_MODEL       | claude-opus-4-8          | Modelo da Anthropic usado nas chamadas           |
| MAX_TOKENS            | 1000                     | Limite de tokens de saída por resposta           |
| DEFAULT_SYSTEM_PRESET | default                  | Preset de system prompt usado quando `preset_system_message` é inválido, nulo ou ausente. Deve ser uma chave de `SYSTEM_PRESETS` |
| HOST_REDIS_URL        | redis://localhost:6379   | URL de conexão do Redis (host e porta)           |
| REDIS_TTL_SECONDS     | 3600                     | Tempo (em segundos) até uma sessão expirar       |

# Como rodar

Há duas formas de subir tudo (Redis + API): usando o script `run.ps1` (recomendado) ou o passo a passo manual. Em ambas, os pré-requisitos abaixo (dependências instaladas e VM do Podman rodando) precisam estar atendidos.

## Pré-requisitos

### 1. Instalar dependências

Com a venv ativada, na pasta do projeto:

```
pip install -r requirements.txt
```

### 2. Iniciar a VM do Podman (necessário após cada reboot, ou configure autostart)

```
podman machine start
```

### Autostart (opcional)

Para não precisar rodar `podman machine start` manualmente a cada reboot, registre uma Tarefa Agendada do Windows que inicia a VM no logon do usuário. Abra um PowerShell (não precisa ser administrador) e rode:

```powershell
$podmanPath = "C:\Users\Rolmer\AppData\Local\Programs\Podman\podman.exe"

$action = New-ScheduledTaskAction -Execute $podmanPath -Argument "machine start"

$trigger = New-ScheduledTaskTrigger -AtLogOn
$trigger.Delay = "PT30S"

$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Register-ScheduledTask -TaskName "PodmanMachineAutostart" `
  -Action $action -Trigger $trigger -Settings $settings `
  -Description "Inicia a VM do Podman automaticamente no logon do usuario"
```

O delay de 30s evita que a tarefa tente iniciar a VM antes do WSL estar pronto. Para testar sem esperar o próximo logon:

```powershell
Start-ScheduledTask -TaskName "PodmanMachineAutostart"
```

## Opção A — script `run.ps1` (recomendado)

Na pasta do projeto, rode:

```powershell
.\run.ps1
```

O script faz tudo em sequência: sobe o Redis com `podman compose up -d --wait` (o `--wait` espera o healthcheck do Redis passar) e, em seguida, inicia a API com o Python da venv. Assim não há como esquecer de subir o Redis antes da aplicação.

Se der erro de política de execução de script, rode:

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

## Opção B — passo a passo manual

### 1. Subir o Redis

Usando o compose que está na aplicação, subir o Redis. Lembre-se de estar na pasta do arquivo para não precisar digitar todo o UNC.

```
podman compose up -d
```

### 2. Verificar o Redis

Liste os containers e acesse o Redis:

```
podman ps
podman exec -it api_anthropic_redis redis-cli ping   # deve responder PONG
```

### 3. Subir a API

```
python main.py
```

A API sobe em `http://localhost:5000` (modo debug do Flask).

Observação: em ambas as opções, se o Redis não estiver acessível a aplicação falha imediatamente na inicialização, com uma mensagem indicando como subi-lo (fail-fast implementado em `conversation_store.py`).
