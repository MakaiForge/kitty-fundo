#!/usr/bin/env python3
from __future__ import annotations

import argparse
import fcntl
import json
import os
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
from kitty_bg.picker import cleanup_old_backgrounds, list_images, make_background  # noqa: E402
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

    def acquire(self, blocking: bool = False) -> bool:
        self.fd = open(self.path, "w", encoding="utf-8")
        try:
            flag = fcntl.LOCK_EX
            if not blocking:
                flag |= fcntl.LOCK_NB
            fcntl.flock(self.fd.fileno(), flag)
            self.fd.write(str(os.getpid()))
            self.fd.flush()
            return True
        except BlockingIOError:
            try:
                self.fd.close()
            except Exception:
                pass
            self.fd = None
            return False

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
    if not lk.acquire(blocking=False):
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
        "windows_registered": list_registered_windows(cleanup=True),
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
    print(json.dumps(config_summary(cfg), ensure_ascii=False, indent=2))
    errs = cfg.validate()
    if errs:
        print("[kitty_fundo] aviso: config ainda inválida:", "; ".join(errs))
        return 2
    return 0


def cmd_ensure_remote(_args: argparse.Namespace) -> int:
    r = ensure_kitty_remote_control()
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0


def cmd_register(_args: argparse.Namespace) -> int:
    r = register_current_window()
    log_event("register", ok=r.get("ok"), window_id=r.get("window_id"), kitty_pid=r.get("kitty_pid"), cwd=r.get("cwd"))
    print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
    return 0 if r.get("ok") else 1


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
    app = str(Path(__file__).resolve().parent / 'kitty_fundo_app.py')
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
        r = subprocess.run(cmd, capture_output=True, text=True)
        print(f"$ {' '.join(cmd)}")
        print(f"  rc={r.returncode}")
        if r.stdout.strip(): print('  stdout:', r.stdout.strip()[:300])
        if r.stderr.strip(): print('  stderr:', r.stderr.strip()[:300])
    log_event("install_service", path=str(service_path))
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
    cli = str(Path(__file__).resolve())
    inner = f"python3 {json.dumps(cli)} register; python3 {json.dumps(cli)} apply; exec {os.environ.get('SHELL','/bin/bash')}"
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
    return f"""[Desktop Entry]
Type=Application
Name={display}
Exec={exec_cmd}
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
            content = "#!/usr/bin/env bash\nexec python3 " + json.dumps(str(root / 'kitty_fundo_cli.py')) + " apply --all --quiet\n"
        else:
            content = "#!/usr/bin/env bash\nexec python3 " + json.dumps(str(root / 'kitty_fundo_cli.py')) + f" apply --target {target} --quiet\n"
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
    print(f"[kitty_fundo] desktop detectado: XDG_CURRENT_DESKTOP={desktop!r} DESKTOP_SESSION={session!r}")

    if 'KDE' in desktop or 'PLASMA' in desktop or 'PLASMA' in session:
        _install_kde_shortcuts(desktop_names)
    elif 'XFCE' in desktop:
        _install_xfce_shortcuts(desktop_names)
    elif 'GNOME' in desktop:
        _install_gnome_shortcuts(desktop_names)
    else:
        print("[kitty_fundo] desktop não reconhecido para auto-atalho; scripts/.desktop instalados.")
        print("[kitty_fundo] Configure manualmente no atalho global do seu DE apontando para os scripts em:")
        print(f"  {bin_dir}")

    print("[kitty_fundo] garantindo hook do shell...")
    cmd_install_hook(argparse.Namespace(rc=None))
    print("[kitty_fundo] garantindo keybinds do kitty...")
    cfg = load_config()
    p = generate_keybinds_conf(cfg)
    print(f"[kitty_fundo] keybinds kitty: {p}")
    ensure_keybinds_include()
    log_event('install_shortcuts', desktop=desktop, scripts=str(bin_dir))
    return 0


def _install_kde_shortcuts(desktop_names: dict) -> None:
    for name, (desktop_name, display, key, _exec) in desktop_names.items():
        cmd = ['kwriteconfig6', '--file', 'kglobalshortcutsrc', '--group', 'services', '--group', desktop_name, '--key', '_launch', f'{key},none,{display}']
        r = subprocess.run(cmd, capture_output=True, text=True)
        print(f"$ {' '.join(cmd)}")
        print(f"  rc={r.returncode} {(r.stderr or '').strip()}")
    # reload via dbus (best effort)
    r = subprocess.run(['qdbus6', 'org.kde.kglobalaccel', '/kglobalaccel', 'org.kde.KGlobalAccel.blockGlobalShortcuts', 'false'], capture_output=True, text=True)
    print(f"[kitty_fundo] kglobalaccel poke rc={r.returncode} {(r.stderr or r.stdout).strip()[:120]}")
    print("[kitty_fundo] KDE: atalhos gravados. Se não ativarem de imediato: faça logoff/login da sessão KDE.")


def _install_xfce_shortcuts(desktop_names: dict) -> None:
    for name, (desktop_name, display, key, exec_path) in desktop_names.items():
        xf = key.replace('Ctrl+', '<Primary>').replace('Alt+', '<Alt>').lower()
        prop = f"/commands/custom/{xf}"
        cmd = ['xfconf-query', '-c', 'xfce4-keyboard-shortcuts', '-p', prop, '-n', '-t', 'string', '-s', exec_path]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            # tenta criar/atualizar
            cmd2 = ['xfconf-query', '-c', 'xfce4-keyboard-shortcuts', '-p', prop, '-s', exec_path]
            r = subprocess.run(cmd2, capture_output=True, text=True)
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
        gkey = key.replace('Ctrl+Alt+', '<Primary><Alt>')
        for prop, val in [('name', display), ('command', exec_path), ('binding', gkey)]:
            cmd = ['gsettings', 'set', f'org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:{path}', prop, val]
            r = subprocess.run(cmd, capture_output=True, text=True)
            print(f"$ gsettings set ... {prop}={val!r} rc={r.returncode} {(r.stderr or '').strip()[:120]}")
    r = subprocess.run(['gsettings', 'get', 'org.gnome.settings-daemon.plugins.media-keys', 'custom-keybindings'], capture_output=True, text=True)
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
    r = subprocess.run(cmd, capture_output=True, text=True)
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

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kitty_fundo", description="Fundo aleatório por janela do Kitty (Python)")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("apply", help="Aplica fundo aleatório (padrão: janela atual)")
    a.add_argument("--target", help="current (padrão), all, slot número (1..N), win:<id>")
    a.add_argument("--all", action="store_true", help="aplica em todas as janelas registradas")
    a.add_argument("--json", action="store_true")
    a.add_argument("--quiet", action="store_true")
    a.add_argument("--no-notify", action="store_true", help="Não mostrar notificação desktop")
    a.set_defaults(func=cmd_apply)

    s = sub.add_parser("status", help="Mostra configuração e ambiente")
    s.set_defaults(func=cmd_status)

    d = sub.add_parser("diagnose", help="Diagnóstico completo")
    d.set_defaults(func=cmd_diagnose)

    lw = sub.add_parser("list-windows", help="Lista janelas (registry + remote control)")
    lw.set_defaults(func=cmd_list_windows)

    c = sub.add_parser("config", help="Salva configuração")
    c.add_argument("--pasta")
    c.add_argument("--escurecer", type=int)
    c.set_defaults(func=cmd_config)

    er = sub.add_parser("ensure-remote", help="Garante allow_remote_control no kitty.conf")
    er.set_defaults(func=cmd_ensure_remote)

    reg = sub.add_parser("register", help="Registra janela atual no estado local")
    reg.add_argument("--quiet", action="store_true")
    reg.set_defaults(func=cmd_register)

    ih = sub.add_parser("install-hook", help="Instala hook no shell rc")
    ih.add_argument("--rc")
    ih.set_defaults(func=cmd_install_hook)

    ot = sub.add_parser("open-test", help="Abre uma janela kitty de teste")
    ot.add_argument("--directory")
    ot.add_argument("--hold", action="store_true")
    ot.set_defaults(func=cmd_open_test)

    st = sub.add_parser("self-test", help="Teste automático com prints")
    st.set_defaults(func=cmd_self_test)

    lg = sub.add_parser("logs", help="Mostra últimas linhas do log")
    lg.add_argument("--lines", type=int, default=80)
    lg.set_defaults(func=cmd_logs)

    sa = sub.add_parser("stop-app", help="Mata só a GUI/tray (não toca nos terminais kitty)")
    sa.set_defaults(func=cmd_stop_app)

    isv = sub.add_parser("install-service", help="Instala serviço systemd --user para manter GUI/tray (opcional)")
    isv.set_defaults(func=cmd_install_service)

    ik = sub.add_parser("install-shortcuts", help="Instala scripts .sh + atalhos globais KDE/XFCE/GNOME + hook + keybinds kitty")
    ik.set_defaults(func=cmd_install_shortcuts)

    rt = sub.add_parser("rotate", help="Rotação automática global de fundo (systemd --user timer)")
    rt.add_argument("action", nargs="?", default="status", choices=["status", "enable", "disable", "start", "stop", "apply"])
    rt.add_argument("--minutes", type=int, help="Intervalo em minutos (1,5,10,20,30...)")
    rt.set_defaults(func=cmd_rotate)

    nf = sub.add_parser("neofetch", help="Gera/aplica imagem do neofetch (foto + escurecer/clarear)")
    nf.add_argument("--source", help="Imagem fonte (vazio=aleatória da pasta)")
    nf.add_argument("--output", help="Arquivo de saída (default /tmp/neofetch_bg.png)")
    nf.add_argument("--size", help="Tamanho neofetch (ex: 250px)")
    nf.add_argument("--backend", help="Backend neofetch (kitty/iterm2/chafa...)")
    nf.add_argument("--darken", type=int, help="-100..100 (negativo clareia, positivo escurece)")
    nf.add_argument("--save-config", action="store_true")
    nf.set_defaults(func=cmd_neofetch)

    ft = sub.add_parser("neokit", help="NeoKit: foto + infos do sistema (substitui neofetch, integrado ao kitty)")
    ft.add_argument("--image", help="Imagem a exibir (default: neofetch_output/current_background)")
    ft.add_argument("--no-image", action="store_true")
    ft.add_argument("--logo", action="store_true", help="forçar logo ASCII")
    ft.add_argument("--verbose", action="store_true")
    ft.set_defaults(func=cmd_neokit)

    ft2 = sub.add_parser("fetch", help="Alias de neokit")
    ft2.add_argument("--image")
    ft2.add_argument("--no-image", action="store_true")
    ft2.add_argument("--logo", action="store_true")
    ft2.add_argument("--verbose", action="store_true")
    ft2.set_defaults(func=cmd_fetch)

    return p


def main(argv: list[str] | None = None) -> int:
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
