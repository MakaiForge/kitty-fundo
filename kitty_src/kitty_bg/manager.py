from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from pathlib import Path

from .config import STATE_DIR, ensure_dirs, load_config
from .diagnostics import log_event
from .kitty_ctl import _kitten_bin, _run, kitty_env, inside_kitty
from .picker import make_background, darken_image, list_images, pick_random_image
from pathlib import Path as _Path

REGISTRY_DIR = STATE_DIR / "windows"


def ensure_registry() -> None:
    ensure_dirs()
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)


def _registry_file(kitty_pid: str, window_id: str) -> Path:
    safe_pid = "".join(ch for ch in str(kitty_pid) if ch.isdigit()) or "0"
    safe_win = "".join(ch for ch in str(window_id) if ch.isdigit()) or "0"
    return REGISTRY_DIR / f"pid{safe_pid}_win{safe_win}.json"


def register_current_window() -> dict:
    """Registra a janela atual (chamado pelo hook/apply)."""
    ensure_registry()
    env = kitty_env()
    now = time.time()
    rec = {
        "kitty_pid": env.get("KITTY_PID"),
        "window_id": env.get("KITTY_WINDOW_ID"),
        "listen_on": env.get("KITTY_LISTEN_ON"),
        "term": env.get("TERM"),
        "cwd": os.getcwd(),
        "shell": os.environ.get("SHELL"),
        "created_at": now,
        "updated_at": now,
    }
    kp = env.get("KITTY_PID")
    wid = env.get("KITTY_WINDOW_ID")
    if kp and wid:
        path = _registry_file(kp, wid)
        if path.exists():
            try:
                old = json.loads(path.read_text(encoding="utf-8"))
                rec["created_at"] = old.get("created_at", now)
                rec["last_image"] = old.get("last_image")
                rec["apply_count"] = int(old.get("apply_count", 0))
            except Exception:
                pass
        path.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        rec["registry_file"] = str(path)
        rec["ok"] = True
    else:
        rec["ok"] = False
        rec["error"] = "sem KITTY_PID/KITTY_WINDOW_ID"
    return rec


