from __future__ import annotations

import json
import os
import platform
import shutil
import sys
import time
import subprocess
from pathlib import Path

from .config import LOG_FILE, ensure_dirs, load_config, config_summary
from .kitty_ctl import kitty_env, inside_kitty, list_kitty_windows
from .picker import _magick_bin, list_images


_LOG_MAX_BYTES = 1_048_576  # 1 MiB: rota o log (apply roda a cada 5 min + a cada shell)
_LOG_KEEP_BYTES = 262_144  # mantem ~256 KiB apos rotacionar


def _rotate_log_if_needed(path) -> None:
    """Mantem o log limitado: o timer de rotacao grava a cada 5 min para sempre."""
    try:
        if not path.exists() or path.stat().st_size <= _LOG_MAX_BYTES:
            return
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
        kept: list[str] = []
        total = 0
        for ln in reversed(lines[-2000:]):
            total += len(ln.encode("utf-8", errors="ignore"))
            if total > _LOG_KEEP_BYTES:
                break
            kept.append(ln)
        kept.reverse()
        path.write_text("".join(kept), encoding="utf-8")
    except Exception:
        pass


def log(msg: str, *, also_print: bool = False, data: dict | None = None) -> None:
    ensure_dirs()
    _rotate_log_if_needed(LOG_FILE)
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    if data is not None:
        try:
            line += " | " + json.dumps(data, ensure_ascii=False, default=str)
        except Exception:
            line += f" | {data!r}"
    line += "\n"
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass
    if also_print:
        print(line, end="")


def log_event(event: str, **fields) -> None:
    payload = {"event": event, "ts": time.strftime("%Y-%m-%d %H:%M:%S"), **fields}
    log(event, data=payload)


def read_logs(lines: int = 80) -> list[str]:
    if not LOG_FILE.exists():
        return []
    try:
        content = LOG_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return []
    return content[-max(1, lines):]


def check_dependencies() -> dict:
    checks = {}
    checks["python"] = {"ok": True, "value": sys.version.split()[0]}
    checks["pillow"] = _check_import("PIL")
    checks["pyqt6"] = _check_import("PyQt6")
    checks["magick"] = {"ok": bool(_magick_bin()), "value": _magick_bin()}
    kitty_bin = shutil.which("kitty")
    kitty_version = None
    if kitty_bin:
        try:
            vr = subprocess.run([kitty_bin, "--version"], capture_output=True, text=True, timeout=4)
            kitty_version = (vr.stdout or vr.stderr or "").strip() or None
        except Exception as exc:
            kitty_version = f"erro ao consultar versão: {exc}"
    checks["kitty"] = {"ok": bool(kitty_bin), "value": kitty_bin, "version": kitty_version}
    checks["kitten"] = {"ok": bool(shutil.which("kitten")), "value": shutil.which("kitten")}
    return checks


def _check_import(name: str) -> dict:
    try:
        __import__(name)
        mod = sys.modules.get(name)
        ver = getattr(mod, "__version__", getattr(mod, "PILLOW_VERSION", "ok"))
        return {"ok": True, "value": str(ver)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def collect_diagnostics() -> dict:
    cfg = load_config()
    imgs = list_images(cfg.pasta, cfg.extensoes) if cfg.pasta else []
    return {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "platform": platform.platform(),
        "python": sys.executable,
        "cwd": os.getcwd(),
        "inside_kitty": inside_kitty(),
        "kitty_env": kitty_env(),
        "config": config_summary(cfg),
        "dependencies": check_dependencies(),
        "images_found": len(imgs),
        "sample_images": [str(p) for p in imgs[:5]],
        "kitty_windows": list_kitty_windows(),
    }


def print_diagnostics() -> int:
    d = collect_diagnostics()
    print("=== kitty_fundo diagnóstico ===")
    print(json.dumps(d, ensure_ascii=False, indent=2))
    print("\n--- resumo ---")
    print(f"dentro do kitty: {d['inside_kitty']}")
    env = d["kitty_env"]
    print(f"KITTY_PID={env.get('KITTY_PID')}  KITTY_WINDOW_ID={env.get('KITTY_WINDOW_ID')}")
    print(f"pasta: {d['config']['pasta']}")
    print(f"imagens: {d['images_found']}")
    deps = d["dependencies"]
    missing = [k for k, v in deps.items() if not v.get("ok")]
    if missing:
        print(f"dependências faltando: {', '.join(missing)}")
    else:
        print("dependências: ok")
    wins = d["kitty_windows"]
    if wins.get("ok"):
        print(f"janelas kitty visíveis via remote control: {len(wins.get('windows', []))}")
        for w in wins.get("windows", []):
            print(f"  - window_id={w.get('window_id')} pid={w.get('pid')} title={w.get('title')!r}")
    else:
        print(f"remote control/ls: {wins.get('error')}")
    return 0 if not missing else 1
