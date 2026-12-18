"""
CamTrap Verify — CLI de gestión.

Uso:
    uv run cli backend serve [dev|prod|debug] [--port 8765]
    uv run cli backend test [unit|integration|all]
    uv run cli backend docs serve
    uv run cli backend docs build
    uv run cli backend docs pdf
    uv run cli frontend dev [--port 5173]
    uv run cli frontend test
    uv run cli frontend types
    uv run cli docs serve
    uv run cli docs build
    uv run cli docs pdf
    uv run cli docs screenshots [nombre …]
    uv run cli dev
    uv run cli simulate-random SESSION_DIR [--draws 1000] [--seed 42] [--output FILE.csv]
    uv run cli dump-source [-o source.txt] [--split] [--max-kb 500]
    uv run cli skills [--check] [--venv RUTA]
    uv run cli package build [--format auto|deb|rpm|appimage|windows|macos|all] [--version 0.1.0]
"""
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import threading
from enum import Enum
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel

sys.path.insert(0, str(Path(__file__).parent / "backend" / "src"))
from camtrap_verify.shared import library_skills, source_dump  # noqa: E402
from camtrap_verify.shared.infrastructure.settings import settings  # noqa: E402

# ── Constantes ────────────────────────────────────────────────────────────────

ROOT_DIR        = Path(__file__).parent
BACKEND_DIR     = ROOT_DIR / "backend"
SRC_DIR         = BACKEND_DIR / "src"
PACKAGE_DIR     = SRC_DIR / "camtrap_verify"
MKDOCS_CFG      = BACKEND_DIR / "mkdocs.yml"
ROOT_MKDOCS_CFG = ROOT_DIR / "mkdocs.yml"
DIST_DIR        = ROOT_DIR / "dist"
DOCS_DIR        = ROOT_DIR / "docs"
FRONTEND_DIR    = ROOT_DIR / "frontend"

console = Console()
app     = typer.Typer(help="CamTrap Verify — herramienta de gestión.")


# ── Enums ─────────────────────────────────────────────────────────────────────

class ServeMode(str, Enum):
    dev   = "dev"
    prod  = "prod"
    debug = "debug"

class TestSuite(str, Enum):
    unit        = "unit"
    integration = "integration"
    all         = "all"

class PackageFormat(str, Enum):
    deb      = "deb"
    rpm      = "rpm"
    appimage = "appimage"
    windows  = "windows"
    macos    = "macos"
    auto     = "auto"      # the one of this system
    all      = "all"


# ── Helpers ───────────────────────────────────────────────────────────────────

def _exe(tool: str) -> str:
    """Full path of an executable on PATH, or the bare name if it is not found.

    On Windows ``npm`` is ``npm.cmd``, which ``subprocess`` cannot start by its bare
    name; resolving it through ``shutil.which`` works on every operating system.
    """
    return shutil.which(tool) or tool


def _run(*args: str, cwd: Path | None = None, env: dict | None = None) -> None:
    result = subprocess.run([_exe(args[0]), *args[1:]], cwd=cwd, env=env)
    if result.returncode != 0:
        raise typer.Exit(result.returncode)


def _pdf_env() -> dict:
    return {**os.environ, "ENABLE_PDF_EXPORT": "1"}


def _require(tool: str, hint: str) -> None:
    if shutil.which(tool) is None:
        console.print(f"[red]✘  '{tool}' no encontrado.[/red]  {hint}")
        raise typer.Exit(1)


def _npm(*args: str) -> None:
    _require("npm", "Instala Node.js desde https://nodejs.org/ (v18+)")
    _run("npm", *args, cwd=FRONTEND_DIR)


# ── docs (manuales de usuario y desarrollador) ───────────────────────────────

docs_app = typer.Typer(help="Genera o sirve los manuales de usuario y desarrollador.")
app.add_typer(docs_app, name="docs")