def update_registry_image(kitty_pid: str, window_id: str, image: str) -> None:
    ensure_registry()
    path = _registry_file(kitty_pid, window_id)
    data = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data.update({
        "kitty_pid": str(kitty_pid),
        "window_id": str(window_id),
        "last_image": image,
        "updated_at": time.time(),
        "apply_count": int(data.get("apply_count", 0)) + 1,
    })
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _pid_alive(pid: str | int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def cleanup_registry() -> list[str]:
    ensure_registry()
    removed = []
    for p in REGISTRY_DIR.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        pid = data.get("kitty_pid")
        if not _pid_alive(pid):
            try:
                p.unlink()
                removed.append(str(p))
            except Exception:
                pass
            continue
        # Instância viva mas antiga/incontrolável: sem listen_on e sem socket.
        # Mantê-la envenena apply --all/timer. Só remove quando NÃO é a janela atual.
        listen_on = str(data.get("listen_on") or "").strip()
        sock = f"/tmp/kitty_fundo-{pid}.sock"
        has_usable_listen = bool(listen_on and not listen_on.startswith("fd:"))
        has_socket = os.path.exists(sock)
        env = kitty_env()
        is_current = str(env.get("KITTY_PID")) == str(pid) and str(env.get("KITTY_WINDOW_ID")) == str(data.get("window_id"))
        if (not has_usable_listen) and (not has_socket) and not is_current:
            try:
                p.unlink()
                removed.append(str(p))
            except Exception:
                pass
    return removed


def list_registered_windows(*, cleanup: bool = True) -> list[dict]:
    if cleanup:
        cleanup_registry()
    ensure_registry()
    rows = []
    for p in sorted(REGISTRY_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        data["registry_file"] = str(p)
        data["alive"] = _pid_alive(data.get("kitty_pid"))
        rows.append(data)
    # ordena por created_at (estável) e depois por window_id
    rows.sort(key=lambda r: (float(r.get("created_at", 0)), int(str(r.get("window_id") or 0))))
    # atribui ID humano 1..N
    for i, r in enumerate(rows, start=1):
        r["slot"] = i
    return rows


def list_kitty_pids() -> list[int]:
    try:
        out = subprocess.run(["pgrep", "-x", "kitty"], capture_output=True, text=True, timeout=3)
        if out.returncode != 0:
            return []
        return [int(x) for x in out.stdout.split() if x.strip().isdigit()]
    except Exception:
        return []


def get_window_by_slot(slot: int) -> dict | None:
    rows = list_registered_windows(cleanup=True)
    for r in rows:
        if int(r.get("slot", -1)) == int(slot):
            return r
    return None


def resolve_target(selector: str | None) -> dict:
    """Resolve seletor: None/current -> janela atual, 'all', número slot, 'pid:X', 'win:X'."""
    env = kitty_env()
    if selector is None or selector == "current":
        return {"mode": "current", "window_id": env.get("KITTY_WINDOW_ID"), "kitty_pid": env.get("KITTY_PID")}
    if selector == "all":
        return {"mode": "all", "windows": list_registered_windows(cleanup=True)}
    s = str(selector).strip()
    if s.isdigit():
        w = get_window_by_slot(int(s))
        return {"mode": "slot", "slot": int(s), "window": w}
    if s.startswith("pid:"):
        return {"mode": "pid", "kitty_pid": s.split(":", 1)[1]}
    if s.startswith("win:") or s.startswith("window:"):
        return {"mode": "window_id", "window_id": s.split(":", 1)[1]}
    return {"mode": "unknown", "selector": selector}


def apply_to_window_record(rec: dict, image_path: str, layout: str = "scaled") -> dict:
    """Aplica fundo a uma janela específica pelo registro."""
    kitten = _kitten_bin()
    window_id = rec.get("window_id")
    kitty_pid = rec.get("kitty_pid")
    listen_on = rec.get("listen_on")
    layout = str(layout or "scaled").strip().lower() or "scaled"
    result = {"ok": False, "window_id": window_id, "kitty_pid": kitty_pid, "slot": rec.get("slot"), "errors": []}

    # 1) kitten @ com match por window id (melhor; não afeta outras janelas)
    listen_on = (listen_on or "").strip() or None
    usable_listen = bool(listen_on and not str(listen_on).startswith("fd:"))
    has_tty = False
    try:
        has_tty = os.isatty(0) or os.isatty(1)
    except Exception:
        pass
    if kitten and window_id and (usable_listen or has_tty):
        cmd_base = [kitten, "@", "--to", listen_on] if usable_listen else [kitten, "@"]
        cmd = cmd_base + ["set-background-image", "--match", f"id:{window_id}", "--layout", layout, image_path]
        try:
            r = _run(cmd, timeout=2.0)
            if r.returncode == 0:
                result.update({"ok": True, "method": "kitten-@-window", "target": f"window_id={window_id}"})
                if kitty_pid and window_id:
                    update_registry_image(str(kitty_pid), str(window_id), image_path)
                return result
            result["errors"].append(f"kitten @ falhou: {(r.stderr or r.stdout).strip()}")
        except Exception as e:
            result["errors"].append(f"kitten @ exceção: {e}")
    elif kitten and window_id and not (usable_listen or has_tty):
        result["errors"].append("kitten @ pulado (sem TTY/listen_on utilizável); usando fallback por PID")

    # 2) fallback por SIGUSR1 no PID alvo.
    # Seguro quando o PID alvo é um processo kitty separado (multi-instância).
    # Em single-instance (mesmo PID, várias window_ids), SIGUSR1 recarrega o processo todo:
    # só usamos se o alvo for a janela atual OU se não houver outra window registrada no mesmo PID.
    env = kitty_env()
    if kitty_pid and _pid_alive(kitty_pid):
        same_pid_windows = [w for w in list_registered_windows(cleanup=False) if str(w.get("kitty_pid")) == str(kitty_pid)]
        is_current = str(env.get("KITTY_PID")) == str(kitty_pid) and str(env.get("KITTY_WINDOW_ID")) == str(window_id)
        shared_pid_risk = len(same_pid_windows) > 1 and not is_current
        if shared_pid_risk:
            result["errors"].append(
                f"PID {kitty_pid} é compartilhado por {len(same_pid_windows)} janelas (single-instance?) e sem kitten @; "
                "não enviei SIGUSR1 para não afetar outras janelas"
            )
        else:
            try:
                # tenta socket por PID (evita escrever background.conf global -> watch_conf afetaria todos)
                sock = f"/tmp/kitty_fundo-{kitty_pid}.sock"
                if kitten and window_id and os.path.exists(sock):
                    r = _run([kitten, "@", "--to", f"unix:{sock}", "set-background-image", "--match", f"id:{window_id}", "--layout", layout, image_path], timeout=2.0)
                    if r.returncode == 0:
                        result.update({"ok": True, "method": "kitten-@-socket", "target": f"pid={kitty_pid}", "background_conf_updated": False})
                        if kitty_pid and window_id:
                            update_registry_image(str(kitty_pid), str(window_id), image_path)
                        return result
                    result["errors"].append(f"kitten @ socket falhou: {(r.stderr or r.stdout).strip()}")
                # Sem socket/TTY não há como aplicar só nesta janela com segurança.
                # Não escrever background.conf global (causa propagação) nem fingir sucesso.
                # Instância antiga viva porém sem remote control: marcar como "pulado" para
                # não envenenar rotação --all (o timer não tem TTY).
                result["errors"].append(
                    "sem socket/TTY para aplicar por janela; instância kitty antiga sem listen_on "
                    "(reabra o kitty) ou rode o comando dentro do terminal alvo"
                )
                result.update({
                    "ok": False,
                    "skipped_uncontrollable": True,
                    "method": "no-safe-method-old-instance",
                    "target": f"pid={kitty_pid}",
                    "background_conf_updated": False,
                })
                return result
            except Exception as e:
                result["errors"].append(f"SIGUSR1 falhou: {e}")
    else:
        result["errors"].append("PID ausente ou morto")

    result["method"] = "failed"
    return result


def apply_neofetch(source: str | None = None, darken: int | None = None) -> dict:
    """Gera imagem para neofetch (com escurecer/clarear) e atualiza config do neofetch."""
    cfg = load_config()
    src = source if source is not None else (cfg.neofetch_source or None)
    if isinstance(src, str):
        src = src.strip() or None
    src_path: _Path | None = None
    if src:
        p = _Path(os.path.expanduser(src))
        if p.is_dir():
            # pasta: escolhe foto aleatória (mesmo comportamento da config principal)
            imgs = list_images(str(p), cfg.extensoes)
            if not imgs:
                return {"ok": False, "error": f"nenhuma imagem encontrada na pasta: {p}"}
            import random as _random
            src_path = _random.choice(imgs)
        elif p.is_file():
            src_path = p
        else:
            return {"ok": False, "error": f"fonte não encontrada: {p}"}
    else:
        # usa mesma pasta do kitty
        src_path = pick_random_image(cfg)
    if not src_path.exists():
        return {"ok": False, "error": f"imagem não encontrada: {src_path}"}
    d = cfg.neofetch_darken if darken is None else int(darken)
    d = max(-100, min(100, d))
    out = _Path(os.path.expanduser(cfg.neofetch_output or "/tmp/neofetch_bg.png"))
    out.parent.mkdir(parents=True, exist_ok=True)
    # tenta algumas imagens se a escolhida estiver corrompida
    candidates = [src_path]
    if src is None or (isinstance(src, str) and _Path(os.path.expanduser(src)).is_dir()) or (isinstance(src, str) and not src.strip()):
        # foi escolha automática/pasta: prepara fallback
        base_dir = _Path(os.path.expanduser(src)) if (isinstance(src, str) and src.strip() and _Path(os.path.expanduser(src)).is_dir()) else _Path(os.path.expanduser(cfg.neofetch_source or cfg.pasta))
        try:
            imgs = list_images(str(base_dir), cfg.extensoes)
            import random as _random
            _random.shuffle(imgs)
            for c in imgs:
                if c not in candidates:
                    candidates.append(c)
                if len(candidates) >= 10:
                    break
        except Exception:
            pass
    last_err = None
    img_path = out
    method = "none"
    src_used = src_path
    for cand in candidates:
        try:
            img_path, method = darken_image(cand, out, d)
            src_used = cand
            last_err = None
            break
        except Exception as e:
            last_err = e
            print(f"[kitty_fundo/neofetch] aviso: imagem falhou ({cand.name}): {e}")
            continue
    if last_err is not None:
        return {"ok": False, "error": f"falha ao processar imagem: {last_err}", "source": str(src_path)}
    # atualiza neofetch config (cria se não existir)
    nf_conf = _Path.home() / ".config/neofetch/config.conf"
    nf_changed = False
    nf_conf.parent.mkdir(parents=True, exist_ok=True)
    if nf_conf.exists():
        txt = nf_conf.read_text(encoding="utf-8", errors="ignore")
        lines = txt.splitlines()
    else:
        lines = []
    new_lines = []
    seen = {"image_backend": False, "image_source": False, "image_size": False}
    for line in lines:
        if line.startswith("image_backend="):
            new_lines.append(f'image_backend="{cfg.neofetch_backend}"')
            seen["image_backend"] = True
        elif line.startswith("image_source="):
            new_lines.append(f'image_source="{img_path}"')
            seen["image_source"] = True
        elif line.startswith("image_size="):
            new_lines.append(f'image_size="{cfg.neofetch_size}"')
            seen["image_size"] = True
        else:
            new_lines.append(line)
    for k, v in [("image_backend", cfg.neofetch_backend), ("image_source", str(img_path)), ("image_size", cfg.neofetch_size)]:
        if not seen[k]:
            new_lines.append(f'{k}="{v}"')
    nf_conf.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    nf_changed = True
    result = {
        "ok": True,
        "source": str(src_used),
        "source_name": src_used.name,
        "output": str(img_path),
        "darken": d,
        "method": method,
        "neofetch_config_updated": nf_changed,
        "neofetch_config": str(nf_conf),
    }
    log_event("neofetch_apply", ok=True, source_name=src_used.name, output=str(img_path), darken=d, method=method)
    print(f"[kitty_fundo/neofetch] source={src_used.name} output={img_path} darken={d} method={method} conf={nf_conf}")
    return result


def apply_to_selector(selector: str | None = None) -> dict:
    """Aplica fundo aleatório por seletor (current/slot/all)."""
    cfg = load_config()
    errs = cfg.validate()
    if errs:
        return {"ok": False, "error": "config inválida", "details": errs}

    target = resolve_target(selector)
    mode = target.get("mode")

    layout = str(getattr(cfg, "background_layout", "scaled") or "scaled")

    if mode == "current":
        # usa caminho existente (aplica só na janela atual)
        from .kitty_ctl import apply_background_current_window
        rec = register_current_window()
        meta = make_background(cfg)
        res = apply_background_current_window(meta["output"], layout=layout)
        kp = kitty_env().get("KITTY_PID")
        wid = kitty_env().get("KITTY_WINDOW_ID")
        if kp and wid and res.get("ok"):
            update_registry_image(str(kp), str(wid), meta["output"])
        return {"ok": bool(res.get("ok")), "mode": "current", "meta": meta, "result": res, "registry": rec, "layout": layout}

    if mode == "all":
        windows = target.get("windows", [])
        results = []
        for w in windows:
            meta = make_background(cfg)
            r = apply_to_window_record(w, meta["output"], layout=layout)
            r["image"] = meta["source_name"]
            r["output"] = meta["output"]
            results.append(r)
            # pequena pausa para reduzir race quando fallback usa background.conf + SIGUSR1
            if r.get("method") == "sigusr1-pid":
                time.sleep(0.25)
        applied = [r for r in results if r.get("ok")]
        skipped = [r for r in results if (not r.get("ok")) and r.get("skipped_uncontrollable")]
        failed = [r for r in results if (not r.get("ok")) and not r.get("skipped_uncontrollable")]
        # ok=true quando não houve falha real: algum aplicado, ou só janelas antigas
        # incontroláveis (não envenena timer/rotação). Sem janelas = nada a fazer.
        ok = len(failed) == 0 and (len(applied) > 0 or len(skipped) > 0 or len(results) == 0)
        return {
            "ok": ok,
            "mode": "all",
            "count": len(results),
            "applied": len(applied),
            "skipped": len(skipped),
            "failed": len(failed),
            "layout": layout,
            "results": results,
            "warning": (
                f"{len(skipped)} janela(s) antiga(s) sem remote control foram puladas (reabra o kitty)."
                if skipped else None
            ),
        }

    if mode == "slot":
        w = target.get("window")
        if not w:
            return {"ok": False, "error": f"slot {target.get('slot')} não encontrado", "windows": list_registered_windows(cleanup=True)}
        meta = make_background(cfg)
        r = apply_to_window_record(w, meta["output"], layout=layout)
        return {"ok": bool(r.get("ok")), "mode": "slot", "slot": target.get("slot"), "meta": meta, "result": r, "layout": layout}

    return {"ok": False, "error": "seletor inválido", "target": target}
