#!/usr/bin/env python3
from __future__ import annotations

from types import SimpleNamespace
import fcntl
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

# permite rodar direto do repo
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kitty_bg.config import (  # noqa: E402
    Config,
    config_summary,
    ensure_dirs,
    ensure_keybinds_include,
    generate_keybinds_conf,
    load_config,
    save_config,
)
from kitty_bg.diagnostics import collect_diagnostics, log, log_event, print_diagnostics, read_logs  # noqa: E402
from kitty_bg.kitty_ctl import (  # noqa: E402
    apply_background_current_window,
    ensure_kitty_remote_control,
    inside_kitty,
    kitty_env,
    list_kitty_windows,
)
from kitty_bg.manager import (  # noqa: E402
    apply_neofetch,
    apply_to_selector,
    list_kitty_pids,
    list_registered_windows,
    register_current_window,
    resolve_target,
)
from kitty_bg.picker import cleanup_old_backgrounds, list_images, make_background, warm_backgrounds  # noqa: E402
from kitty_bg.config import STATE_DIR  # noqa: E402


def _notify(title: str, msg: str) -> None:
    try:
        import shutil as _sh
        if _sh.which('notify-send'):
            subprocess.Popen(['notify-send', '-a', 'Kitty Fundo', '-i', 'preferences-desktop-wallpaper', title, msg],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


class _Lock:
    def __init__(self, name: str):
        ensure_dirs()
        self.path = STATE_DIR / f"{name}.lock"
        self.fd = None

    def acquire(self, blocking: bool = False, timeout: float = 20.0) -> bool:
        self.fd = open(self.path, "w", encoding="utf-8")
        flag = fcntl.LOCK_EX | fcntl.LOCK_NB
        deadline = time.monotonic() + (timeout if blocking else 0.0)
        while True:
            try:
                fcntl.flock(self.fd.fileno(), flag)
                self.fd.write(str(os.getpid()))
                self.fd.flush()
                return True
            except BlockingIOError:
                if not blocking or time.monotonic() >= deadline:
                    try:
                        self.fd.close()
                    except Exception:
                        pass
                    self.fd = None
                    return False
                time.sleep(0.05)

    def release(self) -> None:
        if self.fd:
            try:
                fcntl.flock(self.fd.fileno(), fcntl.LOCK_UN)
                self.fd.close()
            except Exception:
                pass
            self.fd = None


def cmd_apply(args: argparse.Namespace) -> int:
    selector = args.target
    if args.all:
        selector = "all"
    if selector is None:
        selector = "current"
    # lock por alvo para não bloquear slots diferentes; "all" usa lock global
    lock_name = "apply_all" if str(selector) == "all" else f"apply_{str(selector).replace(':','_').replace('/','_')}"
    lk = _Lock(lock_name)
    if not lk.acquire(blocking=True, timeout=20.0):
        log_event("apply_skipped_busy", selector=selector, all=(str(selector) == "all"))
        print(f"[kitty_fundo] apply ignorado: já existe outro apply em execução para {selector}")
        return 0
    try:
        cfg = load_config()
        errs = cfg.validate()
        if errs:
            log_event("apply_error", selector=selector, error="config_invalida", details=errs)
            print("ERRO: config inválida:", "; ".join(errs))
            print(f"Dica: configure com: {sys.argv[0]} config --pasta '/caminho/fotos' --escurecer 30")
            return 2

        if getattr(args, "rotation", False) and not cfg.auto_rotate_enabled:
            log_event("apply_skipped_rotation_disabled", selector=selector)
            print("[kitty_fundo] rotacao desligada na config - apply do timer ignorado")
            return 0
        env = kitty_env()
        print(f"[kitty_fundo] apply: selector={selector}")
        print(f"[kitty_fundo] dentro_do_kitty={inside_kitty()} env={env}")
        print(f"[kitty_fundo] pasta={cfg.pasta} escurecer={cfg.escurecer}")

        result = apply_to_selector(selector)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        log_event("apply", selector=selector, ok=result.get("ok"), mode=result.get("mode"), env=env, result=result)

        removed = cleanup_old_backgrounds(keep=40)
        if removed:
            print(f"[kitty_fundo] limpeza: removidos {len(removed)} fundos antigos")
        if result.get("ok") and not getattr(args, 'no_notify', False):
            _notify("Kitty Fundo", f"Fundo trocado ({selector})")
        return 0 if result.get("ok") else 1
    finally:
        lk.release()


def cmd_status(_args: argparse.Namespace) -> int:
    cfg = load_config()
    print(json.dumps({
        "config": config_summary(cfg),
        "inside_kitty": inside_kitty(),
        "kitty_env": kitty_env(),
        "images_found": len(list_images(cfg.pasta, cfg.extensoes)) if cfg.pasta else 0,
        "kitty_pids": list_kitty_pids(),
        "windows_registered": list_registered_windows(cleanup=True, validate_live=False),
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_diagnose(_args: argparse.Namespace) -> int:
    return print_diagnostics()


def cmd_list_windows(args: argparse.Namespace) -> int:
    # lista por registry (funciona mesmo sem remote control) + tenta ls remoto
    reg = list_registered_windows(cleanup=True)
    remote = list_kitty_windows()
    pids = list_kitty_pids()
    registered_pids = {str(r.get("kitty_pid")) for r in reg}
    unregistered_pids = [p for p in pids if str(p) not in registered_pids]
    out = {
        "registry_windows": reg,
        "remote_control": remote,
        "kitty_pids": pids,
        "unregistered_kitty_pids": unregistered_pids,
        "hint": "PIDs sem registro: abra shell neles ou rode `kitty_fundo_cli.py register` dentro da janela para controlar por slot.",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_config(args: argparse.Namespace) -> int:
    cfg = load_config()
    if args.pasta is not None:
        cfg.pasta = args.pasta
    if args.escurecer is not None:
        cfg.escurecer = args.escurecer
    path = save_config(cfg)
    print(f"[kitty_fundo] config salva em: {path}")
    try:
        warm_cmd = [sys.executable, str(Path(__file__).resolve()), "warm", "--count", "12"]
        if shutil.which("nice"):
            warm_cmd = ["nice", "-n", "10", *warm_cmd]
        subprocess.Popen(warm_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception:
        pass
    print(json.dumps(config_summary(cfg), ensure_ascii=False, indent=2))
    errs = cfg.validate()
    if errs:
        print("[kitty_fundo] aviso: config ainda inválida:", "; ".join(errs))
        return 2
    return 0


def cmd_warm(args: argparse.Namespace) -> int:
    cfg = load_config()
    errs = cfg.validate()
    if errs:
        print("ERRO: config inválida:", "; ".join(errs))
        return 2
    r = warm_backgrounds(cfg, target=int(getattr(args, "count", 12)))
    print(json.dumps(r, ensure_ascii=False))
    log_event("warm", **r)
    return 0 if r.get("ok") else 1


def cmd_ensure_remote(_args: argparse.Namespace) -> int:
    r = ensure_kitty_remote_control()
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0


def cmd_register(_args: argparse.Namespace) -> int:
    r = register_current_window()
    log_event("register", ok=r.get("ok"), window_id=r.get("window_id"), kitty_pid=r.get("kitty_pid"), cwd=r.get("cwd"))
    print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
    return 0 if r.get("ok") else 1


def cmd_startup(_args: argparse.Namespace) -> int:
    """Hook de abertura em 1 processo (antes: register + apply + neokit = 3 startups).

    Registra a janela, dispara o apply num fork (sem novo startup do Python)
    e renderiza o NeoKit em foreground. Em pipe/sem tty, pula o NeoKit.
    """
    try:
        r = register_current_window()
        log_event("register", ok=r.get("ok"), window_id=r.get("window_id"), kitty_pid=r.get("kitty_pid"), cwd=r.get("cwd"))
    except Exception:
        pass
    forked = False
    try:
        pid = os.fork()
        if pid == 0:  # filho: apply silencioso, sem herdar buffers do pai
            try:
                devnull = os.open(os.devnull, os.O_WRONLY)
                os.dup2(devnull, 1)
                os.dup2(devnull, 2)
                cmd_apply(SimpleNamespace(target=None, all=False, rotation=False, no_notify=True))
            except Exception:
                pass
            finally:
                os._exit(0)
        forked = True
    except Exception:
        forked = False
    if not forked:
        try:
            subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "apply", "--quiet", "--no-notify"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except Exception:
            pass
    try:
        if sys.stdin.isatty() and sys.stdout.isatty():
            from kitty_bg.neokit import render_neokit
            return int(render_neokit())
    except Exception:
        pass
    return 0


def cmd_neofetch(args: argparse.Namespace) -> int:
    cfg = load_config()
    if args.source is not None:
        cfg.neofetch_source = args.source
    if args.output is not None:
        cfg.neofetch_output = args.output
    if args.size is not None:
        cfg.neofetch_size = args.size
    if args.backend is not None:
        cfg.neofetch_backend = args.backend
    if args.darken is not None:
        cfg.neofetch_darken = args.darken
    if args.save_config:
        save_config(cfg)
    r = apply_neofetch(source=cfg.neofetch_source or None, darken=cfg.neofetch_darken)
    print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
    log_event("neofetch", ok=r.get("ok"), source=r.get("source_name"), output=r.get("output"), darken=r.get("darken"))
    return 0 if r.get("ok") else 1


def cmd_fetch(args: argparse.Namespace) -> int:
    from kitty_bg.neokit import render_neokit
    return render_neokit(image=getattr(args, "image", None), no_image=bool(getattr(args, "no_image", False)), verbose=bool(getattr(args, "verbose", False)), logo_mode=bool(getattr(args, "logo", False)))


def cmd_neokit(args: argparse.Namespace) -> int:
    return cmd_fetch(args)


def cmd_logs(args: argparse.Namespace) -> int:
    lines = read_logs(args.lines)
    if not lines:
        print("(sem logs)")
        return 0
    for line in lines:
        print(line)
    return 0


def cmd_stop_app(_args: argparse.Namespace) -> int:
    """Mata só o processo da GUI (kitty_fundo_app.py), sem tocar em terminais kitty."""
    import signal as _sig
    killed = []
    for proc_dir in Path('/proc').iterdir():
        if not proc_dir.name.isdigit():
            continue
        try:
            cmdline = (proc_dir / 'cmdline').read_bytes().decode(errors='ignore')
        except Exception:
            continue
        if 'kitty_fundo_app.py' in cmdline and 'kitty_fundo_cli.py' not in cmdline:
            pid = int(proc_dir.name)
            try:
                os.kill(pid, _sig.SIGTERM)
                killed.append(pid)
            except Exception as e:
                print(f"falha ao matar pid={pid}: {e}")
    print(json.dumps({"killed_gui_pids": killed, "note": "nenhum terminal kitty foi tocado"}, ensure_ascii=False))
    log_event("stop_app", killed=killed)
    return 0


def cmd_install_service(_args: argparse.Namespace) -> int:
    """Instala serviço systemd --user para manter a GUI/tray rodando."""
    service_dir = Path.home() / '.config/systemd/user'
    service_dir.mkdir(parents=True, exist_ok=True)
    service_path = service_dir / 'kitty-fundo.service'
    from kitty_bg.paths import current_root, record_location
    record_location()
    app = str(current_root() / 'kitty_fundo_app.py')
    content = f"""[Unit]
Description=Kitty Fundo GUI (tray)
After=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 {app}
Restart=always
RestartSec=3
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
"""
    service_path.write_text(content, encoding='utf-8')
    print(f"[kitty_fundo] service escrito: {service_path}")
    cmds = [
        ['systemctl', '--user', 'daemon-reload'],
        ['systemctl', '--user', 'enable', '--now', 'kitty-fundo.service'],
    ]
    for cmd in cmds:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        print(f"$ {' '.join(cmd)}")
        print(f"  rc={r.returncode}")
        if r.stdout.strip(): print('  stdout:', r.stdout.strip()[:300])
        if r.stderr.strip(): print('  stderr:', r.stderr.strip()[:300])
    log_event("install_service", path=str(service_path))
    return 0


def cmd_relocate(args: argparse.Namespace) -> int:
    """Grava location.json + launcher estável e regenera integrações."""
    from kitty_bg.paths import record_location
    root = args.path or str(Path(__file__).resolve().parent)
    res = record_location(root)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    cfg = load_config()
    kb = generate_keybinds_conf(cfg)
    print(f"[kitty_fundo] keybinds: {kb}")
    ensure_keybinds_include()
    from kitty_bg.terminal_tweaks import apply_hook_block, apply_terminal_settings
    hk = apply_hook_block(_default_rc(), run_neokit=True, run_apply=True)
    print(f"[kitty_fundo] hook: {hk.get('path')} action={hk.get('action')}")
    if cfg.terminal:
        try:
            ts = apply_terminal_settings(_default_rc(), cfg.terminal)
            print(f"[kitty_fundo] terminal: {ts.get('path')} action={ts.get('action')}")
        except Exception as e:
            print(f"[kitty_fundo] aviso terminal: {e}")
    try:
        from kitty_bg.rotation import unit_paths, rotation_status
        if rotation_status().get("installed", {}).get("timer"):
            from kitty_bg.rotation import install_units
            r = install_units(minutes=cfg.auto_rotate_minutes, enable=True, start=True)
            print(f"[kitty_fundo] rotation regenerada: ok={r.get('ok')}")
    except Exception as e:
        print(f"[kitty_fundo] aviso rotation: {e}")
    log_event("relocate", root=res.get("root"), launcher=res.get("launcher"))
    print(f"[kitty_fundo] relocate ok: raiz={res.get('root')} launcher={res.get('launcher')}")
    return 0


def cmd_install_hook(args: argparse.Namespace) -> int:
    from kitty_bg.terminal_tweaks import apply_hook_block
    shell_rc = Path(args.rc) if args.rc else _default_rc()
    res = apply_hook_block(shell_rc, run_neokit=True, run_apply=True)
    print(f"[kitty_fundo] hook instalado em: {shell_rc}")
    print(f"[kitty_fundo] action={res.get('action')} removed_hooks={res.get('removed_hooks',0)} run_neokit={res.get('run_neokit')} run_apply={res.get('run_apply')}")
    print("[kitty_fundo] abre uma nova janela do kitty para testar.")
    return 0


def _strip_marker_block(content: str, marker: str) -> str:
    if marker not in content:
        return content
    lines = content.splitlines(keepends=True)
    new = []
    skip = False
    for line in lines:
        if line.strip() == marker:
            skip = True
            continue
        if skip:
            if line.startswith("fi"):
                skip = False
            continue
        new.append(line)
    return "".join(new)


def _strip_old_hook(content: str) -> str:
    old = "# Kitty Fundo"
    if old not in content:
        return content
    lines = content.splitlines()
    new = []
    skip = False
    for line in lines:
        if line.strip() == old:
            skip = True
            continue
        if skip:
            if line.strip() == "fi":
                skip = False
            continue
        new.append(line)
    return "\n".join(new) + ("\n" if content.endswith("\n") else "")


def _default_rc() -> Path:
    shell = os.environ.get("SHELL", "")
    home = Path.home()
    if "zsh" in shell:
        return home / ".zshrc"
    if "bash" in shell:
        return home / ".bashrc"
    for name in (".zshrc", ".bashrc", ".profile"):
        p = home / name
        if p.exists():
            return p
    return home / ".profile"


def cmd_open_test(args: argparse.Namespace) -> int:
    """Abre uma janela kitty de teste e registra o PID."""
    kitty = shutil.which("kitty")
    if not kitty:
        print("ERRO: kitty não encontrado no PATH")
        return 2
    cmd = [kitty, "--detach"]
    if args.directory:
        cmd += ["--directory", args.directory]
    if args.hold:
        cmd += ["--hold"]
    # comando para o shell dentro do kitty registrar e aplicar
    from kitty_bg.paths import launcher_abs, LAUNCHER, record_location
    if not LAUNCHER.exists():
        record_location()
    kf = launcher_abs()
    inner = f"{shlex.quote(kf)} register; {shlex.quote(kf)} apply; exec {os.environ.get('SHELL','/bin/bash')}"
    cmd += ["bash", "-lc", inner]
    print("[kitty_fundo] abrindo kitty:", " ".join(cmd))
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(1.0)
    rc = p.poll()
    out = err = ""
    try:
        if rc is not None:
            out, err = p.communicate(timeout=1)
    except Exception:
        pass
    print(json.dumps({"pid_launcher": p.pid, "rc": rc, "stdout": out.strip(), "stderr": err.strip()}, ensure_ascii=False))
    print("[kitty_fundo] janelas registradas agora:")
    print(json.dumps(list_registered_windows(cleanup=True), ensure_ascii=False, indent=2, default=str))
    return 0


def shutil_which(name: str) -> str | None:
    import shutil
    return shutil.which(name)


def cmd_self_test(_args: argparse.Namespace) -> int:
    """Teste automático: verifica config, registry, apply por slot simulado."""
    print("=== SELF TEST ===")
    cfg = load_config()
    print("[1] config válida:", cfg.validate() == [], config_summary(cfg))
    print("[2] inside_kitty:", inside_kitty(), "env:", kitty_env())
    reg = register_current_window()
    print("[3] register_current_window:", reg)
    wins = list_registered_windows(cleanup=True)
    print("[4] windows registradas:", json.dumps(wins, ensure_ascii=False, indent=2, default=str))
    # simula 2 alvos diferentes sem sinal real
    print("[5] simulação 2 janelas (PIDs fake, prova alvo por PID):")
    from kitty_bg.picker import make_background
    from kitty_bg.kitty_ctl import apply_background_current_window
    for wid, pid in [("9001", "999001"), ("9002", "999002")]:
        os.environ["KITTY_WINDOW_ID"] = wid
        os.environ["KITTY_PID"] = pid
        meta = make_background(cfg)
        res = apply_background_current_window(meta["output"])
        print(f"  janela window_id={wid} pid={pid} -> metodo={res.get('method')} alvo={res.get('target')} ok={res.get('ok')} img={meta['source_name']}")
    # restaura env original? (não sabemos original aqui; melhor limpar)
    for k in ("KITTY_WINDOW_ID", "KITTY_PID"):
        os.environ.pop(k, None)
    print("[6] ok")
    return 0



def _desktop_file(name: str, display: str, exec_cmd: str) -> str:
    # Desktop Entry spec: espaços devem ser escapados
    exec_escaped = exec_cmd.replace("\\", "\\\\").replace(" ", r"\s")
    return f"""[Desktop Entry]
Type=Application
Name={display}
Exec={exec_escaped}
Icon=preferences-desktop-wallpaper
Terminal=false
Categories=Utility;Settings;
"""


def cmd_install_shortcuts(_args: argparse.Namespace) -> int:
    """Instala scripts .sh + atalhos globais (KDE/XFCE/GNOME) sem depender de daemon."""
    root = Path(__file__).resolve().parent
    bin_dir = root / 'bin'
    bin_dir.mkdir(parents=True, exist_ok=True)
    scripts = {
        'all': (bin_dir / 'kitty-fundo-all.sh', 'all', 'Ctrl+Alt+W'),
        '1': (bin_dir / 'kitty-fundo-slot1.sh', '1', 'Ctrl+Alt+1'),
        '2': (bin_dir / 'kitty-fundo-slot2.sh', '2', 'Ctrl+Alt+2'),
        '3': (bin_dir / 'kitty-fundo-slot3.sh', '3', 'Ctrl+Alt+3'),
        '4': (bin_dir / 'kitty-fundo-slot4.sh', '4', 'Ctrl+Alt+4'),
        '5': (bin_dir / 'kitty-fundo-slot5.sh', '5', 'Ctrl+Alt+5'),
        '6': (bin_dir / 'kitty-fundo-slot6.sh', '6', 'Ctrl+Alt+6'),
        '7': (bin_dir / 'kitty-fundo-slot7.sh', '7', 'Ctrl+Alt+7'),
        '8': (bin_dir / 'kitty-fundo-slot8.sh', '8', 'Ctrl+Alt+8'),
        '9': (bin_dir / 'kitty-fundo-slot9.sh', '9', 'Ctrl+Alt+9'),
        '10': (bin_dir / 'kitty-fundo-slot10.sh', '10', 'Ctrl+Alt+0'),
    }
    for name, (path, target, _key) in scripts.items():
        if name == 'all':
            content = f"#!/usr/bin/env bash\nexec \"${{KFUNDO:-$HOME/.local/bin/kfundo}}\" apply --all --quiet\n"
        else:
            content = f"#!/usr/bin/env bash\nexec \"${{KFUNDO:-$HOME/.local/bin/kfundo}}\" apply --target {target} --quiet\n"
        path.write_text(content, encoding='utf-8')
        os.chmod(path, 0o755)
        print(f"[kitty_fundo] script: {path}")

    apps = Path.home() / '.local/share/applications'
    apps.mkdir(parents=True, exist_ok=True)
    desktop_names = {}
    for name, (path, target, key) in scripts.items():
        desktop_name = f"kitty-fundo-{'all' if name=='all' else 'slot'+name}.desktop"
        desktop_path = apps / desktop_name
        display = 'Kitty Fundo - Trocar todos' if name == 'all' else f'Kitty Fundo - Trocar slot {name}'
        desktop_path.write_text(_desktop_file(desktop_name, display, str(path)), encoding='utf-8')
        desktop_names[name] = (desktop_name, display, key, str(path))
        print(f"[kitty_fundo] desktop: {desktop_path}")

    desktop = (os.environ.get('XDG_CURRENT_DESKTOP') or '').upper()
    session = (os.environ.get('DESKTOP_SESSION') or '').upper()
    xdg_session = (os.environ.get('XDG_SESSION_DESKTOP') or '').upper()
    print(f"[kitty_fundo] desktop detectado: XDG_CURRENT_DESKTOP={desktop!r} DESKTOP_SESSION={session!r} XDG_SESSION_DESKTOP={xdg_session!r}")

    installed_any = False
    desktop_all = " ".join([desktop, session, xdg_session])

    def _try(label, fn):
        nonlocal installed_any
        try:
            fn()
            installed_any = True
        except Exception as e:
            print(f"[kitty_fundo] aviso: falha ao instalar atalhos para {label}: {e}")

    if any(k in desktop_all for k in ('KDE', 'PLASMA')):
        _try('KDE/Plasma', lambda: _install_kde_shortcuts(desktop_names))
    if 'XFCE' in desktop_all:
        _try('XFCE', lambda: _install_xfce_shortcuts(desktop_names))
    if 'GNOME' in desktop_all and 'CINNAMON' not in desktop_all and 'MATE' not in desktop_all:
        _try('GNOME', lambda: _install_gnome_shortcuts(desktop_names))
    if 'CINNAMON' in desktop_all:
        _try('Cinnamon', lambda: _install_cinnamon_shortcuts(desktop_names))
    if 'MATE' in desktop_all:
        _try('MATE', lambda: _install_mate_shortcuts(desktop_names))
    if 'LXQT' in desktop_all:
        _try('LXQt', lambda: _install_lxqt_shortcuts(desktop_names))

    # WMs/compositors (podem coexistir com DE ou rodar sozinhos)
    if _is_i3():
        _try('i3', lambda: _install_i3_shortcuts(desktop_names, bin_dir))
    if _is_sway():
        _try('sway', lambda: _install_sway_shortcuts(desktop_names, bin_dir))
    if _is_hyprland():
        _try('Hyprland', lambda: _install_hyprland_shortcuts(desktop_names, bin_dir))
    if _is_sxhkd():
        _try('sxhkd', lambda: _install_sxhkd_shortcuts(desktop_names, bin_dir))

    if not installed_any:
        # fallback genérico: tenta GNOME schema se gsettings existir
        if shutil.which('gsettings'):
            _try('GNOME(gsettings)', lambda: _install_gnome_shortcuts(desktop_names))

    snippet = _write_generic_shortcuts_snippet(desktop_names, bin_dir)
    print(f"[kitty_fundo] snippet universal: {snippet}")
    if not installed_any:
        print("[kitty_fundo] nenhum auto-instalador específico detectado; scripts/.desktop/snippet instalados.")
        print("[kitty_fundo] Para WM manual (i3/sway/hyprland/sxhkd/openbox/awesome/qtile/dwm), inclua o snippet ou use os scripts:")
        print(f"  {bin_dir}")
    else:
        print("[kitty_fundo] auto-atalhos instalados para o ambiente detectado (também há snippet universal).")

    print("[kitty_fundo] garantindo hook do shell...")
    cmd_install_hook(SimpleNamespace(rc=None))
    print("[kitty_fundo] garantindo keybinds do kitty...")
    cfg = load_config()
    p = generate_keybinds_conf(cfg)
    print(f"[kitty_fundo] keybinds kitty: {p}")
    ensure_keybinds_include()
    log_event('install_shortcuts', desktop=desktop, session=session, scripts=str(bin_dir), installed_any=installed_any)
    return 0


def _primary_de_name(desktop_all: str, names: tuple[str, ...]) -> str:
    for n in names:
        if n in desktop_all:
            return n
    return ""


def _proc_running(name: str) -> bool:
    try:
        r = subprocess.run(["pgrep", "-x", name], capture_output=True, text=True, timeout=15)
        return r.returncode == 0
    except Exception:
        return False


def _is_i3() -> bool:
    if os.environ.get("I3SOCK"):
        return True
    d = (os.environ.get("XDG_CURRENT_DESKTOP", "") + os.environ.get("DESKTOP_SESSION", "") + os.environ.get("XDG_SESSION_DESKTOP", "")).upper()
    if "I3" in d:
        return True
    return Path.home().joinpath(".config/i3/config").exists() and shutil.which("i3-msg") is not None and _proc_running("i3")


def _is_sway() -> bool:
    if os.environ.get("SWAYSOCK"):
        return True
    d = (os.environ.get("XDG_CURRENT_DESKTOP", "") + os.environ.get("DESKTOP_SESSION", "") + os.environ.get("XDG_SESSION_DESKTOP", "")).upper()
    if "SWAY" in d:
        return True
    return Path.home().joinpath(".config/sway/config").exists() and shutil.which("swaymsg") is not None and _proc_running("sway")


def _is_hyprland() -> bool:
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return True
    d = (os.environ.get("XDG_CURRENT_DESKTOP", "") + os.environ.get("DESKTOP_SESSION", "") + os.environ.get("XDG_SESSION_DESKTOP", "")).upper()
    return "HYPRLAND" in d


def _is_sxhkd() -> bool:
    # sxhkd é usado por bspwm e outros
    if bool(os.environ.get("BSPWM_SOCKET")):
        return True
    d = (os.environ.get("XDG_CURRENT_DESKTOP", "") + os.environ.get("DESKTOP_SESSION", "")).upper()
    if "BSPWM" in d:
        return True
    return Path.home().joinpath(".config/sxhkd/sxhkdrc").exists() and _proc_running("sxhkd")


def _replace_managed_block(text: str, begin: str, end: str, block: str) -> str:
    import re
    pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.DOTALL)
    new_block = begin + "\n" + block.rstrip() + "\n" + end
    if pattern.search(text):
        return pattern.sub(new_block, text)
    sep = "" if (not text or text.endswith("\n")) else "\n"
    return text + sep + "\n" + new_block + "\n"


def _write_generic_shortcuts_snippet(desktop_names: dict, bin_dir: Path) -> Path:
    snippet = bin_dir / "shortcuts-universal.txt"
    lines = [
        "# kitty_fundo - atalhos universais",
        "# Use estes scripts para bindar no seu WM/DE:",
    ]
    for name, (_desktop_name, display, key, exec_path) in desktop_names.items():
        lines.append(f"# {key} -> {display}: {exec_path}")
    lines += [
        "",
        "# i3/sway (~/.config/i3/config ou ~/.config/sway/config):",
    ]
    for name, (_dn, display, key, exec_path) in desktop_names.items():
        parts = key.split("+")
        mods = [p.replace("Alt", "Mod1") for p in parts[:-1]]
        k = parts[-1].lower()
        ks = "+".join(mods + [k])
        lines.append(f"# bindsym {ks} exec {shlex.quote(exec_path)}")
    lines += [
        "",
        "# Hyprland (~/.config/hypr/hyprland.conf):",
    ]
    for name, (_dn, display, key, exec_path) in desktop_names.items():
        # Ctrl+Alt+1 -> CTRL ALT, 1
        parts = key.split("+")
        mods = [p.upper() for p in parts[:-1]]
        k = parts[-1].upper()
        lines.append(f"# bind = {' '.join(mods)}, {k}, exec, {exec_path}")
    lines += [
        "",
        "# sxhkd (~/.config/sxhkd/sxhkdrc):",
    ]
    for name, (_dn, display, key, exec_path) in desktop_names.items():
        lines.append(f"# {key.lower()}")
        lines.append(f"#     {exec_path}")
        lines.append("#")
    snippet.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return snippet


def _install_i3_shortcuts(desktop_names: dict, bin_dir: Path) -> None:
    cfg = Path.home() / ".config/i3/config"
    if not cfg.exists():
        print(f"[kitty_fundo] i3: config não encontrado ({cfg}); pulando auto-bind (use o snippet).")
        return
    text = cfg.read_text(encoding="utf-8", errors="ignore")
    begin, end = "# >>> kitty_fundo_shortcuts >>>", "# <<< kitty_fundo_shortcuts <<<"
    lines = ["# Kitty Fundo - atalhos globais (auto-gerado)"]
    for name, (_dn, display, key, exec_path) in desktop_names.items():
        parts = key.split("+")
        mods = [p.replace("Alt","Mod1") for p in parts[:-1]]
        k = parts[-1].lower()
        ks = "+".join(mods + [k])
        lines.append(f"bindsym {ks} exec {shlex.quote(exec_path)}")
    cfg.write_text(_replace_managed_block(text, begin, end, "\n".join(lines)), encoding="utf-8")
    print(f"[kitty_fundo] i3: atalhos gravados em {cfg}")
    r = subprocess.run(["i3-msg", "reload"], capture_output=True, text=True, timeout=15)
    print(f"[kitty_fundo] i3 reload rc={r.returncode} {(r.stderr or r.stdout).strip()[:120]}")


def _install_sway_shortcuts(desktop_names: dict, bin_dir: Path) -> None:
    cfg = Path.home() / ".config/sway/config"
    if not cfg.exists():
        print(f"[kitty_fundo] sway: config não encontrado ({cfg}); pulando auto-bind (use o snippet).")
        return
    text = cfg.read_text(encoding="utf-8", errors="ignore")
    begin, end = "# >>> kitty_fundo_shortcuts >>>", "# <<< kitty_fundo_shortcuts <<<"
    lines = ["# Kitty Fundo - atalhos globais (auto-gerado)"]
    for name, (_dn, display, key, exec_path) in desktop_names.items():
        parts = key.split("+")
        mods = [p.replace("Alt","Mod1") for p in parts[:-1]]
        k = parts[-1].lower()
        ks = "+".join(mods + [k])
        lines.append(f"bindsym {ks} exec {shlex.quote(exec_path)}")
    cfg.write_text(_replace_managed_block(text, begin, end, "\n".join(lines)), encoding="utf-8")
    print(f"[kitty_fundo] sway: atalhos gravados em {cfg}")
    r = subprocess.run(["swaymsg", "reload"], capture_output=True, text=True, timeout=15)
    print(f"[kitty_fundo] sway reload rc={r.returncode} {(r.stderr or r.stdout).strip()[:120]}")


def _install_hyprland_shortcuts(desktop_names: dict, bin_dir: Path) -> None:
    cfg = Path.home() / ".config/hypr/hyprland.conf"
    if not cfg.exists():
        print(f"[kitty_fundo] hyprland: config não encontrado ({cfg}); pulando auto-bind (use o snippet).")
        return
    text = cfg.read_text(encoding="utf-8", errors="ignore")
    begin, end = "# >>> kitty_fundo_shortcuts >>>", "# <<< kitty_fundo_shortcuts <<<"
    lines = ["# Kitty Fundo - atalhos globais (auto-gerado)"]
    for name, (_dn, display, key, exec_path) in desktop_names.items():
        parts = key.split("+")
        mods = " ".join(p.upper() for p in parts[:-1])
        k = parts[-1].upper()
        lines.append(f"bind = {mods}, {k}, exec, {exec_path}")
    cfg.write_text(_replace_managed_block(text, begin, end, "\n".join(lines)), encoding="utf-8")
    print(f"[kitty_fundo] hyprland: atalhos gravados em {cfg}")
    r = subprocess.run(["hyprctl", "reload"], capture_output=True, text=True, timeout=15)
    print(f"[kitty_fundo] hyprland reload rc={r.returncode} {(r.stderr or r.stdout).strip()[:120]}")


def _install_sxhkd_shortcuts(desktop_names: dict, bin_dir: Path) -> None:
    cfg = Path.home() / ".config/sxhkd/sxhkdrc"
    if not cfg.exists():
        print(f"[kitty_fundo] sxhkd: config não encontrado ({cfg}); pulando auto-bind (use o snippet).")
        return
    text = cfg.read_text(encoding="utf-8", errors="ignore")
    begin, end = "# >>> kitty_fundo_shortcuts >>>", "# <<< kitty_fundo_shortcuts <<<"
    blocks = ["# Kitty Fundo - atalhos globais (auto-gerado)"]
    for name, (_dn, display, key, exec_path) in desktop_names.items():
        blocks.append(f"{key.lower()}")
        blocks.append(f"\t{exec_path}")
        blocks.append("")
    cfg.write_text(_replace_managed_block(text, begin, end, "\n".join(blocks)), encoding="utf-8")
    print(f"[kitty_fundo] sxhkd: atalhos gravados em {cfg}")
    r = subprocess.run(["pkill", "-USR1", "-x", "sxhkd"], capture_output=True, text=True, timeout=15)
    print(f"[kitty_fundo] sxhkd reload rc={r.returncode} {(r.stderr or r.stdout).strip()[:120]}")


def _gsettings_key(key: str) -> str:
    parts = key.split('+')
    mods = []
    mod_map = {'ctrl': '<Primary>', 'primary': '<Primary>', 'alt': '<Alt>', 'shift': '<Shift>', 'super': '<Super>'}
    for p in parts[:-1]:
        mods.append(mod_map.get(p.lower(), f'<{p.capitalize()}>'))
    final = parts[-1].lower()
    return ''.join(mods) + final


def _install_cinnamon_shortcuts(desktop_names: dict) -> None:
    schema = "org.cinnamon.desktop.keybindings.custom-keybinding"
    base = "/org/cinnamon/desktop/keybindings/custom-keybindings"
    paths = []
    for name, (_dn, display, key, exec_path) in desktop_names.items():
        slug = f"kitty-fundo-{'all' if name=='all' else 'slot'+name}"
        path = f"{base}/{slug}/"
        paths.append(path)
        gkey = _gsettings_key(key)
        exec_cmd = shlex.quote(exec_path)
        for prop, val in [("name", display), ("command", exec_cmd), ("binding", gkey)]:
            cmd = ["gsettings", "set", f"{schema}:{path}", prop, val]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            print(f"$ gsettings set cinnamon {prop}={val!r} rc={r.returncode} {(r.stderr or '').strip()[:120]}")
    r = subprocess.run(["gsettings", "get", "org.cinnamon.desktop.keybindings", "custom-list"], capture_output=True, text=True, timeout=15)
    existing = []
    try:
        import ast
        existing = ast.literal_eval(r.stdout.strip())
        if not isinstance(existing, list):
            existing = []
    except Exception:
        existing = []
    for p in paths:
        if p not in existing:
            existing.append(p)
    r = subprocess.run(["gsettings", "set", "org.cinnamon.desktop.keybindings", "custom-list", str(existing)], capture_output=True, text=True, timeout=15)
    print(f"[kitty_fundo] cinnamon: custom-list rc={r.returncode} {(r.stderr or '').strip()[:160]}")


def _install_mate_shortcuts(desktop_names: dict) -> None:
    # MATE: usa schema custom keybinding parecido com gnome2/mate
    schema = "org.mate.control-center.keybinding"
    base = "/org/mate/desktop/keybindings"
    paths = []
    for name, (_dn, display, key, exec_path) in desktop_names.items():
        slug = f"kitty-fundo-{'all' if name=='all' else 'slot'+name}"
        path = f"{base}/{slug}/"
        paths.append(path)
        gkey = _gsettings_key(key)
        exec_cmd = shlex.quote(exec_path)
        for prop, val in [("name", display), ("action", exec_cmd), ("binding", gkey)]:
            cmd = ["gsettings", "set", f"{schema}:{path}", prop, val]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            print(f"$ gsettings set mate {prop}={val!r} rc={r.returncode} {(r.stderr or '').strip()[:120]}")
    print("[kitty_fundo] MATE: atalhos registrados (schema org.mate.control-center.keybinding).")


def _install_lxqt_shortcuts(desktop_names: dict) -> None:
    cfg = Path.home() / ".config/lxqt/globalkeyshortcuts.conf"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    text = cfg.read_text(encoding="utf-8", errors="ignore") if cfg.exists() else ""
    lines = text.splitlines()
    # remove entradas antigas do kitty_fundo
    out = []
    skip_meta = False
    for line in lines:
        if line.startswith("[kitty_fundo_"):
            skip_meta = True
            continue
        if skip_meta:
            if line.startswith("[") and not line.startswith("[kitty_fundo_"):
                skip_meta = False
                out.append(line)
            # pula linhas da seção antiga
            continue
        out.append(line)
    # adiciona novas
    while out and out[-1] == "":
        out.pop()
    for name, (_dn, display, key, exec_path) in desktop_names.items():
        slug = f"kitty_fundo_{'all' if name=='all' else 'slot'+name}"
        out += ["", f"[{slug}]", f"Comment={display}", "Enabled=true", f"Exec={shlex.quote(exec_path)}"]
    # mapeia atalho na seção [General] não é padronizado em todas versões; grava também como meta
    # formato comum LXQt: [Control%2BAlt%2BW] ... mas varia. Deixamos os scripts/desktop e um bloco claro.
    cfg.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"[kitty_fundo] LXQt: config atualizado em {cfg} (pode precisar ajustar bind no painel Global Actions).")


def _install_kde_shortcuts(desktop_names: dict) -> None:
    for name, (desktop_name, display, key, _exec) in desktop_names.items():
        cmd = ['kwriteconfig6', '--file', 'kglobalshortcutsrc', '--group', 'services', '--group', desktop_name, '--key', '_launch', f'{key},none,{display}']
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        print(f"$ {' '.join(cmd)}")
        print(f"  rc={r.returncode} {(r.stderr or '').strip()}")
    # reload via dbus (best effort)
    r = subprocess.run(['qdbus6', 'org.kde.kglobalaccel', '/kglobalaccel', 'org.kde.KGlobalAccel.blockGlobalShortcuts', 'false'], capture_output=True, text=True, timeout=15)
    print(f"[kitty_fundo] kglobalaccel poke rc={r.returncode} {(r.stderr or r.stdout).strip()[:120]}")
    print("[kitty_fundo] KDE: atalhos gravados. Se não ativarem de imediato: faça logoff/login da sessão KDE.")


def _xfce_key(key: str) -> str:
    # XFCE espera <Primary><Alt>w (modificadores capitalizados, tecla final minúscula)
    parts = key.split('+')
    mods = []
    mod_map = {'ctrl': '<Primary>', 'primary': '<Primary>', 'alt': '<Alt>', 'shift': '<Shift>', 'super': '<Super>'}
    for p in parts[:-1]:
        mods.append(mod_map.get(p.lower(), f'<{p.capitalize()}>'))
    final = parts[-1].lower()
    return ''.join(mods) + final


def _install_xfce_shortcuts(desktop_names: dict) -> None:
    # limpa propriedades antigas em minúsculas geradas por versão anterior
    try:
        r = subprocess.run(['xfconf-query', '-c', 'xfce4-keyboard-shortcuts', '-lv'], capture_output=True, text=True, timeout=15)
        for line in (r.stdout or '').splitlines():
            prop = line.split(None, 1)[0] if line.strip() else ''
            if prop.startswith('/commands/custom/<primary><alt>') and 'kitty-fundo' in line:
                subprocess.run(['xfconf-query', '-c', 'xfce4-keyboard-shortcuts', '-p', prop, '-r'], capture_output=True, text=True, timeout=15)
                print(f"[kitty_fundo] xfce: removido atalho antigo {prop}")
    except Exception:
        pass
    for name, (desktop_name, display, key, exec_path) in desktop_names.items():
        xf = _xfce_key(key)
        prop = f"/commands/custom/{xf}"
        exec_cmd = shlex.quote(exec_path)
        cmd = ['xfconf-query', '-c', 'xfce4-keyboard-shortcuts', '-p', prop, '-n', '-t', 'string', '-s', exec_cmd]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if r.returncode != 0:
            # tenta criar/atualizar
            cmd2 = ['xfconf-query', '-c', 'xfce4-keyboard-shortcuts', '-p', prop, '-s', exec_cmd]
            r = subprocess.run(cmd2, capture_output=True, text=True, timeout=15)
            print(f"$ {' '.join(cmd2)} rc={r.returncode} {(r.stderr or r.stdout).strip()[:160]}")
        else:
            print(f"$ {' '.join(cmd)} rc={r.returncode}")
    print('[kitty_fundo] XFCE: atalhos registrados.')


def _install_gnome_shortcuts(desktop_names: dict) -> None:
    base = '/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings'
    paths = []
    for name, (desktop_name, display, key, exec_path) in desktop_names.items():
        slug = f"kitty-fundo-{'all' if name=='all' else 'slot'+name}"
        path = f"{base}/{slug}/"
        paths.append(path)
        gkey = _gsettings_key(key)
        exec_cmd = shlex.quote(exec_path)
        for prop, val in [('name', display), ('command', exec_cmd), ('binding', gkey)]:
            cmd = ['gsettings', 'set', f'org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:{path}', prop, val]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            print(f"$ gsettings set ... {prop}={val!r} rc={r.returncode} {(r.stderr or '').strip()[:120]}")
    r = subprocess.run(['gsettings', 'get', 'org.gnome.settings-daemon.plugins.media-keys', 'custom-keybindings'], capture_output=True, text=True, timeout=15)
    existing = []
    try:
        import ast
        existing = ast.literal_eval(r.stdout.strip())
        if not isinstance(existing, list):
            existing = []
    except Exception:
        existing = []
    for p in paths:
        if p not in existing:
            existing.append(p)
    cmd = ['gsettings', 'set', 'org.gnome.settings-daemon.plugins.media-keys', 'custom-keybindings', str(existing)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    print(f"$ gsettings set custom-keybindings rc={r.returncode} {(r.stderr or '').strip()[:160]}")
    print('[kitty_fundo] GNOME: atalhos registrados.')


def cmd_rotate(args: argparse.Namespace) -> int:
    from kitty_bg.rotation import install_units, disable_rotation, rotation_status
    cfg = load_config()
    action = getattr(args, "action", "status")
    minutes = getattr(args, "minutes", None)
    if minutes is None:
        minutes = cfg.auto_rotate_minutes
    minutes = max(1, min(1440, int(minutes)))

    if action in ("enable", "start", "apply"):
        cfg.auto_rotate_enabled = True
        cfg.auto_rotate_minutes = minutes
        save_config(cfg)
        r = install_units(minutes=minutes, enable=True, start=True)
        log_event("rotate", action=action, minutes=minutes, ok=r.get("ok"))
        print(json.dumps({"ok": r.get("ok"), "action": action, "minutes": minutes, "result": r}, ensure_ascii=False, indent=2, default=str))
        return 0 if r.get("ok") else 1

    if action in ("disable", "stop"):
        cfg.auto_rotate_enabled = False
        save_config(cfg)
        r = disable_rotation(stop=True, disable=True)
        log_event("rotate", action=action, ok=r.get("ok"))
        print(json.dumps({"ok": r.get("ok"), "action": action, "result": r}, ensure_ascii=False, indent=2, default=str))
        return 0

    st = rotation_status()
    st["config"] = {"enabled": cfg.auto_rotate_enabled, "minutes": cfg.auto_rotate_minutes, "scope": "all"}
    print(json.dumps(st, ensure_ascii=False, indent=2, default=str))
    return 0

def build_parser():
    from kitty_bg.cli_parser import build_parser as _build_parser
    return _build_parser(_CMDS)


_CMDS = {
    "cmd_apply": cmd_apply, "cmd_config": cmd_config, "cmd_diagnose": cmd_diagnose, "cmd_ensure_remote": cmd_ensure_remote, "cmd_fetch": cmd_fetch, "cmd_install_hook": cmd_install_hook, "cmd_install_service": cmd_install_service, "cmd_install_shortcuts": cmd_install_shortcuts, "cmd_list_windows": cmd_list_windows, "cmd_logs": cmd_logs, "cmd_neofetch": cmd_neofetch, "cmd_neokit": cmd_neokit, "cmd_open_test": cmd_open_test, "cmd_register": cmd_register, "cmd_relocate": cmd_relocate, "cmd_rotate": cmd_rotate, "cmd_self_test": cmd_self_test, "cmd_startup": cmd_startup, "cmd_status": cmd_status, "cmd_stop_app": cmd_stop_app, "cmd_warm": cmd_warm
}


def _fast_dispatch(argv: list[str]):
    """Despacho rapido p/ comandos quentes do hook (startup/register/neokit/apply).

    Reconhece so o subconjunto de flags usado pelo hook/timer; qualquer token
    desconhecido cai no argparse completo (build_parser). Retorna
    (func, namespace, quiet) ou None.
    """
    if not argv:
        return None
    cmd, rest = argv[0], list(argv[1:])
    if cmd == "startup":
        return (cmd_startup, SimpleNamespace(), False) if not rest else None
    if cmd == "register":
        if all(t == "--quiet" for t in rest):
            return cmd_register, SimpleNamespace(quiet="--quiet" in rest), "--quiet" in rest
        return None
    if cmd in ("neokit", "fetch"):
        ns = SimpleNamespace(image=None, no_image=False, logo=False, verbose=False)
        i = 0
        while i < len(rest):
            t = rest[i]
            if t == "--no-image":
                ns.no_image = True
            elif t == "--logo":
                ns.logo = True
            elif t == "--verbose":
                ns.verbose = True
            elif t == "--image" and i + 1 < len(rest):
                i += 1
                ns.image = rest[i]
            elif t.startswith("--image="):
                ns.image = t.split("=", 1)[1]
            else:
                return None
            i += 1
        return _CMDS["cmd_neokit" if cmd == "neokit" else "cmd_fetch"], ns, False
    if cmd == "apply":
        ns = SimpleNamespace(target=None, all=False, rotation=False, no_notify=False, quiet=False)
        i = 0
        while i < len(rest):
            t = rest[i]
            if t == "--all":
                ns.all = True
            elif t == "--quiet":
                ns.quiet = True
            elif t == "--no-notify":
                ns.no_notify = True
            elif t == "--rotation":
                ns.rotation = True
            elif t == "--target" and i + 1 < len(rest):
                i += 1
                ns.target = rest[i]
            elif t.startswith("--target="):
                ns.target = t.split("=", 1)[1]
            else:
                return None
            i += 1
        return cmd_apply, ns, ns.quiet
    return None


def main(argv: list[str] | None = None) -> int:
    fast = _fast_dispatch(list(sys.argv[1:] if argv is None else argv))
    if fast is not None:
        func, args, quiet = fast
        if quiet:
            devnull = open(os.devnull, "w")
            sys.stdout = devnull
            sys.stderr = devnull
        ensure_dirs()
        return int(func(args))
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "quiet", False):
        devnull = open(os.devnull, "w")
        sys.stdout = devnull
        sys.stderr = devnull
    ensure_dirs()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
