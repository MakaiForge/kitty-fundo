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
        # escrita atomica (tmp+replace): shells concorrentes nao leem JSON truncado
        _tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        _tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _tmp.replace(path)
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
    return removed


def _window_belongs_to_pid(kitty_pid: str | int | None, window_id: str | int | None) -> bool:
    """True se a janela existe na instancia kitty_pid (via remote control).

    Registro fantasma tem PID de uma instancia kitty mas window_id de OUTRA
    (window_ids sao por-instancia: 1,2,3...). 'apply --all' agrupava janelas
    de instancias distintas e o registro contaminado falhava para sempre
    ('PID ausente ou morto'), envenenando rotacao/all. Sem prova contraria
    (remote control indisponivel), mantem o registro (nao apaga na duvida).
    """
    if not kitty_pid or window_id is None or str(window_id) == "":
        return True
    try:
        from .kitty_ctl import list_kitty_windows
        res = list_kitty_windows()
    except Exception:
        return True
    if not res.get("ok"):
        return True
    # so considera prova o que o remote control nao alcancou: se a instancia
    # do registro nem aparece nas janelas vivas, o registro e fantasma.
    seen_pids = {str(w.get("kitty_pid")) for w in res.get("windows", []) if w.get("kitty_pid")}
    if str(kitty_pid) not in seen_pids:
        return False
    return any(
        str(w.get("kitty_pid")) == str(kitty_pid) and str(w.get("window_id")) == str(window_id)
        for w in res.get("windows", [])
    )


def list_registered_windows(*, cleanup: bool = True, validate_live: bool = True) -> list[dict]:
    # validate_live=False: so limpa PIDs mortos (sem chamar o remote control).
    # Usado por `status`, que so precisa mostrar o registry, nao apagar registros.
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
        listen_on = str(data.get("listen_on") or "").strip()
        has_usable_listen = bool(listen_on and not listen_on.startswith("fd:"))
        has_socket = os.path.exists(f"/tmp/kitty_fundo-{data.get('kitty_pid')}.sock")
        env = kitty_env()
        is_current = str(env.get("KITTY_PID")) == str(data.get("kitty_pid")) and str(env.get("KITTY_WINDOW_ID")) == str(data.get("window_id"))
        # Registro fantasma: window_id de OUTRA instancia kitty colado neste PID
        # (apply --all agrupou janelas de instancias distintas). O PID esta vivo
        # mas a janela nao existe NELE -> remove e nao envenena rotacao/all.
        if validate_live and not is_current and not _window_belongs_to_pid(data.get("kitty_pid"), data.get("window_id")):
            try:
                p.unlink()
            except Exception:
                pass
            continue
        data["controllable"] = has_usable_listen or has_socket or is_current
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
    # fallback: janela viva descoberta por remote control (hook pode não ter registrado)
    for r in _live_window_records():
        if int(r.get("slot", -1)) == int(slot):
            return r
    return None


def _live_window_records() -> list[dict]:
    """Janelas abertas agora, descobertas via remote control (não dependem do hook)."""
    from .kitty_ctl import list_kitty_windows
    result = list_kitty_windows()
    rows = []
    for i, w in enumerate(result.get("windows", []), start=1):
        rows.append({
            "window_id": w.get("window_id"),
            "kitty_pid": w.get("kitty_pid"),
            "listen_on": w.get("listen_on"),
            "title": w.get("title"),
            "cwd": w.get("cwd"),
            "slot": i,
        })
    return rows


def resolve_target(selector: str | None) -> dict:
    """Resolve seletor: None/current -> janela atual, 'all', número slot, 'pid:X', 'win:X'."""
    env = kitty_env()
    if selector is None or selector == "current":
        return {"mode": "current", "window_id": env.get("KITTY_WINDOW_ID"), "kitty_pid": env.get("KITTY_PID")}
    if selector == "all":
        # live primeiro; registry só complementa sem duplicar window_id
        live = _live_window_records()
        seen = {str(w.get("window_id")) for w in live}
        merged = list(live)
        for reg in list_registered_windows(cleanup=True):
            wid = str(reg.get("window_id"))
            if wid in seen:
                continue
            seen.add(wid)
            merged.append(reg)
        return {"mode": "all", "windows": merged}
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

    # 0) completa listen_on a partir de janelas vivas (mesmo window_id) se o registro não tiver
    listen_on = (listen_on or "").strip() or None
    if not listen_on or str(listen_on).startswith("fd:"):
        for w in _live_window_records():
            if str(w.get("window_id")) == str(window_id):
                lo = str(w.get("listen_on") or "").strip()
                if lo and not lo.startswith("fd:"):
                    listen_on = lo
                    break

    # 1) kitten @ com match por window id (melhor; não afeta outras janelas)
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

    # 2) fallback: socket por PID ou qualquer socket em /tmp, sempre com --match id.
    # O match por window id é seguro mesmo com PID compartilhado (single-instance);
    # o risco antigo era SIGUSR1 sem match, que recarregava todas as janelas.
    env = kitty_env()
    if kitty_pid and _pid_alive(kitty_pid):
        socks: list[str] = []
        own = f"/tmp/kitty_fundo-{kitty_pid}.sock"
        if os.path.exists(own):
            socks.append(own)
        for s in sorted(Path("/tmp").glob("kitty_fundo-*.sock")):
            if str(s) not in socks:
                socks.append(str(s))
        sock_errs = []
        for sock in socks:
            try:
                r = _run([kitten, "@", "--to", f"unix:{sock}", "set-background-image",
                          "--match", f"id:{window_id}", "--layout", layout, image_path], timeout=1.5)
                if r.returncode == 0:
                    result.update({"ok": True, "method": "kitten-@-socket", "target": f"pid={kitty_pid}",
                                   "socket": sock, "background_conf_updated": False})
                    if kitty_pid and window_id:
                        update_registry_image(str(kitty_pid), str(window_id), image_path)
                    return result
                sock_errs.append(f"{sock}: {(r.stderr or r.stdout).strip()}")
            except Exception as e:
                sock_errs.append(f"{sock}: {e}")
        if sock_errs:
            result["errors"].append("sockets falharam: " + "; ".join(sock_errs[:3]))
        # Sem socket/TTY não há como aplicar só nesta janela com segurança.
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
        metas = []
        results = []
        if windows:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=min(5, len(windows))) as pool:
                metas = list(pool.map(lambda _: make_background(cfg), windows))
                results = list(pool.map(
                    lambda pair: apply_to_window_record(pair[0], pair[1]["output"], layout=layout),
                    zip(windows, metas),
                ))
        for w, meta, r in zip(windows, metas, results):
            r["image"] = meta["source_name"]
            r["output"] = meta["output"]
        applied = [r for r in results if r.get("ok")]
        skipped = [r for r in results if (not r.get("ok")) and r.get("skipped_uncontrollable")]
        failed = [r for r in results if (not r.get("ok")) and not r.get("skipped_uncontrollable")]
        # ok=true quando não houve falha real: algum aplicado, ou só janelas antigas
        # incontroláveis (não envenena timer/rotação). Sem janelas = nada a fazer.
        ok = len(failed) == 0 and len(results) > 0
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
