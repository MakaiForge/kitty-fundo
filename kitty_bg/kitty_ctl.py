from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

from .config import BACKGROUND_CONF, CURRENT_BACKGROUND_LINK, KITTY_CONF, Config, ensure_dirs, load_config


def kitty_env() -> dict:
    return {
        "KITTY_PID": os.environ.get("KITTY_PID"),
        "KITTY_WINDOW_ID": os.environ.get("KITTY_WINDOW_ID"),
        "KITTY_LISTEN_ON": os.environ.get("KITTY_LISTEN_ON"),
        "TERM": os.environ.get("TERM"),
        "TERM_PROGRAM": os.environ.get("TERM_PROGRAM"),
    }


def inside_kitty() -> bool:
    env = kitty_env()
    return bool(env.get("KITTY_PID") or env.get("KITTY_WINDOW_ID") or env.get("TERM_PROGRAM") == "kitty")


def _run(cmd: list[str], timeout: float = 2.0) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _kitten_bin() -> str | None:
    return shutil.which("kitten") or shutil.which("kitty")


_LS_CACHE: dict = {"ts": 0.0, "key": None, "value": None}
_LS_TTL = 1.8  # segundos


def list_kitty_windows(timeout: float = 1.0, use_cache: bool = True) -> dict:
    """Lista janelas via remote control. Retorna dict com ok/windows/erro."""
    kitten = _kitten_bin()
    if not kitten:
        return {"ok": False, "error": "kitten/kitty não encontrado no PATH", "windows": []}
    env = kitty_env()
    cmds: list[list[str]] = []

    def _add(cmd: list[str]) -> None:
        if cmd not in cmds:
            cmds.append(cmd)

    # preferir KITTY_LISTEN_ON quando existe (fd: não é utilizável fora do processo original)
    listen_on = (env.get("KITTY_LISTEN_ON") or "").strip()
    if listen_on and not listen_on.startswith("fd:"):
        _add([kitten, "@", "--to", listen_on, "ls"])
    # tentar direto (funciona dentro do kitty com allow_remote_control=yes e TTY)
    has_tty = False
    try:
        has_tty = os.isatty(0) or os.isatty(1)
    except Exception:
        pass
    if has_tty or not listen_on:
        _add([kitten, "@", "ls"])
    # fallback sem TTY: o keybind roda via launch --type=background e só recebe
    # KITTY_LISTEN_ON=fd:N, que não é utilizável fora do processo original.
    for sock in sorted(Path("/tmp").glob("kitty_fundo-*.sock")):
        _add([kitten, "@", "--to", f"unix:{sock}", "ls"])

    cache_key = tuple(tuple(c) for c in cmds)
    now = time.time()
    if use_cache and _LS_CACHE["value"] is not None and _LS_CACHE["key"] == cache_key and (now - _LS_CACHE["ts"]) < _LS_TTL:
        return _LS_CACHE["value"]

    windows: list[dict] = []
    seen: set[tuple[str, str]] = set()
    last_err = None
    any_ok = False

    def _probe(cmd: list[str]):
        try:
            return _run(cmd, timeout=timeout), None
        except Exception as exc:
            return None, str(exc)

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(cmds)))) as pool:
        probes = list(pool.map(_probe, cmds))
    for r, exc in probes:
        try:
            if exc is not None:
                last_err = exc
                continue
            if r.returncode != 0:
                last_err = (r.stderr or r.stdout).strip() or f"rc={r.returncode}"
                continue
            data = json.loads(r.stdout)
            if not isinstance(data, list):
                continue
            any_ok = True
            for osw in data:
                for tab in osw.get("tabs", []):
                    for w in tab.get("windows", []):
                        wenv = w.get("env") or {}
                        key = (str(w.get("id")), str(wenv.get("KITTY_PID") or ""))
                        if key in seen:
                            continue
                        seen.add(key)
                        windows.append({
                            "os_window_id": osw.get("id"),
                            "tab_id": tab.get("id"),
                            "window_id": w.get("id"),
                            "title": w.get("title"),
                            "cwd": w.get("cwd"),
                            "pid": w.get("pid"),
                            "kitty_pid": wenv.get("KITTY_PID"),
                            "listen_on": wenv.get("KITTY_LISTEN_ON"),
                            "foreground_processes": [
                                p.get("cmdline") for p in (w.get("foreground_processes") or [])
                            ],
                        })
        except Exception as e:
            last_err = str(e)
    if any_ok:
        result = {"ok": True, "windows": windows, "raw_count": len(windows)}
        _LS_CACHE.update({"ts": now, "key": cache_key, "value": result})
        return result
    result = {"ok": False, "error": last_err or "não foi possível listar janelas (remote control desabilitado?)", "windows": []}
    _LS_CACHE.update({"ts": now, "key": cache_key, "value": result})
    return result


