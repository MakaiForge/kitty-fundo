from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from .config import load_config

SERVICE_NAME = "kitty-fundo-rotate.service"
TIMER_NAME = "kitty-fundo-rotate.timer"
SYSTEMD_USER_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "systemd" / "user"


def _project_cli() -> Path:
    from .paths import LAUNCHER, cli_path, record_location
    if not LAUNCHER.exists():
        try:
            record_location()
        except Exception:
            pass
    return LAUNCHER if LAUNCHER.exists() else cli_path()


def _python() -> str:
    return shutil.which("python3") or "python3"


def unit_paths() -> dict[str, str]:
    return {
        "service": str(SYSTEMD_USER_DIR / SERVICE_NAME),
        "timer": str(SYSTEMD_USER_DIR / TIMER_NAME),
    }


def render_units(minutes: int | None = None) -> dict[str, str]:
    cfg = load_config()
    mins = int(minutes if minutes is not None else cfg.auto_rotate_minutes)
    mins = max(1, min(1440, mins))
    cli = _project_cli()
    py = _python()
    service = f"""[Unit]
Description=Kitty Fundo - troca automática de fundo (global)
After=graphical-session.target

[Service]
Type=oneshot
ExecStart={py} {cli} apply --all --quiet --no-notify --rotation
"""
    # OnUnitActiveSec faz repetir após cada execução; OnBootSec dá um primeiro disparo.
    timer = f"""[Unit]
Description=Kitty Fundo - timer de rotação de fundo (global)

[Timer]
OnBootSec=30s
OnUnitActiveSec={mins}min
Persistent=true
Unit={SERVICE_NAME}

[Install]
WantedBy=timers.target
"""
    return {"service": service, "timer": timer, "minutes": mins}


def _run_systemctl(*args: str, timeout: float = 10.0) -> dict:
    cmd = ["systemctl", "--user", *args]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return {
            "ok": r.returncode == 0,
            "cmd": cmd,
            "returncode": r.returncode,
            "stdout": (r.stdout or "").strip(),
            "stderr": (r.stderr or "").strip(),
        }
    except Exception as e:
        return {"ok": False, "cmd": cmd, "error": str(e)}


def install_units(minutes: int | None = None, *, enable: bool = True, start: bool = True) -> dict:
    units = render_units(minutes)
    SYSTEMD_USER_DIR.mkdir(parents=True, exist_ok=True)
    paths = unit_paths()
    Path(paths["service"]).write_text(units["service"], encoding="utf-8")
    Path(paths["timer"]).write_text(units["timer"], encoding="utf-8")
    result = {
        "ok": True,
        "paths": paths,
        "minutes": units["minutes"],
        "steps": [],
    }
    daemon_reload = _run_systemctl("daemon-reload")
    result["steps"].append({"daemon-reload": daemon_reload})
    if not daemon_reload.get("ok"):
        result["ok"] = False
        return result
    if enable:
        en = _run_systemctl("enable", TIMER_NAME)
        result["steps"].append({"enable": en})
        result["ok"] = result["ok"] and bool(en.get("ok"))
    if start:
        # restart garante que o novo intervalo entre em vigor
        st = _run_systemctl("restart", TIMER_NAME)
        result["steps"].append({"restart": st})
        result["ok"] = result["ok"] and bool(st.get("ok"))
    return result


def sync_rotation(cfg) -> dict:
    """Sincroniza as units systemd com o toggle da config (usado no save).

    O bug era: salvar a config com auto_rotate desligado nao parava o timer
    (que seguia aplicando a cada 5 min), e ligar nao criava o timer.
    """
    if getattr(cfg, "auto_rotate_enabled", False):
        return install_units(minutes=cfg.auto_rotate_minutes, enable=True, start=True)
    return disable_rotation(stop=True, disable=True)


def disable_rotation(*, stop: bool = True, disable: bool = True) -> dict:
    result = {"ok": True, "steps": []}
    if stop:
        st = _run_systemctl("stop", TIMER_NAME)
        result["steps"].append({"stop": st})
        # stop pode falhar se não existir; não marca como fatal sozinho
    if disable:
        dis = _run_systemctl("disable", TIMER_NAME)
        result["steps"].append({"disable": dis})
    # ok se pelo menos um passo relevante rodou sem erro grave de systemctl
    hard_errors = [s for s in result["steps"] if isinstance(s, dict) and any((v.get("error") for v in s.values() if isinstance(v, dict)))]
    result["ok"] = len(hard_errors) == 0
    return result


def rotation_status() -> dict:
    paths = unit_paths()
    is_enabled = _run_systemctl("is-enabled", TIMER_NAME)
    is_active = _run_systemctl("is-active", TIMER_NAME)
    show = _run_systemctl("show", TIMER_NAME, "--property=OnUnitActiveSec,OnBootSec,Unit,NextElapseUSecRealtime,LastTriggerUSec,TimersCalendar", "--no-pager")
    list_timers = _run_systemctl("list-timers", "--all", "--no-pager", TIMER_NAME)
    return {
        "installed": {k: Path(v).exists() for k, v in paths.items()},
        "paths": paths,
        "enabled": (is_enabled.get("stdout") or "").strip(),
        "active": (is_active.get("stdout") or "").strip(),
        "show": show.get("stdout", ""),
        "list_timers": list_timers.get("stdout", ""),
        "errors": [x.get("stderr") for x in (is_enabled, is_active, show) if x.get("stderr")],
    }
