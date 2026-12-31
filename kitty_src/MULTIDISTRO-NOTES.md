# Compatibilidade mult distribuição — Kitty Fundo

## O que foi ajustado

- O instalador principal detecta `pacman`, `apt-get`, `dnf` e `zypper`.
- Usa nomes de pacotes por família de distribuição.
- Instala dependências Python pelos pacotes do sistema.
- Remove o fallback `pip install --user`, evitando conflitos com PEP 668.
- Confere novamente Kitty, kitten, ImageMagick, Pillow e PyQt6 depois da instalação.
- Interrompe com erro explícito se alguma dependência continuar ausente.
- O NeoKit agora conta pacotes via pacman, RPM ou dpkg, além de Flatpak.

## Fedora: DNFdragora e COPR

Execute `./fedora-package-manager-setup.sh` para instalar DNFdragora, `dnf5-plugins` e a interface DNF UI pelo COPR `erikmn/dnf-ui`.

O COPR é adicionado ao sistema pelo script; isso é separado do instalador do Kitty Fundo. Para não habilitar o COPR de DNF UI, execute:

`./fedora-package-manager-setup.sh --dnfdragora-only`

O DNFdragora é instalado dos repositórios Fedora. O DNF UI é uma alternativa adicional e vem do COPR indicado.

## Limites da verificação

O código foi validado estaticamente (sintaxe Python e shell). Não executei o instalador nem instalei pacotes neste ambiente, porque isso alteraria o sistema em que estou trabalhando. A compatibilidade de nomes de pacotes foi conferida com os repositórios/documentação disponíveis, mas a execução final deve ser testada na versão específica de cada distribuição.

## Instalação do Kitty Fundo

Na raiz da pasta extraída:

`chmod +x install.sh && ./install.sh`

O script requer sudo para instalar dependências e configurar o ambiente. Não usa pip global nem `--break-system-packages`.
