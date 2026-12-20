#!/usr/bin/env bash
# Wrapper de compatibilidade: lógica real em Python (kitty_fundo_cli.py).
DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$DIR/kitty_fundo_cli.py" apply --quiet "$@"
