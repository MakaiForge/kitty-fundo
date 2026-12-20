#!/usr/bin/env bash
# Kitty Fundo - instalador remoto.
# Baixa o repositório para ~/kitty (ou KITTY_FUNDO_DIR) e instala tudo.
#
# Uso:
#   curl -fsSL https://raw.githubusercontent.com/<voce>/kitty-fundo/main/bootstrap.sh | bash
#   bash bootstrap.sh [url-do-repo-ou-tarball]
#   KITTY_FUNDO_DIR=/opt/kitty bash bootstrap.sh
set -euo pipefail

REPO_URL="${1:-${KITTY_FUNDO_REPO:-https://github.com/kitty-cunston/kitty-fundo.git}}"
INSTALL_DIR="${KITTY_FUNDO_DIR:-$HOME/kitty}"

say() { printf '\033[1;36m[bootstrap]\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m[erro]\033[0m %s\n' "$*" >&2; exit 1; }

command -v bash >/dev/null 2>&1 || die "bash não encontrado"
command -v python3 >/dev/null 2>&1 || die "python3 não encontrado (instale python3 antes)"

say "repositório: $REPO_URL"
say "destino: $INSTALL_DIR"

# 1) baixar / atualizar o código
if [ -d "$INSTALL_DIR/.git" ]; then
    say "atualizando checkout existente..."
    git -C "$INSTALL_DIR" fetch --all --prune
    git -C "$INSTALL_DIR" pull --ff-only || say "aviso: pull falhou; seguindo com a versão local"
elif command -v git >/dev/null 2>&1; then
    say "clonando via git..."
    mkdir -p "$(dirname "$INSTALL_DIR")"
    git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
else
    # fallback: baixa o tarball da branch main sem git
    say "git ausente; baixando tarball da branch main..."
    mkdir -p "$INSTALL_DIR"
    url="${REPO_URL%.git}/archive/refs/heads/main.tar.gz"
    tmp="$(mktemp -d)"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$url" -o "$tmp/repo.tar.gz"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$tmp/repo.tar.gz" "$url"
    else
        die "sem git, curl ou wget para baixar o projeto"
    fi
    tar -xzf "$tmp/repo.tar.gz" -C "$tmp"
    src="$(find "$tmp" -maxdepth 1 -mindepth 1 -type d | head -n1)"
    [ -n "$src" ] || die "tarball inválido"
    cp -a "$src/." "$INSTALL_DIR/"
    rm -rf "$tmp"
fi

[ -f "$INSTALL_DIR/install.sh" ] || die "install.sh não encontrado em $INSTALL_DIR"

# 2) instalar
say "executando instalador..."
chmod +x "$INSTALL_DIR/install.sh" "$INSTALL_DIR/install.py" 2>/dev/null || true
cd "$INSTALL_DIR"
bash ./install.sh

say "pronto. Launcher: ~/.local/bin/kfundo"
say "Teste: kfundo status"
