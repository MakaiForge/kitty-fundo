#!/usr/bin/env python3
from __future__ import annotations

import os
import pty
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kitty_bg.config import load_config
from kitty_bg.manager import apply_neofetch
from PIL import Image

OLD_APPLY = Path.home() / ".config/neofetch_fundo/apply.sh"
OLD_RUN = Path.home() / ".config/neofetch_fundo/run.sh"
OLD_CONFIG = Path.home() / ".config/neofetch_fundo/config"
NEOFETCH_CONF = Path.home() / ".config/neofetch/config.conf"
TMP_BG = Path("/tmp/neofetch_bg.png")


def hr(title: str) -> None:
    print(f"\n=== {title} ===", flush=True)


def sh(cmd: list[str], timeout: int = 20) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def read_neofetch_conf() -> dict:
    out = {"path": str(NEOFETCH_CONF), "exists": NEOFETCH_CONF.exists()}
    if not NEOFETCH_CONF.exists():
        return out
    for line in NEOFETCH_CONF.read_text(errors="ignore").splitlines():
        for key in ("image_backend", "image_source", "image_size"):
            if line.startswith(key + "="):
                out[key] = line.strip()
    return out


def image_info(path: Path) -> dict:
    d = {"path": str(path), "exists": path.exists()}
    if not path.exists():
        return d
    st = path.stat()
    d["bytes"] = st.st_size
    d["mtime"] = st.st_mtime
    try:
        img = Image.open(path)
        d["size"] = list(img.size)
        d["mode"] = img.mode
        d["format"] = img.format
    except Exception as e:
        d["error"] = str(e)
    return d


def grep_aliases() -> list[str]:
    hits = []
    files = [
        Path.home() / ".bashrc",
        Path.home() / ".zshrc",
        Path.home() / ".profile",
        Path.home() / ".bash_profile",
        Path.home() / ".config/fish/config.fish",
    ]
    pat = re.compile(r"neofetch_fundo|alias\s+neofetch\s*=|/tmp/neofetch_bg\.png")
    for p in files:
        if not p.exists():
            continue
        for i, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
            if pat.search(line):
                hits.append(f"{p}:{i}:{line}")
    return hits


def run_pty_bash(cmd: str, timeout: int = 25) -> str:
    """Roda bash -ic em pty para simular terminal interativo."""
    master, slave = pty.openpty()
    try:
        proc = subprocess.Popen(
            ["bash", "-ic", cmd],
            stdin=slave, stdout=slave, stderr=slave,
            env={**os.environ, "TERM": "xterm-kitty"},
            close_fds=True,
        )
    finally:
        os.close(slave)
    chunks = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            # drena restante
            while True:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    data = b""
                if not data:
                    break
                chunks.append(data)
            break
        try:
            data = os.read(master, 65536)
        except OSError:
            data = b""
        if data:
            chunks.append(data)
        else:
            time.sleep(0.1)
    try:
        os.close(master)
    except Exception:
        pass
    try:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=3)
    except Exception:
        pass
    raw = b"".join(chunks)
    return raw.decode("utf-8", errors="ignore")


