"""CLI `clipper` — contrato em specs/001-clipador-mvp/contracts/cli.md.

Apenas `doctor` está implementado; o restante é escopo da tarefa T015 em diante.
"""

from __future__ import annotations

import json
import shutil
import subprocess

import typer

app = typer.Typer(help="GTA6 Clipper", no_args_is_help=True)

EXIT_MISSING_DEP = 4
EXIT_NOT_IMPLEMENTED = 10

REQUIRED_BINARIES = ("ffmpeg", "ffprobe", "streamlink", "yt-dlp")


def _version(binary: str) -> str | None:
    path = shutil.which(binary)
    if not path:
        return None
    flag = "-version" if binary.startswith("ff") else "--version"
    try:
        out = subprocess.run([path, flag], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "?"
    return out.splitlines()[0] if out else "?"


@app.command()
def doctor(as_json: bool = typer.Option(False, "--json")) -> None:
    """Verifica dependências externas."""
    checks = []
    for b in REQUIRED_BINARIES:
        v = _version(b)
        checks.append({"name": b, "ok": v is not None, "detail": v or "não encontrado"})
    if as_json:
        typer.echo(json.dumps({"checks": checks}, ensure_ascii=False))
    else:
        for c in checks:
            typer.echo(f"{'ok ' if c['ok'] else 'ERRO'}  {c['name']:<11} {c['detail']}")
    if not all(c["ok"] for c in checks):
        raise typer.Exit(EXIT_MISSING_DEP)


def _todo(task: str) -> None:
    typer.echo(f"Ainda não implementado ({task}).", err=True)
    raise typer.Exit(EXIT_NOT_IMPLEMENTED)


@app.command()
def run() -> None:
    """Sobe o pipeline completo."""
    _todo("T035")


@app.command()
def review() -> None:
    """Sobe a interface de revisão."""
    _todo("T061")


@app.command()
def status() -> None:
    """Resumo do estado."""
    _todo("T094")


if __name__ == "__main__":
    app()