def ensure_kitty_remote_control() -> dict:
    """Garante allow_remote_control yes e listen_on no kitty.conf (sem quebrar config)."""
    ensure_dirs()
    KITTY_CONF.parent.mkdir(parents=True, exist_ok=True)
    if not KITTY_CONF.exists():
        try:
            _layout = str(load_config().background_layout or "scaled")
        except Exception:
            _layout = "scaled"
        if not CURRENT_BACKGROUND_LINK.exists():
            try:
                from .picker import make_background
                make_background(load_config())
            except Exception:
                pass
        KITTY_CONF.write_text(
            "allow_remote_control yes\n"
            "listen_on unix:/tmp/kitty_fundo-{kitty_pid}.sock\n"
            f"background_image {CURRENT_BACKGROUND_LINK}\n"
            f"background_image_layout {_layout}\n"
            "include kitty_fundo_keybinds.conf\n",
            encoding="utf-8",
        )
        return {"changed": True, "reason": "kitty.conf criado"}
    content = KITTY_CONF.read_text(encoding="utf-8", errors="ignore")
    lines = content.splitlines()
    has_allow = any(l.strip().startswith("allow_remote_control") for l in lines)
    has_listen = any(l.strip().startswith("listen_on") for l in lines)
    has_include = False  # não usamos mais background.conf global (causa troca em todas as janelas)
    changed = False
    new_lines = list(lines)
    if not has_allow:
        new_lines.insert(0, "allow_remote_control yes")
        changed = True
    if not has_listen:
        idx = 1 if new_lines and new_lines[0].strip().startswith("allow_remote_control") else 0
        new_lines.insert(idx, "listen_on unix:/tmp/kitty_fundo-{kitty_pid}.sock")
        changed = True
    # background.conf não é mais incluído (evita propagação via __watch_conf__)
    lines = [l for l in new_lines if l.strip() != "include background.conf"]
    if len(lines) != len(new_lines):
        changed = True
    # Janela nova nasce com foto: background_image aponta p/ o symlink estavel
    # (current_background.png). Trocar o alvo do symlink NAO muda o conteudo
    # do conf, entao o watch_conf nao recarrega as janelas existentes — elas
    # seguem com o apply por janela; so as novas leem a imagem atual.
    try:
        layout = str(load_config().background_layout or "scaled")
    except Exception:
        layout = "scaled"
    if not CURRENT_BACKGROUND_LINK.exists():
        try:
            from .picker import make_background
            make_background(load_config())
        except Exception:
            pass
    desired_bg = [f"background_image {CURRENT_BACKGROUND_LINK}", f"background_image_layout {layout}"]
    stripped = [l for l in lines if not l.strip().startswith("background_image")]
    if stripped != lines:
        changed = True
        lines = stripped
    if not any(l.strip() == desired_bg[0] for l in lines):
        ins = next((i for i, l in enumerate(lines) if "include" in l), len(lines))
        lines[ins:ins] = desired_bg
        changed = True
    if changed:
        KITTY_CONF.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return {"changed": changed, "allow_remote_control": True, "listen_on": True, "include_background_conf": False}


def write_background_conf(image_path: str, layout: str = "scaled") -> Path:
    ensure_dirs()
    layout = str(layout or "scaled").strip().lower() or "scaled"
    BACKGROUND_CONF.write_text(
        f"background_image {image_path}\nbackground_image_layout {layout}\n",
        encoding="utf-8",
    )
    return BACKGROUND_CONF


