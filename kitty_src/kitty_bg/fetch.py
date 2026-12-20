from __future__ import annotations
# Compat: fetch -> neokit
from .neokit import *  # noqa: F401,F403
from .neokit import main, render_neokit as render_fetch, collect_info

if __name__ == "__main__":
    raise SystemExit(main())
