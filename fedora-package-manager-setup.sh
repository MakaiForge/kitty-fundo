#!/usr/bin/env bash
set -Eeuo pipefail

# Instala ferramentas gráficas de pacotes no Fedora:
# - DNFdragora
# - plugin COPR do DNF5
# - DNF UI via COPR (interface gráfica moderna para pacotes)
#
# Uso: ./fedora-package-manager-setup.sh
# Para instalar apenas DNFdragora + COPR CLI: ./fedora-package-manager-setup.sh --dnfdragora-only

if [[ ! -r /etc/os-release ]]; then
  echo "[ERRO] Não foi possível identificar a distribuição." >&2
  exit 2
fi
. /etc/os-release
if [[ "${ID:-}" != "fedora" ]]; then
  echo "[ERRO] Este script é exclusivo do Fedora (ID=${ID:-desconhecido})." >&2
  exit 2
fi

WITH_DNF_UI=1
if [[ "${1:-}" == "--dnfdragora-only" ]]; then
  WITH_DNF_UI=0
elif [[ $# -gt 0 ]]; then
  echo "Uso: $0 [--dnfdragora-only]" >&2
  exit 2
fi

if ! command -v dnf >/dev/null 2>&1; then
  echo "[ERRO] DNF não encontrado." >&2
  exit 2
fi

echo "[1/3] Instalando DNFdragora e suporte a repositórios COPR..."
sudo dnf install -y dnfdragora dnf5-plugins

if [[ "$WITH_DNF_UI" -eq 1 ]]; then
  echo "[2/3] Habilitando COPR erikmn/dnf-ui..."
  sudo dnf -y copr enable erikmn/dnf-ui

  echo "[3/3] Instalando DNF UI..."
  sudo dnf install -y dnf-ui
else
  echo "[2/3] DNF UI/COPR gráfico ignorado por opção."
  echo "[3/3] Concluído."
fi

echo
echo "Instalação concluída."
echo "DNFdragora: procure por 'dnfdragora' no menu de aplicativos."
if [[ "$WITH_DNF_UI" -eq 1 ]]; then
  echo "DNF UI: procure por 'dnfui' no menu ou execute: dnfui"
  echo "COPR habilitado: erikmn/dnf-ui"
fi
echo "COPR pela linha de comando: dnf copr list"
