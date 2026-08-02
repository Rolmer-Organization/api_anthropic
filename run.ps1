# Sobe a infraestrutura (Redis) e depois a aplicacao Flask.
# Uso: .\run.ps1
#Disclaimer:
# implementei isso, porque é só uma poc. Não é uma boa prática de DevOps, mas funciona para o meu caso.
# Sei que o ideal seria ter um container com a aplicacao Flask, mas como é só uma POC, não vale a pena.

$ErrorActionPreference = "Stop"

# --wait segura ate o healthcheck do Redis (definido no compose.yml) passar
podman compose up -d --wait
if ($LASTEXITCODE -ne 0) {
    Write-Error "Falha ao subir o Redis via podman compose. O Podman esta rodando?"
    exit 1
}


# main.py agora mora dentro do pacote app/ e usa imports absolutos
# (from app.xxx import ...) - por isso precisa rodar como modulo (-m),
# a partir da raiz do projeto, e nao como script direto.
Push-Location $PSScriptRoot
try {
    & "$PSScriptRoot\venv\Scripts\python.exe" -m app.main
} finally {
    Pop-Location
}
