#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

import kitty_fundo_app as app_mod
from kitty_bg.config import load_config


def main() -> int:
    print("[debug] python=", sys.executable, flush=True)
    print("[debug] app_mod file=", app_mod.__file__, flush=True)
    print("[debug] cwd=", os.getcwd(), flush=True)

    cfg = load_config()
    print("[debug] cfg.neofetch_source=", repr(cfg.neofetch_source), flush=True)
    print("[debug] cfg.pasta=", repr(cfg.pasta), flush=True)

    app = QApplication.instance() or QApplication([sys.argv[0], "-platform", "offscreen"])
    print("[debug] qapp ok", flush=True)

    w = app_mod.MainWindow()
    print("[debug] MainWindow created", flush=True)

    # seleciona aba neofetch
    for i in range(w.tabs.count()):
        if w.tabs.tabText(i).lower().startswith("neokit") or w.tabs.tabText(i).lower().startswith("neofetch"):
            w.tabs.setCurrentIndex(i)
            print("[debug] tab=", i, w.tabs.tabText(i), flush=True)
            break

    steps = []

    def do_save():
        try:
            print("[debug] STEP save:start", flush=True)
            w.save_neofetch_config()
            print("[debug] STEP save:ok status=", w.status.text(), flush=True)
            steps.append("save_ok")
        except Exception:
            traceback.print_exc()
            steps.append("save_err")

    def do_preview():
        try:
            print("[debug] STEP preview:start", flush=True)
            w.update_neofetch_preview()
            print("[debug] STEP preview:scheduled status=", w.status.text(), flush=True)
            steps.append("preview_scheduled")
        except Exception:
            traceback.print_exc()
            steps.append("preview_err")

    def do_apply():
        try:
            print("[debug] STEP apply:start", flush=True)
            w.apply_neofetch_now()
            print("[debug] STEP apply:scheduled status=", w.status.text(), flush=True)
            steps.append("apply_scheduled")
        except Exception:
            traceback.print_exc()
            steps.append("apply_err")

    def check_later():
        print("[debug] CHECK status=", w.status.text(), flush=True)
        print("[debug] CHECK nf_info=", getattr(w, 'nf_info', None).text() if hasattr(w,'nf_info') else None, flush=True)
        print("[debug] steps=", steps, flush=True)
        # finish
        app.quit()

    # sequência com delays (deixa event loop rodar threads)
    QTimer.singleShot(200, do_save)
    QTimer.singleShot(800, do_preview)
    QTimer.singleShot(4000, do_apply)
    QTimer.singleShot(9000, check_later)
    QTimer.singleShot(12000, app.quit)

    print("[debug] entering event loop", flush=True)
    rc = app.exec()
    print("[debug] event loop exit rc=", rc, flush=True)
    print("[debug] final status=", w.status.text(), flush=True)
    print("[debug] final steps=", steps, flush=True)
    ok = "save_ok" in steps and "preview_scheduled" in steps and "apply_scheduled" in steps
    print("[debug] VERDICT=", "OK" if ok else "FAIL", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
