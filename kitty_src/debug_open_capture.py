#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kitty_bg.picker import make_background
from kitty_bg.config import load_config


def run(cmd, **kw):
    print(f"[run] {' '.join(cmd)}")
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    print(f"  rc={r.returncode}")
    if r.stdout.strip():
        print(f"  stdout: {r.stdout.strip()[:500]}")
    if r.stderr.strip():
        print(f"  stderr: {r.stderr.strip()[:500]}")
    return r


def main() -> int:
    cfg = load_config()
    kitten = shutil.which("kitten") or shutil.which("kitty")
    kitty = shutil.which("kitty")
    if not kitty or not kitten:
        print("ERRO: kitty/kitten não encontrado")
        return 2

    stamp = str(int(time.time()))
    sock = f"/tmp/kitty_fundo_lab_{stamp}.sock"
    env_out = Path(f"/tmp/kitty_fundo_lab_{stamp}.env.json")
    for p in (sock, env_out):
        try:
            os.unlink(p)
        except Exception:
            pass

    # script interno: captura env via python e grava arquivo, depois mantém shell aberto
    helper = Path(f"/tmp/kitty_fundo_lab_{stamp}_helper.py")
    helper.write_text(
        "import os, json\n"
        "d = {k:v for k,v in os.environ.items() if k.startswith('KITTY_') or k in ('TERM','SHELL','PWD','COLORTERM')}\n"
        "d['pid'] = os.getpid()\n"
        "d['ppid'] = os.getppid()\n"
        f"open({str(env_out)!r},'w',encoding='utf-8').write(json.dumps(d, ensure_ascii=False, indent=2))\n"
        "print('[kitty-lab] env capturado')\n"
        "print(json.dumps(d, ensure_ascii=False))\n",
        encoding='utf-8'
    )
    inner = f"python3 {str(helper)!r}; echo '[kitty-lab] pronto'; exec sleep 120"

    cmd = [
        kitty, "--detach",
        f"--listen-on=unix:{sock}",
        "--title", "KITTY_FUNDO_LAB",
        "bash", "-lc", inner,
    ]
    print("=== ABRINDO KITTY DE TESTE ===")
    print("socket:", sock)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(2)
    print("launcher rc:", p.poll())

    print("\n=== SOCKET ===")
    print("sock exists:", os.path.exists(sock))

    print("\n=== ENV CAPTURADO (arquivo) ===")
    for _ in range(10):
        if env_out.exists():
            break
        time.sleep(0.3)
    if env_out.exists():
        print(env_out.read_text())
    else:
        print("arquivo não criado ainda")

    print("\n=== kitten @ ls (via --to socket) ===")
    ls = run([kitten, "@", "--to", f"unix:{sock}", "ls"])
    windows = []
    if ls.returncode == 0:
        try:
            data = json.loads(ls.stdout)
            for osw in data:
                for tab in osw.get("tabs", []):
                    for w in tab.get("windows", []):
                        windows.append({
                            "os_window_id": osw.get("id"),
                            "tab_id": tab.get("id"),
                            "window_id": w.get("id"),
                            "pid": w.get("pid"),
                            "title": w.get("title"),
                        })
        except Exception as e:
            print("  parse error:", e)
    print("windows:", json.dumps(windows, ensure_ascii=False, indent=2))

    print("\n=== TESTE: aplicar fundo via kitten @ --to (janela específica) ===")
    if windows:
        meta = make_background(cfg)
        print("imagem:", meta["source_name"])
        print("output:", meta["output"])
        wid = windows[0]["window_id"]
        r = run([kitten, "@", "--to", f"unix:{sock}", "set-background-image", "--match", f"id:{wid}", meta["output"]])
        print("aplicou:", r.returncode == 0, "window_id=", wid)
    else:
        print("nenhuma janela encontrada")

    print("\n=== FECHAR JANELA DE TESTE ===")
    run([kitten, "@", "--to", f"unix:{sock}", "close-window"])

    print("\n=== RESUMO ===")
    print(json.dumps({
        "sock_exists": os.path.exists(sock),
        "env_captured": env_out.exists(),
        "ls_ok": ls.returncode == 0,
        "windows_found": len(windows),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
