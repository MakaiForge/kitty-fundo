#!/usr/bin/env bash
# Uso: kitty-fundo-slot.sh 1
exec python3 "/home/cas/kitty/kitty_fundo_cli.py" apply --target "${1:-1}" --quiet
