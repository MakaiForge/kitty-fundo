#!/usr/bin/env python3
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    print(f"[install] $ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, check=check)


def has(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def distro_id() -> str:
    for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
        if line.startswith("ID="):
            return line.split("=", 1)[1].strip().strip('"').lower()
    return ""


def pkg_manager() -> str | None:
    distro = distro_id()
    if distro in {"arch", "cachyos", "manjaro", "endeavouros", "garuda"} and has("pacman"):
        return "pacman"
    if distro in {"ubuntu", "debian", "linuxmint", "pop"} and has("apt-get"):
        return "apt-get"
    if distro in {"fedora"} and has("dnf"):
        return "dnf"
    if distro.startswith("opensuse") and has("zypper"):
        return "zypper"

    # Fallback for derivatives and systems with an unusual ID.
    for name in ("pacman", "apt-get", "dnf", "zypper"):
        if has(name):
            return name
    return None


def check() -> dict[str, bool]:
    return {
        "python3": has("python3"),
        "kitty": has("kitty"),
        "kitten": has("kitten"),
        "magick": has("magick") or has("convert"),
        "pillow": _py_import("PIL"),
        "pyqt6": _py_import("PyQt6"),
    }


def _py_import(name: str) -> bool:
    try:
        __import__(name)
        return True
    except Exception:
        return False


def package_names(mgr: str) -> dict[str, str]:
    # One package name per dependency; names are specific to each distro family.
    return {
        "pacman": {
            "kitty": "kitty",
            "magick": "imagemagick",
            "pyqt6": "python-pyqt6",
            "pillow": "python-pillow",
        },
        "apt-get": {
            "kitty": "kitty",
            "magick": "imagemagick",
            "pyqt6": "python3-pyqt6",
            "pillow": "python3-pil",
        },
        "dnf": {
            "kitty": "kitty",
            "magick": "ImageMagick",
            "pyqt6": "python3-pyqt6",
            "pillow": "python3-pillow",
        },
        "zypper": {
            "kitty": "kitty",
            "magick": "ImageMagick",
            "pyqt6": "python3-qt6",
            "pillow": "python3-Pillow",
        },
    }[mgr]


def install_system_deps(mgr: str, status: dict[str, bool]) -> None:
    mapping = package_names(mgr)
    needed = []
    for key in ("kitty", "magick", "pyqt6", "pillow"):
        # kitten is supplied by the Kitty package on supported distributions.
        check_key = "kitty" if key == "kitty" else key
        if not status.get(check_key, False):
            pkg = mapping[key]
            if pkg not in needed:
                needed.append(pkg)

    if not needed:
        print("[install] dependências de sistema já estão presentes.")
        return

    print(f"[install] pacotes de sistema necessários: {', '.join(needed)}")
    if mgr == "pacman":
        run(["sudo", "pacman", "-S", "--needed", *needed])
    elif mgr == "apt-get":
        run(["sudo", "apt-get", "update"])
        run(["sudo", "apt-get", "install", "-y", *needed])
    elif mgr == "dnf":
        run(["sudo", "dnf", "install", "-y", *needed])
    elif mgr == "zypper":
        run(["sudo", "zypper", "--non-interactive", "install", *needed])


def ensure_runtime_setup() -> None:
    sys.path.insert(0, str(ROOT))
    from kitty_bg.config import (
        ensure_dirs, load_config, save_config, config_summary,
        generate_keybinds_conf, ensure_keybinds_include,
    )
    from kitty_bg.kitty_ctl import ensure_kitty_remote_control
    from kitty_bg.paths import record_location

    ensure_dirs()
    cfg = load_config()
    save_config(cfg)
    loc = record_location(ROOT)
    print(f"[install] launcher estável: {loc.get('launcher')} (raiz={loc.get('root')})")
    rc = ensure_kitty_remote_control()
    print(f"[install] kitty remote control: {rc}")
    kb = generate_keybinds_conf(cfg)
    print(f"[install] keybinds kitty: {kb}")
    inc = ensure_keybinds_include()
    print(f"[install] include keybinds: {inc}")
    print(f"[install] config: {config_summary(cfg)}")


def main() -> int:
    print("=== Kitty Fundo - Instalador mult distribuição ===")
    print(f"[install] sistema: {platform.platform()}")
    print(f"[install] Python: {sys.executable} ({sys.version.split()[0]})")
    print(f"[install] raiz: {ROOT}")

    mgr = pkg_manager()
    if not mgr:
        print("[ERRO] Não encontrei pacman, apt-get, dnf ou zypper.")
        return 2
    print(f"[install] gerenciador detectado: {mgr}")

    status = check()
    for key, value in status.items():
        print(f"  - {key}: {'OK' if value else 'FALTANDO'}")

    if not status["python3"]:
        print("[ERRO] Python 3 não foi encontrado.")
        return 2

    install_system_deps(mgr, status)
    status = check()

    print("[install] verificação após instalação:")
    for key, value in status.items():
        print(f"  - {key}: {'OK' if value else 'FALTANDO'}")

    required = ("kitty", "kitten", "magick", "pillow", "pyqt6")
    missing = [key for key in required if not status.get(key)]
    if missing:
        print("[ERRO] Dependências ainda ausentes: " + ", ".join(missing))
        print("[ERRO] Não vou usar pip global nem --break-system-packages.")
        print("[ERRO] Confira os repositórios habilitados e os nomes dos pacotes desta distribuição.")
        return 1

    ensure_runtime_setup()

    cli = ROOT / "kitty_fundo_cli.py"
    try:
        warm_cmd = [sys.executable, str(cli), "warm", "--count", "12"]
        if has("nice"):
            warm_cmd = ["nice", "-n", "10", *warm_cmd]
        subprocess.Popen(warm_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        print("[install] cache de fundos preparado em segundo plano (baixa prioridade).")
    except Exception as exc:
        print(f"[install] aviso: cache em segundo plano falhou: {exc}")

    print("\n[install] instalando hook + atalhos globais...")
    result = subprocess.run([sys.executable, str(cli), "install-shortcuts"], check=False)
    print(f"[install] install-shortcuts rc={result.returncode}")
    if result.returncode != 0:
        print("[AVISO] As dependências foram instaladas, mas a criação dos atalhos falhou.")
        return result.returncode

    print("\n[install] instalação concluída.")
    print("  - hook do shell e atalhos instalados")
    print("  - GUI opcional: ./kitty-fundo.sh")
    print(f"  - configurar pasta: {sys.executable} {cli} config --pasta '/caminho/fotos' --escurecer 30")
    print(f"  - diagnóstico: {sys.executable} {cli} diagnose")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
