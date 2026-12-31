"""Parser argparse do CLI (extraido de kitty_fundo_cli.py — Prompt 19).

build_parser(cmds) recebe o mapa nome->funcao do CLI; nenhuma importacao
circular e o comportamento/ajuda ficam identicos.
"""
from __future__ import annotations

import argparse


def build_parser(cmds) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kitty_fundo", description="Fundo aleatório por janela do Kitty (Python)")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("apply", help="Aplica fundo aleatório (padrão: janela atual)")
    a.add_argument("--target", help="current (padrão), all, slot número (1..N), win:<id>")
    a.add_argument("--all", action="store_true", help="aplica em todas as janelas registradas")
    a.add_argument("--json", action="store_true")
    a.add_argument("--quiet", action="store_true")
    a.add_argument("--no-notify", action="store_true", help="Não mostrar notificação desktop")
    a.add_argument("--rotation", action="store_true", help="Modo timer: respeita auto_rotate_enabled da config")
    a.set_defaults(func=cmds["cmd_apply"])

    s = sub.add_parser("status", help="Mostra configuração e ambiente")
    s.set_defaults(func=cmds["cmd_status"])

    d = sub.add_parser("diagnose", help="Diagnóstico completo")
    d.set_defaults(func=cmds["cmd_diagnose"])

    lw = sub.add_parser("list-windows", help="Lista janelas (registry + remote control)")
    lw.set_defaults(func=cmds["cmd_list_windows"])

    c = sub.add_parser("config", help="Salva configuração")
    c.add_argument("--pasta")
    c.add_argument("--escurecer", type=int)
    c.set_defaults(func=cmds["cmd_config"])

    er = sub.add_parser("ensure-remote", help="Garante allow_remote_control no kitty.conf")
    er.set_defaults(func=cmds["cmd_ensure_remote"])

    wm = sub.add_parser("warm", help="Prepara fundos convertidos para uso imediato")
    wm.add_argument("--count", type=int, default=12)
    wm.set_defaults(func=cmds["cmd_warm"])

    reg = sub.add_parser("register", help="Registra janela atual no estado local")
    reg.add_argument("--quiet", action="store_true")
    reg.set_defaults(func=cmds["cmd_register"])

    su = sub.add_parser("startup", help="Hook de abertura: register + apply (bg via fork) + neokit em 1 processo")
    su.set_defaults(func=cmds["cmd_startup"])

    rl = sub.add_parser("relocate", help="Grava location.json + launcher kfundo e regenera keybinds/hook/rotation")
    rl.add_argument("path", nargs="?", help="Nova raiz do app (padrão: pasta deste script)")
    rl.set_defaults(func=cmds["cmd_relocate"])

    ih = sub.add_parser("install-hook", help="Instala hook no shell rc")
    ih.add_argument("--rc")
    ih.set_defaults(func=cmds["cmd_install_hook"])

    ot = sub.add_parser("open-test", help="Abre uma janela kitty de teste")
    ot.add_argument("--directory")
    ot.add_argument("--hold", action="store_true")
    ot.set_defaults(func=cmds["cmd_open_test"])

    st = sub.add_parser("self-test", help="Teste automático com prints")
    st.set_defaults(func=cmds["cmd_self_test"])

    lg = sub.add_parser("logs", help="Mostra últimas linhas do log")
    lg.add_argument("--lines", type=int, default=80)
    lg.set_defaults(func=cmds["cmd_logs"])

    sa = sub.add_parser("stop-app", help="Mata só a GUI/tray (não toca nos terminais kitty)")
    sa.set_defaults(func=cmds["cmd_stop_app"])

    isv = sub.add_parser("install-service", help="Instala serviço systemd --user para manter GUI/tray (opcional)")
    isv.set_defaults(func=cmds["cmd_install_service"])

    ik = sub.add_parser("install-shortcuts", help="Instala scripts .sh + atalhos globais (KDE/GNOME/XFCE/Cinnamon/MATE/LXQt/i3/sway/Hyprland/sxhkd) + hook + keybinds kitty")
    ik.set_defaults(func=cmds["cmd_install_shortcuts"])

    rt = sub.add_parser("rotate", help="Rotação automática global de fundo (systemd --user timer)")
    rt.add_argument("action", nargs="?", default="status", choices=["status", "enable", "disable", "start", "stop", "apply"])
    rt.add_argument("--minutes", type=int, help="Intervalo em minutos (1,5,10,20,30...)")
    rt.set_defaults(func=cmds["cmd_rotate"])

    nf = sub.add_parser("neofetch", help="Gera/aplica imagem do neofetch (foto + escurecer/clarear)")
    nf.add_argument("--source", help="Imagem fonte (vazio=aleatória da pasta)")
    nf.add_argument("--output", help="Arquivo de saída (default /tmp/neofetch_bg.png)")
    nf.add_argument("--size", help="Tamanho neofetch (ex: 250px)")
    nf.add_argument("--backend", help="Backend neofetch (kitty/iterm2/chafa...)")
    nf.add_argument("--darken", type=int, help="-100..100 (negativo clareia, positivo escurece)")
    nf.add_argument("--save-config", action="store_true")
    nf.set_defaults(func=cmds["cmd_neofetch"])

    ft = sub.add_parser("neokit", help="NeoKit: foto + infos do sistema (substitui neofetch, integrado ao kitty)")
    ft.add_argument("--image", help="Imagem a exibir (default: neofetch_output/current_background)")
    ft.add_argument("--no-image", action="store_true")
    ft.add_argument("--logo", action="store_true", help="forçar logo ASCII")
    ft.add_argument("--verbose", action="store_true")
    ft.set_defaults(func=cmds["cmd_neokit"])

    ft2 = sub.add_parser("fetch", help="Alias de neokit")
    ft2.add_argument("--image")
    ft2.add_argument("--no-image", action="store_true")
    ft2.add_argument("--logo", action="store_true")
    ft2.add_argument("--verbose", action="store_true")
    ft2.set_defaults(func=cmds["cmd_fetch"])

    return p