@docs_app.command("serve")
def docs_serve(
    port: int = typer.Option(8080, "--port", "-p", help="Puerto del servidor de documentación."),
) -> None:
    """Sirve los manuales en local con recarga automática (http://127.0.0.1:<port>)."""
    console.print(f"[green]Documentación en http://127.0.0.1:{port}[/green]\n")
    _run("mkdocs", "serve", "--config-file", str(ROOT_MKDOCS_CFG),
         "--dev-addr", f"127.0.0.1:{port}", cwd=ROOT_DIR)


@docs_app.command("build")
def docs_build() -> None:
    """Genera el sitio estático de los manuales en site/."""
    console.print("[green]Generando manuales...[/green]")
    _run("mkdocs", "build", "--config-file", str(ROOT_MKDOCS_CFG), cwd=ROOT_DIR)
    console.print(f"[green]✔  Sitio generado en {ROOT_DIR / 'site'}[/green]")


@docs_app.command("screenshots")
def docs_screenshots(
    names: Optional[list[str]] = typer.Argument(None, help="Solo estas capturas (p. ej. welcome results); por defecto, todas."),
    build: bool = typer.Option(True, "--build/--no-build", help="Compilar antes el frontend."),
) -> None:
    """Regenera las capturas del manual web (docs/img/screenshots/) con los datos de ejemplo de examples/:
    arranca un backend propio, con sus sesiones en una carpeta temporal — sin tocar las tuyas."""
    if build:
        # vite build, sin el `tsc -b` de `npm run build`: para las capturas basta el bundle.
        _npm("exec", "--", "vite", "build")
    _run(sys.executable, str(ROOT_DIR / "tools" / "screenshots" / "capture.py"), *(names or []), cwd=ROOT_DIR)


@docs_app.command("pdf")
def docs_pdf() -> None:
    """Genera un PDF con los manuales (site/pdf/camtrap-verify.pdf)."""
    console.print("[green]Generando PDF (WeasyPrint)...[/green]")
    _run("mkdocs", "build", "--config-file", str(ROOT_MKDOCS_CFG), cwd=ROOT_DIR, env=_pdf_env())
    console.print(f"[green]✔  PDF generado en {ROOT_DIR / 'site' / 'pdf' / 'camtrap-verify.pdf'}[/green]")


# ── backend ───────────────────────────────────────────────────────────────────

backend_app = typer.Typer(help="Gestiona el backend FastAPI.")
app.add_typer(backend_app, name="backend")

backend_docs_app = typer.Typer(help="Genera o sirve la documentación del backend.")
backend_app.add_typer(backend_docs_app, name="docs")


@backend_app.command("serve")
def backend_serve(
    mode: ServeMode = typer.Argument(ServeMode.dev, help="Modo de ejecución."),
    port: int       = typer.Option(None, "--port", "-p", help="Puerto de escucha (por defecto: CAMTRAP_PORT o 8765)."),
) -> None:
    """Arranca el servidor FastAPI en el modo indicado."""
    effective_port = port or settings.port
    console.print(Panel(
        f"[bold]Modo:[/bold] {mode.value}   [bold]Puerto:[/bold] {effective_port}",
        title="CamTrap Verify — backend",
    ))

    if mode == ServeMode.dev:
        console.print(f"  API:     http://localhost:{effective_port}")
        console.print(f"  Swagger: http://localhost:{effective_port}/docs\n")
        _run("uvicorn", "camtrap_verify.web.main:app", "--reload", "--port", str(effective_port),
             "--log-level", settings.log_level.lower(), "--app-dir", "src",
             cwd=BACKEND_DIR)

    elif mode == ServeMode.prod:
        console.print(f"  API:     http://localhost:{effective_port}\n")
        _run("uvicorn", "camtrap_verify.web.main:app", "--port", str(effective_port),
             "--log-level", "warning", "--workers", "2", "--app-dir", "src",
             cwd=BACKEND_DIR)

    elif mode == ServeMode.debug:
        _require("debugpy", "Instala con: uv sync --group dev")
        console.print(f"  API:      http://localhost:{effective_port}")
        console.print(f"  Swagger:  http://localhost:{effective_port}/docs")
        console.print("  Debugger: localhost:5678\n")
        _run(
            sys.executable, "-m", "debugpy", "--listen", "5678",
            "-m", "uvicorn", "camtrap_verify.web.main:app", "--port", str(effective_port),
            "--log-level", "debug", "--app-dir", "src",
            cwd=BACKEND_DIR,
        )


