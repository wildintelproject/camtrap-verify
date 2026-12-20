#Requires -Version 5.1
$ErrorActionPreference = 'Stop'

function Ok   ($msg) { Write-Host "  OK  $msg" -ForegroundColor Green }
function Warn ($msg) { Write-Host "  !!  $msg" -ForegroundColor Yellow }
function Err  ($msg) { Write-Host "  XX  $msg" -ForegroundColor Red }

Set-Location $PSScriptRoot

Write-Host ""
Write-Host "==> CamTrap Verify - setup" -ForegroundColor White
Write-Host ""

# -- git -----------------------------------------------------------------------

if (Get-Command git -ErrorAction SilentlyContinue) {
    Ok "git $((git --version) -replace '^git version ', '')"
} else {
    Err "git no encontrado. Instalalo desde https://git-scm.com/downloads"
    Warn "Hace falta: wildintel-trapper-sdk se instala desde su repositorio de GitHub."
    exit 1
}

# Docker solo hace falta para construir los paquetes de Linux.
if (Get-Command docker -ErrorAction SilentlyContinue) {
    $dockerVersion = (docker --version) -replace '^Docker version ([\d.]+).*', '$1'
    Ok "Docker $dockerVersion"
} else {
    Warn "Docker no encontrado (opcional): hace falta para construir los paquetes de Linux. https://docs.docker.com/get-docker/"
}

# -- uv --------------------------------------------------------------------------

if (Get-Command uv -ErrorAction SilentlyContinue) {
    Ok "uv $(uv --version)"
} else {
    Warn "uv no encontrado. Instalando..."
    Invoke-Expression (Invoke-RestMethod https://astral.sh/uv/install.ps1)

    $uvLocalBin = Join-Path $env:USERPROFILE '.local\bin'
    if (Test-Path $uvLocalBin) {
        $env:Path = "$uvLocalBin;$env:Path"
    }

    if (Get-Command uv -ErrorAction SilentlyContinue) {
        Ok "uv $(uv --version) instalado correctamente."
        Warn "Reinicia la terminal para que uv este disponible en nuevas sesiones."
    } else {
        Err "No se pudo instalar uv. Visita https://docs.astral.sh/uv/getting-started/installation/"
        exit 1
    }
}

# -- Backend - dependencias Python ----------------------------------------------

Write-Host ""
Write-Host "==> Instalando dependencias del backend..."
uv sync
if ($LASTEXITCODE -ne 0) {
    Err "uv sync fallo."
    exit 1
}
Ok "Dependencias del backend instaladas."

Write-Host ""
Write-Host "==> Copiando las habilidades para agentes que traen las librerias (.claude/skills)..."
uv run cli skills
if ($LASTEXITCODE -ne 0) { Warn "No se pudieron copiar. Puedes hacerlo luego con: uv run cli skills" }

# -- Node.js / npm ----------------------------------------------------------------

Write-Host ""
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Err "Node.js no encontrado. Instalalo desde https://nodejs.org/ (v18+)"
    Warn "Saltando instalacion del frontend."
} else {
    $nodeVersion = node -e "process.stdout.write(process.versions.node)"
    $nodeMajor = [int]($nodeVersion -split '\.')[0]
    if ($nodeMajor -lt 18) {
        Err "Node.js $nodeVersion es demasiado antiguo. Se requiere v18+."
        Warn "Saltando instalacion del frontend."
    } else {
        Ok "Node.js $nodeVersion"

        if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
            Err "npm no encontrado. Debe venir incluido con Node.js."
        } else {
            Ok "npm $(npm --version)"
            Write-Host ""
            Write-Host "==> Instalando dependencias del frontend..."
            npm install --prefix frontend
            if ($LASTEXITCODE -ne 0) {
                Err "npm install fallo."
                exit 1
            }
            Ok "Dependencias del frontend instaladas."
        }
    }
}

# -- Resumen -----------------------------------------------------------------------

Write-Host ""
Write-Host "==> Listo. Para arrancar la aplicacion:"
Write-Host ""
Write-Host "    uv run cli dev                  <- backend + frontend (desarrollo)"
Write-Host "    uv run cli backend serve dev    <- solo backend"
Write-Host "    uv run cli frontend dev         <- solo frontend"
Write-Host ""
Write-Host "    uv run cli backend test         <- tests del backend"
Write-Host "    uv run cli frontend test        <- tests del frontend"
Write-Host "    uv run cli docs serve           <- documentacion"
Write-Host "    uv run cli package build        <- paquete de este sistema (.deb/.rpm/.AppImage, .exe o .dmg)"
Write-Host ""
