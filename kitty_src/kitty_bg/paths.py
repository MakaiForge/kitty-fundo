from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

APP_NAME = "kitty_fundo"
CLI_NAME = "kitty_fundo_cli.py"


def _config_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))


def _bin_home() -> Path:
    return Path(os.environ.get("XDG_BIN_HOME", Path.home() / ".local" / "bin"))


LOCATION_FILE = _config_home() / APP_NAME / "location.json"
LAUNCHER = _bin_home() / "kfundo"


def _read_location() -> str | None:
    try:
        data = json.loads(LOCATION_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None
    root = str(data.get("root") or "").strip()
    return root or None


def _valid_root(root: str | Path) -> Path | None:
    try:
        p = Path(root).expanduser().resolve()
    except Exception:
        return None
    return p if (p / CLI_NAME).is_file() else None


def current_root() -> Path:
    """Raiz do app: location.json -> diretório deste arquivo -> ~/kitty."""
    root = _read_location()
    if root:
        p = _valid_root(root)
        if p:
            return p
    here = Path(__file__).resolve().parent.parent
    if (here / CLI_NAME).is_file():
        return here
    home = Path.home() / "kitty"
    if (home / CLI_NAME).is_file():
        return home.resolve()
    return here


def cli_path() -> Path:
    return current_root() / CLI_NAME


def launcher_abs() -> str:
    return str(LAUNCHER)


_LAUNCHER_TEMPLATE = '''#!{python}
"""kfundo - launcher estavel do Kitty Fundo (gerado automaticamente)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

LOCATION_FILE = Path({location!r})
CLI_NAME = "kitty_fundo_cli.py"


def _resolve_cli():
    root = ""
    try:
        data = json.loads(LOCATION_FILE.read_text(encoding="utf-8"))
        root = str(data.get("root") or "").strip()
    except Exception:
        root = ""
    candidates = []
    if root:
        candidates.append(Path(root).expanduser())
    candidates.append(Path.home() / "kitty")
    for base in candidates:
        cli = base / CLI_NAME
        if cli.is_file():
            return cli
    return None


def main() -> int:
    cli = _resolve_cli()
    if cli is None:
        sys.stderr.write(
            "kfundo: nao encontrei kitty_fundo_cli.py.\\n"
            "Rode o relocate/install a partir da pasta do projeto.\\n"
        )
        return 127
    os.execv(sys.executable, [sys.executable, str(cli), *sys.argv[1:]])
    return 127


if __name__ == "__main__":
    raise SystemExit(main())
'''


def write_launcher() -> Path:
    LAUNCHER.parent.mkdir(parents=True, exist_ok=True)
    content = _LAUNCHER_TEMPLATE.format(
        python=sys.executable or "/usr/bin/env python3",
        location=str(LOCATION_FILE),
    )
    LAUNCHER.write_text(content, encoding="utf-8")
    try:
        LAUNCHER.chmod(0o755)
    except Exception:
        pass
    return LAUNCHER


def record_location(root: str | Path | None = None) -> dict:
    target = _valid_root(root) if root is not None else None
    if target is None:
        target = current_root()
    LOCATION_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = {"root": str(target), "updated": time.strftime("%Y-%m-%dT%H:%M:%S")}
    LOCATION_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    launcher = write_launcher()
    return {
        "ok": True,
        "root": str(target),
        "location_file": str(LOCATION_FILE),
        "launcher": str(launcher),
    }
