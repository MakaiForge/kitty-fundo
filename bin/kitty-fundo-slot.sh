#!/usr/bin/env bash
# Uso: kitty-fundo-slot.sh 1
exec "${KFUNDO:-$HOME/.local/bin/kfundo}" apply --target "${1:-1}" --quiet
