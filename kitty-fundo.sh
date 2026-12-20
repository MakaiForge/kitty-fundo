#!/usr/bin/env bash
# Abre a interface do Kitty Fundo (GUI PyQt6).
DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$DIR/kitty_fundo_app.py" "$@"