def apply_background_current_window(image_path: str, layout: str = "scaled") -> dict:
    """Aplica fundo SOMENTE na janela kitty atual. Não mexe nas outras."""
    env = kitty_env()
    result = {
        "ok": False,
        "image": image_path,
        "target": None,
        "method": None,
        "env": env,
        "errors": [],
    }

    if not inside_kitty():
        result["errors"].append("não está dentro do kitty (KITTY_PID/KITTY_WINDOW_ID ausentes)")
        # NÃO escreve background.conf global: afetaria todas as instâncias via watch_conf.
        result["background_conf_updated"] = False
        result["method"] = "no-current-window"
        result["ok"] = False
        return result

    kitten = _kitten_bin()
    window_id = env.get("KITTY_WINDOW_ID")
    listen_on = (env.get("KITTY_LISTEN_ON") or "").strip()
    usable_listen = bool(listen_on and not listen_on.startswith("fd:"))
    has_tty = False
    try:
        has_tty = os.isatty(0) or os.isatty(1)
    except Exception:
        pass

    # 1) melhor: remote control só na janela atual (quando há caminho viável)
    if kitten and window_id and (usable_listen or has_tty):
        cmd_base = [kitten, "@", "--to", listen_on] if usable_listen else [kitten, "@"]
        cmd = cmd_base + ["set-background-image", "--match", f"id:{window_id}", "--layout", str(layout or 'scaled'), image_path]
        try:
            r = _run(cmd)
            if r.returncode == 0:
                result.update({"ok": True, "method": "kitten-@-window", "target": f"window_id={window_id}"})
                # NÃO escreve background.conf global: evita __watch_conf__ recarregar todas as instâncias
                result["background_conf_updated"] = False
                return result
            result["errors"].append(f"kitten @ set-background-image falhou: {(r.stderr or r.stdout).strip()}")
        except Exception as e:
            result["errors"].append(f"kitten @ exceção: {e}")

    # 2) fallback: tenta socket por PID (sem tocar background.conf global)
    pid = env.get("KITTY_PID")
    sock = f"/tmp/kitty_fundo-{pid}.sock" if pid else None
    if kitten and window_id and pid and sock and os.path.exists(sock):
        cmd = [kitten, "@", "--to", f"unix:{sock}", "set-background-image", "--match", f"id:{window_id}", "--layout", str(layout or 'scaled'), image_path]
        try:
            r = _run(cmd)
            if r.returncode == 0:
                result.update({"ok": True, "method": "kitten-@-socket", "target": f"window_id={window_id}", "background_conf_updated": False})
                return result
            result["errors"].append(f"kitten @ socket falhou: {(r.stderr or r.stdout).strip()}")
        except Exception as e:
            result["errors"].append(f"kitten @ socket exceção: {e}")

    # 3) Sem método seguro por janela (instância antiga sem socket/TTY).
    # NÃO escreve background.conf (watch_conf recarregaria TODAS as instâncias).
    # NÃO envia SIGUSR1 fingindo sucesso: sem alterar config ele não troca a imagem.
    if pid:
        result["errors"].append(
            "sem socket/TTY para aplicar por janela; instância kitty antiga sem listen_on "
            "(reabra o kitty) ou rode o comando dentro do terminal alvo"
        )
        result.update({"ok": False, "method": "no-safe-method-old-instance", "target": f"pid={pid}", "background_conf_updated": False})
        return result

    # 4) último caso: sem ação segura por janela
    result.update({"ok": False, "method": "no-safe-method", "target": "none", "background_conf_updated": False})
    result["errors"].append("sem método seguro para aplicar só nesta janela (sem socket/tty)")
    return result


def set_background_for_window(image_path: str, window_id: int | str, layout: str = "scaled") -> dict:
    """Aplica fundo em uma janela específica (não mexe nas outras)."""
    kitten = _kitten_bin()
    env = kitty_env()
    if not kitten:
        return {"ok": False, "error": "kitten/kitty não encontrado"}
    cmd_base = [kitten, "@", "--to", env["KITTY_LISTEN_ON"]] if env.get("KITTY_LISTEN_ON") else [kitten, "@"]
    cmd = cmd_base + ["set-background-image", "--match", f"id:{window_id}", "--layout", str(layout or 'scaled'), image_path]
    try:
        r = _run(cmd)
        return {"ok": r.returncode == 0, "stdout": r.stdout.strip(), "stderr": r.stderr.strip(), "cmd": cmd}
    except Exception as e:
        return {"ok": False, "error": str(e), "cmd": cmd}
