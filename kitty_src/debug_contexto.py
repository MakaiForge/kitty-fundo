#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kitty_bg.config import load_config, config_summary
from kitty_bg.kitty_ctl import inside_kitty, kitty_env, list_kitty_windows
from kitty_bg.picker import list_images, make_background


def print_kv(title: str, data: dict) -> None:
    print(f"\n== {title} ==")
    for k, v in data.items():
        print(f"{k}: {v}")


def detect_launch_context() -> dict:
    """Mostra pistas de como este processo foi lançado."""
    env = kitty_env()
    pid = os.getpid()
    ppid = os.getppid()
    # árvore de pais (simples)
    chain = []
    cur = pid
    for _ in range(8):
        try:
            out = subprocess.run(
                ["ps", "-o", "pid=,ppid=,comm=,args=", "-p", str(cur)],
                capture_output=True, text=True, timeout=2
            ).stdout.strip()
            chain.append(out)
            # pega ppid
            ppid_line = subprocess.run(
                ["ps", "-o", "ppid=", "-p", str(cur)],
                capture_output=True, text=True, timeout=2
            ).stdout.strip()
            if not ppid_line:
                break
            nxt = int(ppid_line)
            if nxt <= 1 or nxt == cur:
                break
            cur = nxt
        except Exception:
            break

    # checa se PID do kitty é dono deste shell
    kitty_pid = env.get("KITTY_PID")
    same_kitty_process = None
    if kitty_pid:
        try:
            same_kitty_process = os.path.exists(f"/proc/{kitty_pid}")
        except Exception:
            same_kitty_process = None

    return {
        "pid": pid,
        "ppid": ppid,
        "cwd": os.getcwd(),
        "inside_kitty_env": inside_kitty(),
        "KITTY_PID": env.get("KITTY_PID"),
        "KITTY_WINDOW_ID": env.get("KITTY_WINDOW_ID"),
        "KITTY_LISTEN_ON": env.get("KITTY_LISTEN_ON"),
        "TERM": env.get("TERM"),
        "TERM_PROGRAM": env.get("TERM_PROGRAM"),
        "kitty_pid_existe_no_proc": same_kitty_process,
        "parent_chain": chain,
    }


def simulate_cases() -> list[dict]:
    """Simula cenários de abertura sem tocar em janelas reais."""
    cases = []

    # caso 1: nova janela aberta pelo menu/launcher (kitty normal)
    # => shell dentro do kitty recebe KITTY_PID e KITTY_WINDOW_ID
    cases.append({
        "caso": "Abrir Kitty pelo menu/launcher (nova instância/janela normal)",
        "KITTY_PID": "12345 (do kitty novo)",
        "KITTY_WINDOW_ID": "1 (ou N da janela)",
        "detecta_inside_kitty": True,
        "o_que_acontece": "Hook roda no shell; apply detecta env e aplica fundo só nessa janela.",
        "risco_interferir_outras": "Não (sinal só no KITTY_PID atual; e match por window_id quando kitten @ funciona).",
    })

    # caso 2: nova aba/janela aberta a partir de outro kitty (kitty @ launch)
    cases.append({
        "caso": "Abrir nova aba/janela a partir de outro Kitty (Ctrl+Shift+Enter / kitty @ launch)",
        "KITTY_PID": "pode ser mesmo PID (single-instance) ou outro",
        "KITTY_WINDOW_ID": "ID diferente (único por janela)",
        "detecta_inside_kitty": True,
        "o_que_acontece": "Hook roda no novo shell; aplica só na janela nova.",
        "risco_interferir_outras": "Baixo. Se kitten @ funcionar, usa --match id:$KITTY_WINDOW_ID (perfeito). Se cair no fallback SIGUSR1 no PID compartilhado, pode recarregar config do processo inteiro; por isso preferimos kitten @.",
    })

    # caso 3: kitty single-instance
    cases.append({
        "caso": "Kitty em modo single-instance (várias janelas, 1 processo)",
        "KITTY_PID": "mesmo PID para várias janelas",
        "KITTY_WINDOW_ID": "diferente por janela",
        "detecta_inside_kitty": True,
        "o_que_acontece": "Cada janela tem window_id próprio. O apply deve usar kitten @ --match id:<window_id>.",
        "risco_interferir_outras": "Se remote control (kitten @) indisponível e cair em SIGUSR1 no PID compartilhado, pode afetar outras janelas do mesmo processo. Solução: manter allow_remote_control yes.",
    })

    # caso 4: abrir app de configurações (nossa GUI) fora do kitty
    cases.append({
        "caso": "Abrir a GUI de configurações fora do Kitty (menu/atalho)",
        "KITTY_PID": None,
        "KITTY_WINDOW_ID": None,
        "detecta_inside_kitty": False,
        "o_que_acontece": "GUI abre normal; botão 'Trocar fundo desta janela' atualiza config mas não tem janela kitty alvo.",
        "risco_interferir_outras": "Não aplica em janelas existentes; só grava config/default para próxima.",
    })

    # caso 5: abrir kitty pelo terminal de outro app
    cases.append({
        "caso": "Abrir kitty a partir de outro terminal/app (ex: gnome-terminal roda `kitty`)",
        "KITTY_PID": "PID do novo kitty",
        "KITTY_WINDOW_ID": "ID da janela nova",
        "detecta_inside_kitty": True,
        "o_que_acontece": "O shell dentro do novo kitty terá env do kitty; hook aplica só nele.",
        "risco_interferir_outras": "Não.",
    })

    # caso 6: script rodado manualmente sem kitty
    cases.append({
        "caso": "Rodar trocar_fundo_kitty.sh fora do kitty",
        "KITTY_PID": None,
        "KITTY_WINDOW_ID": None,
        "detecta_inside_kitty": False,
        "o_que_acontece": "Atualiza background.conf/default; não envia SIGUSR1 para ninguém.",
        "risco_interferir_outras": "Não.",
    })

    return cases


def main() -> int:
    print("=== DEBUG CONTEXTO - Kitty Fundo ===")
    ctx = detect_launch_context()
    print_kv("CONTEXTO ATUAL (processo real)", ctx)

    cfg = load_config()
    print_kv("CONFIG", config_summary(cfg))

    wins = list_kitty_windows()
    print("\n== JANELAS KITTY VISÍVEIS (remote control) ==")
    print(json.dumps(wins, ensure_ascii=False, indent=2))

    print("\n== CENÁRIOS (simulação/expectativa) ==")
    for c in simulate_cases():
        print("\n- " + c["caso"])
        for k, v in c.items():
            if k == "caso":
                continue
            print(f"  {k}: {v}")

    print("\n== CONCLUSÃO ==")
    env = kitty_env()
    if inside_kitty():
        print(f"Você ESTÁ dentro do kitty. window_id={env.get('KITTY_WINDOW_ID')} pid={env.get('KITTY_PID')}")
        print("O apply vai mirar só esta janela.")
    else:
        print("Você NÃO está dentro do kitty.")
        print("O apply não tem alvo de janela; só atualiza config/default.")
    print("Se abrir um Kitty novo pelo menu, o shell dentro dele terá KITTY_PID/KITTY_WINDOW_ID próprios -> hook aplica só nele.")
    print("Caso crítico: kitty single-instance + fallback sem kitten @ (SIGUSR1 no PID compartilhado) pode recarregar o processo todo.")
    print("Mitigação: allow_remote_control yes + kitten @ --match id:$KITTY_WINDOW_ID (preferido).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