@backend_app.command("test")
def backend_test(
    suite:   TestSuite  = typer.Argument(TestSuite.all, help="Suite a ejecutar."),
    verbose: bool       = typer.Option(False, "--verbose", "-v", help="Salida detallada (-v de pytest)."),
    keyword: str | None = typer.Option(None, "--keyword", "-k", help="Filtro de tests por nombre (-k de pytest)."),
) -> None:
    """Ejecuta los tests del backend con pytest."""
    paths = {
        TestSuite.unit:        ["tests/unit/"],
        TestSuite.integration: ["tests/integration/"],
        TestSuite.all:         ["tests/unit/", "tests/integration/"],
    }[suite]

    console.print(Panel(
        f"[bold]Suite:[/bold] {suite.value}   [bold]Paths:[/bold] {', '.join(paths)}",
        title="CamTrap Verify — backend tests",
    ))

    cmd = [sys.executable, "-m", "pytest", *paths]
    if verbose:
        cmd.append("-v")
    if keyword:
        cmd.extend(["-k", keyword])

    _run(*cmd, cwd=BACKEND_DIR)


@backend_docs_app.command("serve")
def backend_docs_serve(
    port: int = typer.Option(8000, "--port", "-p", help="Puerto del servidor de documentación."),
) -> None:
    """Sirve la documentación del backend en local con recarga automática."""
    console.print(f"[green]Documentación en http://127.0.0.1:{port}[/green]\n")
    _run("mkdocs", "serve", "--config-file", str(MKDOCS_CFG), "--dev-addr", f"127.0.0.1:{port}",
         cwd=BACKEND_DIR)


@backend_docs_app.command("build")
def backend_docs_build() -> None:
    """Genera el sitio estático de la documentación del backend en backend/site/."""
    console.print("[green]Generando documentación del backend...[/green]")
    _run("mkdocs", "build", "--config-file", str(MKDOCS_CFG), cwd=BACKEND_DIR)
    console.print(f"[green]✔  Sitio generado en {BACKEND_DIR / 'site'}[/green]")


@backend_docs_app.command("pdf")
def backend_docs_pdf() -> None:
    """Genera un PDF con la documentación del backend."""
    console.print("[green]Generando PDF (WeasyPrint)...[/green]")
    _run("mkdocs", "build", "--config-file", str(MKDOCS_CFG), cwd=BACKEND_DIR, env=_pdf_env())
    console.print(f"[green]✔  PDF generado en {BACKEND_DIR / 'site' / 'pdf' / 'camtrap-verify-backend.pdf'}[/green]")


# ── frontend ──────────────────────────────────────────────────────────────────

frontend_app = typer.Typer(help="Gestiona el frontend React (npm).")
app.add_typer(frontend_app, name="frontend")

@frontend_app.command("dev")
def frontend_dev(
    port: int = typer.Option(5173, "--port", "-p", help="Puerto del servidor de desarrollo."),
) -> None:
    """Arranca el servidor de desarrollo Vite (hot-reload)."""
    console.print(Panel(
        f"[bold]Frontend:[/bold] http://localhost:{port}",
        title="CamTrap Verify — frontend dev",
    ))
    _npm("run", "dev", "--", "--port", str(port))


@frontend_app.command("build")
def frontend_build() -> None:
    """Compila el frontend para producción → frontend/dist/."""
    console.print("[green]Compilando frontend...[/green]")
    _npm("run", "build")
    console.print(f"[green]✔  Build en {FRONTEND_DIR / 'dist'}[/green]")


