#!/usr/bin/env bash
# Troca o fundo de TODAS as janelas registradas (equivalente ao Alt+W).
DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$DIR/kitty_fundo_cli.py" apply --all "$@"
