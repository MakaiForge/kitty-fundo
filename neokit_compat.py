#!/usr/bin/env python3
"""Compat wrapper: abre o app unificado Kitty Fundo (NeoKit/Terminal).

O app antigo (neokit_legacy.py) sobrescrevia configs. Use kitty_fundo_app.py.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "kitty_fundo_app.py"

def main() -> int:
    print("[kitty_fundo] wrapper legado; abrindo kitty_fundo_app.py (app unificado / NeoKit).")
    print(f"[kitty_fundo] app={APP}")
    os.execv(sys.executable, [sys.executable, str(APP), *sys.argv[1:]])

if __name__ == "__main__":
    raise SystemExit(main())