@frontend_app.command("preview")
def frontend_preview(
    port: int = typer.Option(4173, "--port", "-p", help="Puerto del servidor de preview."),
) -> None:
    """Sirve el build de producción localmente."""
    console.print(Panel(
        f"[bold]Preview:[/bold] http://localhost:{port}",
        title="CamTrap Verify — frontend preview",
    ))
    _npm("run", "preview", "--", "--port", str(port))


@frontend_app.command("test")
def frontend_test(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Salida detallada."),
) -> None:
    """Ejecuta los tests del frontend."""
    pkg = json.loads((FRONTEND_DIR / "package.json").read_text())
    if "test" not in pkg.get("scripts", {}):
        console.print("[yellow]⚠  No hay script 'test' configurado en package.json.[/yellow]")
        console.print("   Añade un test runner (ej. vitest) y define el script 'test'.")
        raise typer.Exit(1)
    console.print(Panel("Ejecutando tests del frontend...", title="CamTrap Verify — frontend tests"))
    _npm("run", "test")


@frontend_app.command("types")
def frontend_types() -> None:
    """Hace el OpenAPI del backend (frontend/openapi.json) y de él los tipos del frontend (src/api.generated.ts)."""
    from camtrap_verify.web import openapi
    console.print(f"[green]OpenAPI → {openapi.write()}[/green]")
    _npm("run", "api:types")


@frontend_app.command("lint")
def frontend_lint() -> None:
    """Ejecuta oxlint sobre el código fuente."""
    console.print("[green]Linting...[/green]")
    _npm("run", "lint")


# ── dev (backend + frontend juntos) ──────────────────────────────────────────