def main() -> int:
    hr("ESTADO ATUAL")
    print("python:", sys.executable)
    print("cwd:", os.getcwd())
    print("TMP_BG:", image_info(TMP_BG))
    print("NEOFETCH_CONF:", read_neofetch_conf())
    print("alias/hook hits:")
    for h in grep_aliases():
        print(" ", h)
    print("old files:")
    for p in (OLD_RUN, OLD_APPLY, OLD_CONFIG):
        print(" ", p, "exists=", p.exists())

    hr("GERAR IMAGEM COM SISTEMA NOVO")
    cfg = load_config()
    print("cfg.pasta:", cfg.pasta)
    print("cfg.neofetch_source:", repr(cfg.neofetch_source))
    print("cfg.neofetch_darken:", cfg.neofetch_darken)
    r = apply_neofetch(source=None, darken=cfg.neofetch_darken)
    print("apply_neofetch ok:", r.get("ok"))
    print("source_name:", r.get("source_name"))
    print("output:", r.get("output"))
    before = image_info(TMP_BG)
    print("image before shell test:", before)

    hr("SIMULAR TERMINAL INTERATIVO (bash -ic)")
    # pergunta: o neofetch resolve para o binário real? alias ativo? script antigo roda?
    out = run_pty_bash(
        "echo __TYPE__; type neofetch 2>&1 | tail -2; "
        "echo __ALIAS__; alias neofetch 2>&1 | tail -2; "
        "echo __WHICH__; command -v neofetch 2>&1 | tail -2; "
        "echo __CONF__; grep -n '^image_source=\\|^image_backend=\\|^image_size=' ~/.config/neofetch/config.conf 2>&1 | tail -5; "
        "echo __DONE__",
        timeout=30,
    )
    # mostra só linhas relevantes
    for line in out.splitlines():
        if any(k in line for k in ("__TYPE__", "__ALIAS__", "__WHICH__", "__CONF__", "__DONE__", "neofetch", "image_", "alias")):
            print(line[:400])

    hr("VERIFICAR SE SCRIPT ANTIGO SOBRESCREVEU A IMAGEM")
    after = image_info(TMP_BG)
    print("image after shell test:", after)
    suspicious_old = False
    if before.get("exists") and after.get("exists"):
        same_size_bytes = before.get("bytes") == after.get("bytes")
        before_dim = tuple(before.get("size") or [])
        after_dim = tuple(after.get("size") or [])
        print("same bytes:", same_size_bytes)
        print("before dim:", before_dim, "after dim:", after_dim)
        # script antigo força 250x200!
        if after_dim == (250, 200):
            suspicious_old = True
            print("SUSPEITA: imagem virou 250x200 (padrão do script antigo)!")
        elif after_dim != before_dim and after_dim != ():
            print("AVISO: dimensão mudou após shell interativo")
        else:
            print("OK: imagem não foi substituída pelo formato antigo 250x200")

    hr("VERIFICAR CHAMADORES DO SCRIPT ANTIGO")
    callers = []
    # procura referências ao neofetch_fundo/run.sh fora do próprio dir
    for base in [Path.home()/".bashrc", Path.home()/".zshrc", Path.home()/".profile", Path.home()/".bash_profile"]:
        if not base.exists():
            continue
        txt = base.read_text(errors="ignore")
        for i, line in enumerate(txt.splitlines(), 1):
            if "neofetch_fundo/run.sh" in line and not line.lstrip().startswith("#"):
                callers.append(f"ATIVO {base}:{i}:{line}")
            elif "neofetch_fundo/run.sh" in line:
                callers.append(f"comentado {base}:{i}:{line}")
    print("callers:")
    for c in callers:
        print(" ", c)
    if not any(c.startswith("ATIVO") for c in callers):
        print(" OK: nenhum chamador ativo do run.sh antigo")

    hr("LIMPEZA (se necessário)")
    active = [c for c in callers if c.startswith("ATIVO")]
    if active or suspicious_old:
        print("Problema detectado -> limpando chamadores ativos e desativando scripts antigos")
        # comenta linhas ativas em rc files
        for base in [Path.home()/".bashrc", Path.home()/".zshrc", Path.home()/".profile", Path.home()/".bash_profile"]:
            if not base.exists():
                continue
            lines = base.read_text(errors="ignore").splitlines()
            changed = False
            new = []
            for line in lines:
                if "neofetch_fundo/run.sh" in line and not line.lstrip().startswith("#"):
                    new.append("# DESATIVADO-por-kitty-fundo: " + line)
                    changed = True
                else:
                    new.append(line)
            if changed:
                base.write_text("\n".join(new) + "\n")
                print(" patched:", base)
        # desativa scripts antigos renomeando
        for p in (OLD_RUN, OLD_APPLY):
            if p.exists():
                bak = p.with_name(p.name + ".disabled")
                if not bak.exists():
                    p.rename(bak)
                    print(" renomeado:", p, "->", bak)
                else:
                    print(" já desativado:", bak)
        # regenera imagem com nosso sistema
        r2 = apply_neofetch(source=None, darken=cfg.neofetch_darken)
        print("reaplicou neofetch:", r2.get("ok"), r2.get("source_name"), image_info(TMP_BG).get("size"))
    else:
        print("Nada a limpar. Sistema novo está ativo.")

    hr("RESULTADO FINAL")
    final = image_info(TMP_BG)
    conf = read_neofetch_conf()
    print("image:", final)
    print("conf:", conf)
    # verdict
    ok = (
        conf.get("image_source") == 'image_source="/tmp/neofetch_bg.png"'
        and conf.get("image_backend") == 'image_backend="kitty"'
        and final.get("exists")
        and tuple(final.get("size") or []) != (250, 200)
        and not any(c.startswith("ATIVO") for c in callers)
    )
    print("VERDICT:", "OK - sistema novo ativo" if ok else "ATENÇÃO - ver detalhes acima")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