@app.command()
def dev(
    backend_port:  int = typer.Option(None,  "--backend-port",  "-b", help="Puerto del backend (por defecto: CAMTRAP_PORT o 8765)."),
    frontend_port: int = typer.Option(5173,  "--frontend-port", "-f", help="Puerto del frontend Vite."),
) -> None:
    """Arranca backend y frontend simultáneamente en modo desarrollo."""
    _require("npm", "Instala Node.js desde https://nodejs.org/ (v18+)")
    effective_port = backend_port or settings.port

    console.print(Panel(
        f"  [bold]Backend:[/bold]  http://localhost:{effective_port}\n"
        f"  [bold]Frontend:[/bold] http://localhost:{frontend_port}\n"
        f"  [bold]API docs:[/bold] http://localhost:{effective_port}/docs\n\n"
        f"  Ctrl+C para detener ambos procesos.",
        title="CamTrap Verify — dev",
    ))

    backend_proc = subprocess.Popen(
        [_exe("uvicorn"), "camtrap_verify.web.main:app", "--reload", "--port", str(effective_port),
         "--log-level", settings.log_level.lower(), "--app-dir", "src"],
        cwd=BACKEND_DIR,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    frontend_proc = subprocess.Popen(
        [_exe("npm"), "run", "dev", "--", "--port", str(frontend_port)],
        cwd=FRONTEND_DIR,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )

    def _stream(proc: subprocess.Popen, label: str, color: str) -> None:
        for raw in iter(proc.stdout.readline, b""):
            line = raw.decode(errors="replace").rstrip()
            if line:
                console.print(f"[{color}][{label}][/{color}] {line}")

    threads = [
        threading.Thread(target=_stream, args=(backend_proc,  "backend",  "cyan"),  daemon=True),
        threading.Thread(target=_stream, args=(frontend_proc, "frontend", "green"), daemon=True),
    ]
    for t in threads:
        t.start()

    try:
        backend_proc.wait()
        frontend_proc.wait()
    except KeyboardInterrupt:
        console.print("\n[yellow]Deteniendo...[/yellow]")
        for proc in (backend_proc, frontend_proc):
            proc.terminate()
        for proc in (backend_proc, frontend_proc):
            proc.wait()
        console.print("[yellow]✔  Parado.[/yellow]")


# ── dump-source (el código en ficheros de texto) ─────────────────────────────

@app.command("dump-source")
def dump_source(
    output: Path = typer.Option(Path("source.txt"), "--output", "-o", help="Fichero de texto a escribir."),
    split: bool  = typer.Option(False, "--split", help="Partirlo en ficheros de como máximo --max-kb: nombre-001.txt, nombre-002.txt…"),
    max_kb: int  = typer.Option(500, "--max-kb", min=1, help="Tamaño de cada fichero con --split, en KB."),
) -> None:
    """Escribe el código del backend (backend/src/camtrap_verify) en un fichero de texto, uno tras otro.

    Con --split lo reparte en ficheros de como máximo 500 KB (o --max-kb). Un fichero de código entra entero
    en una parte si cabe; uno mayor que el límite se corta en finales de línea."""
    parts = source_dump.build_parts(PACKAGE_DIR, max_kb * 1024 if split else None)
    paths = source_dump.part_names(output, len(parts))
    for path, text in zip(paths, parts):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        console.print(f"[green]✔[/green] {path} — {len(text.encode('utf-8')) / 1024:.1f} KB")


# ── skills (las habilidades que traen las librerías) ──────────────────────────

@app.command("skills")
def skills(
    check: bool = typer.Option(False, "--check", help="No copia nada: sale con error si falta alguna o está desactualizada."),
    force: bool = typer.Option(False, "--force", help="Sustituye también una habilidad del mismo nombre que no copió este comando."),
    venv: Optional[Path] = typer.Option(None, "--venv", help="Entorno virtual donde mirar (por defecto el que ejecuta el comando)."),
) -> None:
    """Copia a .claude/skills/ las habilidades para agentes que traen las librerías instaladas (FastAPI, Typer…).

    Mira en las librerías del entorno, así que coinciden con las versiones de uv.lock; sustituye la copia anterior y
    nunca escribe fuera del proyecto. Una habilidad del mismo nombre que no copió este comando (la tuya) no se toca
    sin --force. .claude/ no se versiona: es este comando lo que se reproduce."""
    site_packages = library_skills.site_packages_of(venv) if venv else Path(sysconfig.get_paths()["purelib"])
    if site_packages is None or not site_packages.is_dir():
        console.print(f"[red]✘[/red] No encuentro las librerías de {venv or 'este entorno'}")
        raise typer.Exit(1)
    found, warnings = library_skills.discover(site_packages)
    for warning in warnings:
        console.print(f"[yellow]![/yellow] {warning}")
    dest = ROOT_DIR / ".claude" / "skills"
    try:
        library_skills.ensure_inside(dest, ROOT_DIR)        # --check too: a copy reached through a link outside is not "current"
    except ValueError as exc:
        console.print(f"[red]✘[/red] {exc}")
        raise typer.Exit(1)
    old = library_skills.retired(found, dest)
    for name in old:
        console.print(f"[yellow]![/yellow] {name}: la copió este comando, pero ninguna librería instalada la trae ya; bórrala a mano si no la quieres")
    if not found:
        console.print("Ninguna librería instalada trae habilidades.")
        if check and old:
            raise typer.Exit(1)
        return
    try:
        states = ({s.name: library_skills.status(s, dest) for s in found} if check
                  else library_skills.install(found, dest, ROOT_DIR, force=force))
    except ValueError as exc:
        console.print(f"[red]✘[/red] {exc}")
        raise typer.Exit(1)
    except OSError as exc:
        console.print(f"[red]✘[/red] No se pudo copiar: {exc}")
        raise typer.Exit(1)
    verb = {library_skills.CURRENT: "al día", library_skills.MISSING: "falta" if check else "copiada",
            library_skills.OUTDATED: "desactualizada" if check else "actualizada"}
    left = False
    for skill in found:
        state = states[skill.name]
        if state == library_skills.CONFLICT and not (force and not check):
            text, mark, left = "ya existe y no la copió este comando (--force la sustituye)", "[red]✘[/red]", True
        else:
            text = "sustituida (--force)" if state == library_skills.CONFLICT else verb[state]
            mark = "[red]✘[/red]" if check and state != library_skills.CURRENT else "[green]✔[/green]"
        console.print(f"{mark} {skill.name} — {skill.package} {skill.version}: {text}")
    if left or (check and (old or any(state != library_skills.CURRENT for state in states.values()))):
        if check:
            console.print("Ejecuta [bold]uv run cli skills[/bold] para ponerlas al día.")
        raise typer.Exit(1)


# ── package ───────────────────────────────────────────────────────────────────

package_app = typer.Typer(help="Construye paquetes de distribución (.deb / .rpm / .AppImage / .exe / .dmg).")
app.add_typer(package_app, name="package")


def _get_version(version: str | None) -> str:
    if version:
        return version
    result = subprocess.run(
        ["git", "describe", "--tags", "--exact-match"],
        capture_output=True, text=True, cwd=ROOT_DIR,
    )
    if result.returncode == 0:
        return result.stdout.strip().lstrip("v")
    return "0.0.0~dev"


def _build_linux_package(fmt: str, version: str) -> None:
    _require("docker", "Instala Docker desde https://docs.docker.com/get-docker/")
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    console.print(f"[green]Construyendo paquete [bold]{fmt}[/bold] v{version}...[/green]")
    _run(
        "docker", "build",
        "--build-arg", f"APP_VERSION={version}",
        "--build-arg", f"PKG_FORMAT={fmt}",
        "-f", str(BACKEND_DIR / "Dockerfile.build"),
        "--output", f"type=local,dest={DIST_DIR}",
        str(ROOT_DIR),
    )
    pkgs = list(DIST_DIR.glob(f"*.{fmt}"))
    if not pkgs:
        console.print(f"[red]✘  No se encontró ningún paquete .{fmt} en {DIST_DIR}[/red]")
        raise typer.Exit(1)
    for pkg in pkgs:
        size = pkg.stat().st_size // 1024
        console.print(f"[green]✔  {pkg}  ({size} KB)[/green]")
    install_cmd = "sudo dnf localinstall" if fmt == "rpm" else "sudo apt install"
    console.print(f"\nPara instalar:  {install_cmd} {pkgs[0]}")


def _build_appimage(version: str) -> None:
    if sys.platform == "win32":
        console.print("[red]✘  AppImage solo se puede construir en Linux.[/red]")
        raise typer.Exit(1)
    _require("docker", "Instala Docker desde https://docs.docker.com/get-docker/")
    _require("appimagetool", "Descarga appimagetool desde https://appimage.github.io/appimagetool/")
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    console.print(f"[green]Construyendo AppImage v{version}...[/green]")

    # Build binary via Docker
    _run(
        "docker", "build",
        "--build-arg", f"APP_VERSION={version}",
        "--build-arg", "PKG_FORMAT=none",
        "-f", str(BACKEND_DIR / "Dockerfile.build"),
        "--output", f"type=local,dest={DIST_DIR}",
        str(ROOT_DIR),
    )

    binary_dir = DIST_DIR / "binary"
    if not binary_dir.exists():
        console.print("[red]✘  No se encontró el binario en dist/binary/[/red]")
        raise typer.Exit(1)

    import shutil, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        app_dir = Path(tmp) / "AppDir"
        app_dir.mkdir()
        shutil.copytree(binary_dir, app_dir / "camtrap-verify")
        (app_dir / "AppRun").write_text(
            '#!/bin/sh\nexec "$(dirname "$0")/camtrap-verify/camtrap-verify" "$@"\n'
        )
        (app_dir / "AppRun").chmod(0o755)
        (app_dir / "camtrap-verify.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=CamTrap Verify\n"
            "Exec=camtrap-verify\nIcon=camtrap-verify\nTerminal=false\nCategories=Science;\n"
        )
        icon_src = ROOT_DIR / "docs" / "img" / "WildINTEL_onlyCircle_25.png"
        if icon_src.exists():
            shutil.copy(icon_src, app_dir / "camtrap-verify.png")
        out = DIST_DIR / f"camtrap-verify-{version}-linux-x86_64.AppImage"
        _run("appimagetool", str(app_dir), str(out), env={**os.environ, "ARCH": "x86_64"})
        size = out.stat().st_size // (1024 * 1024)
        console.print(f"[green]✔  {out}  ({size} MB)[/green]")


def _build_windows_native(version: str) -> None:
    """El .exe portable, como el job build-windows de release.yml (el instalador de Inno Setup solo lo hace el CI)."""
    if sys.platform != "win32":
        console.print(f"[red]✘  windows no se puede construir en este sistema ({sys.platform}).[/red]  "
                      "PyInstaller no hace compilación cruzada: constrúyelo en Windows — o en GitHub, con release.yml.")
        raise typer.Exit(1)
    console.print("[green]Construyendo .exe nativo para Windows...[/green]")
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    built = _pyinstaller_onefile(version)
    dst = DIST_DIR / f"camtrap-verify-{version}-windows-x64.exe"
    shutil.copy(built, dst)
    console.print(f"[green]✔  {dst}  ({dst.stat().st_size // (1024 * 1024)} MB)[/green]")


def _pyinstaller_onefile(version: str) -> Path:
    """The frontend and the one-file executable, with the arguments of the Windows and macOS jobs of release.yml.
    Returns the executable (backend/dist/camtrap-verify[.exe])."""
    _npm("run", "build")
    version_file = SRC_DIR / "_version.py"          # no se versiona (.gitignore)
    version_file.write_text(f'__version__ = "{version}"\n', encoding="utf-8")
    try:
        _run(
            sys.executable, "-m", "PyInstaller", "src/camtrap_verify/web/app_entry.py",
            "--paths", "src",
            "--onefile",
            "--name", "camtrap-verify",
            "--copy-metadata", "camtrap-verify",
            "--add-data", "../frontend/dist:static",
            "--hidden-import", "uvicorn.logging",
            "--hidden-import", "uvicorn.loops.auto",
            "--hidden-import", "uvicorn.protocols.http.auto",
            "--hidden-import", "uvicorn.protocols.websockets.auto",
            "--hidden-import", "uvicorn.lifespan.on",
            "--hidden-import", "anyio._backends._asyncio",
            "--hidden-import", "pandas",
            "--hidden-import", "httpx",
            "--hidden-import", "platformdirs",
            "--hidden-import", "pydantic_settings",
            "--collect-submodules", "fastapi",
            "--collect-submodules", "starlette",
            cwd=BACKEND_DIR,
        )
    finally:
        version_file.unlink(missing_ok=True)
    return BACKEND_DIR / "dist" / ("camtrap-verify.exe" if sys.platform == "win32" else "camtrap-verify")


def _build_macos(version: str) -> None:
    """Como el job build-macos de release.yml: el frontend, el ejecutable con PyInstaller y el .dmg."""
    if sys.platform != "darwin":
        console.print(f"[red]✘  macos no se puede construir en este sistema ({sys.platform}).[/red]  "
                      "PyInstaller no hace compilación cruzada: constrúyelo en un Mac — o en GitHub, con release.yml.")
        raise typer.Exit(1)
    _require("hdiutil", "hdiutil viene con macOS.")
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    console.print("[green]Construyendo el paquete de macOS...[/green]")
    built = _pyinstaller_onefile(version)
    import platform
    import tempfile
    arch = "arm64" if platform.machine() in ("arm64", "aarch64") else "x86_64"     # as the names of the release
    out = DIST_DIR / f"camtrap-verify-{version}-macos-{arch}.dmg"
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(built, Path(tmp) / "camtrap-verify")
        _run("hdiutil", "create", "-volname", f"CamTrap Verify {version}", "-srcfolder", tmp,
             "-ov", "-format", "UDZO", str(out))
    console.print(f"[green]✔  {out}  ({out.stat().st_size // (1024 * 1024)} MB)[/green]")


# Cada formato nativo se construye en su sistema: el de "auto".
_NATIVE = {"linux": PackageFormat.appimage, "win32": PackageFormat.windows, "darwin": PackageFormat.macos}


@package_app.command("build")
def package_build(
    fmt: PackageFormat = typer.Option(PackageFormat.all, "--format", "-f",
                                       help="Formato: auto (el de este sistema), deb, rpm, appimage, windows, macos, all (todos los de este sistema)."),
    version: str | None = typer.Option(None, "--version", "-v",
                                        help="Versión (por defecto: git tag o 0.0.0~dev)."),
) -> None:
    """Construye paquetes de distribución. Cada sistema construye los suyos (PyInstaller no hace compilación cruzada):
    los de Linux con Docker, el de Windows en Windows y el de macOS en un Mac."""
    if fmt == PackageFormat.auto:
        fmt = _NATIVE.get(sys.platform)
        if fmt is None:
            console.print(f"[red]✘  No hay formato propio para este sistema ({sys.platform}).[/red]")
            raise typer.Exit(1)
    v = _get_version(version)
    console.print(Panel(f"[bold]Versión:[/bold] {v}   [bold]Formato:[/bold] {fmt.value}",
                        title="CamTrap Verify — package"))
    if fmt == PackageFormat.macos:
        _build_macos(v)
    elif fmt == PackageFormat.windows:
        _build_windows_native(v)
    elif fmt == PackageFormat.appimage:
        _build_appimage(v)
    elif fmt == PackageFormat.all:                  # todos los que se pueden construir en este sistema
        if sys.platform == "win32":
            _build_windows_native(v)
        elif sys.platform == "darwin":
            _build_macos(v)
        else:
            for f in ["deb", "rpm"]:
                _build_linux_package(f, v)
            _build_appimage(v)
    else:
        _build_linux_package(fmt.value, v)


# ── entry point ───────────────────────────────────────────────────────────────

# ── simulate-random ───────────────────────────────────────────────────────────

@app.command("simulate-random")
def simulate_random(
    session: Path = typer.Argument(..., help="Carpeta de una sesión terminada (con candidate_manifest.csv)."),
    draws: int = typer.Option(1000, help="Número de submuestras aleatorias por especie."),
    seed: int = typer.Option(42, help="Semilla: la misma semilla da el mismo resultado."),
    output: Path = typer.Option(None, help="CSV de salida (por defecto, random_subsample_simulation.csv en la sesión)."),
) -> None:
    """Compara la verificación dirigida con submuestras aleatorias del mismo tamaño."""
    import pandas as pd
    from camtrap_verify.modules.results.domain.random_subsample import simulate_random_subsample
    from camtrap_verify.modules.results.infrastructure.session_folder import load_session
    from rich.table import Table

    try:
        candidates, decisions_dir = load_session(session)
    except FileNotFoundError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)
    df = simulate_random_subsample(candidates, decisions_dir, draws=draws, seed=seed)
    out = output or session / "random_subsample_simulation.csv"
    df.to_csv(out, index=False)

    table = Table(title=f"Random subsample vs targeted verification ({draws} draws, seed {seed})")
    for col in ("Species", "Photos reviewed", "Cells with detection", "Targeted found", "Random found (mean, min–max)", "Random %"):
        table.add_column(col, justify="left" if col == "Species" else "right")
    for _, r in df.iterrows():
        table.add_row(
            str(r["species"]), str(r["photos_reviewed"]), str(r["cells_with_detection"]), str(r["targeted_found"]),
            "–" if r["random_found_mean"] is None or pd.isna(r["random_found_mean"])
            else f"{r['random_found_mean']} ({r['random_found_min']}–{r['random_found_max']})",
            "–" if pd.isna(r["random_found_pct_mean"]) else f"{r['random_found_pct_mean']} %",
        )
    console.print(table)
    console.print(f"Saved: {out}")


if __name__ == "__main__":
    app()
