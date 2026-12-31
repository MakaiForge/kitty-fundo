# Kitty Fundo (por janela, sem daemon)

<p align="center">
  <img src="icone.png" alt="Kitty Fundo" width="256">
</p>

<p align="center">
  <b>Fundo de tela aleatório por janela no Kitty</b> · Python · Linux · sem daemon
</p>

<p align="center">
  <a href="README.md">🇺🇸 English</a> ·
  <a href="README.pt.md">🇧🇷 Português</a> ·
  <a href="README.es.md">🇪🇸 Español</a>
</p>

<p align="center">
  <a href="#instalação-remota-github-um-comando"><img alt="Instalar com um comando" src="https://img.shields.io/badge/instalar-1%20comando-2ea44f?style=for-the-badge&logo=gnubash&logoColor=white"></a>
  <img alt="Distros" src="https://img.shields.io/badge/distros-Arch%20%7C%20Debian%2FUbuntu%20%7C%20Fedora%20%7C%20openSUSE-1793d1?style=for-the-badge&logo=linux&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/python-3-3776ab?style=for-the-badge&logo=python&logoColor=white">
  <img alt="Uso livre" src="https://img.shields.io/badge/uso-livre-8a2be2?style=for-the-badge">
</p>

## Instalar em um comando

Cole no terminal do seu PC:

```bash
curl -fsSL https://raw.githubusercontent.com/MakaiForge/kitty-fundo/main/bootstrap.sh | bash
```

O comando baixa o projeto para `~/kitty`, instala as dependências do seu sistema e
configura tudo (launcher, hook do shell, atalhos e keybinds do kitty). Funciona em
**Arch, Debian/Ubuntu, Fedora e openSUSE**. Depois:

```bash
kfundo status
```

Sistema em **Python** para definir fundo aleatório no Kitty, com comportamento por janela:
- cada janela do Kitty recebe uma foto diferente;
- abrir uma nova janela **não** troca o fundo das janelas já abertas;
- troca manual afeta apenas o alvo escolhido (janela atual/slot/todas);
- **sem daemon**: nada fica rodando em background. Roda só por hook/atalho/comando.

## Estratégia (sem daemon)

1. **Hook do shell** (`~/.bashrc`/`~/.zshrc`/`~/.profile`): ao abrir terminal no Kitty, registra a janela e aplica 1 fundo.
2. **Keybinds do Kitty** (`~/.config/kitty/kitty_fundo_keybinds.conf`): funcionam dentro do kitty.
3. **Atalhos globais** (auto: KDE/Plasma, GNOME, XFCE, Cinnamon, MATE, LXQt, i3, sway, Hyprland, sxhkd): chamam scripts `.sh` em `./bin/` (sem daemon).
4. **GUI** (PyQt6): opcional, só para configurar/testar.

## Instalação

```bash
cd /home/cas/kitty
./install.sh
# ou: python3 install.py
```

### Instalação remota (GitHub, um comando)

Depois de publicar o repositório:

```bash
curl -fsSL https://raw.githubusercontent.com/MakaiForge/kitty-fundo/main/bootstrap.sh | bash
```

O `bootstrap.sh` baixa o repositório para `~/kitty` (ou `KITTY_FUNDO_DIR`), executa o
`install.sh` e deixa o launcher em `~/.local/bin/kfundo`. Requer `python3`; usa `git`
(ou tarball via `curl`/`wget` se não houver git). Para escolher outro destino:

```bash
KITTY_FUNDO_DIR=/opt/kitty bash bootstrap.sh
```

Depois de instalar, atualizar o código:

```bash
cd ~/kitty && git pull && bash install.sh
```

Se mover a pasta do app, rode uma vez: `kfundo relocate /novo/caminho`.

O instalador detecta `pacman`, `apt-get`, `dnf` ou `zypper` e instala as dependências pelos repositórios da distribuição (sem `pip install --user` e sem contornar PEP 668). Depois configura `allow_remote_control yes` no Kitty, gera keybinds, instala o hook e os atalhos globais do ambiente + scripts em `./bin/`.

## Configurar pasta

```bash
python3 /home/cas/kitty/kitty_fundo_cli.py config --pasta "/caminho/para/fotos" --escurecer 30
```

## Atalhos padrão

- `Ctrl+Alt+W` = troca fundo de **todas** as janelas registradas
- `Ctrl+Alt+1..Ctrl+Alt+0` = troca fundo do **slot 1..10**

Kitty (dentro do terminal): keybinds em `~/.config/kitty/kitty_fundo_keybinds.conf` (recarregar: `Ctrl+Shift+F5` no kitty).
- KDE/Plasma: `~/.config/kglobalshortcutsrc` (pode exigir logoff/login).
- GNOME/Cinnamon/MATE: `gsettings` (custom keybindings).
- XFCE: `xfconf-query` (`xfce4-keyboard-shortcuts`).
- i3/sway/Hyprland/sxhkd: bloco gerenciado no arquivo de config do WM + reload.
- Outros (openbox/awesome/qtile/dwm/etc): usar `bin/shortcuts-universal.txt` e os scripts em `./bin/`.

## Scripts (sem daemon)

```bash
./bin/kitty-fundo-all.sh
./bin/kitty-fundo-slot1.sh
./bin/kitty-fundo-slot2.sh ...
```

## Comandos CLI

```bash
python3 /home/cas/kitty/kitty_fundo_cli.py apply --target current   # janela atual (dentro do kitty)
python3 /home/cas/kitty/kitty_fundo_cli.py apply --target 1         # slot 1
python3 /home/cas/kitty/kitty_fundo_cli.py apply --all              # todas
python3 /home/cas/kitty/kitty_fundo_cli.py list-windows             # slots/PIDs/registry
python3 /home/cas/kitty/kitty_fundo_cli.py status
python3 /home/cas/kitty/kitty_fundo_cli.py diagnose
python3 /home/cas/kitty/kitty_fundo_cli.py logs --lines 80
python3 /home/cas/kitty/kitty_fundo_cli.py install-shortcuts         # reinstala hook+keybinds+atalhos DE
python3 /home/cas/kitty/kitty_fundo_cli.py install-hook              # só hook
python3 /home/cas/kitty/kitty_fundo_cli.py register                  # registra janela atual

# rotação automática global (systemd --user timer)
python3 /home/cas/kitty/kitty_fundo_cli.py rotate status
python3 /home/cas/kitty/kitty_fundo_cli.py rotate enable --minutes 5
python3 /home/cas/kitty/kitty_fundo_cli.py rotate disable

# neofetch (imagem lateral no neofetch config)
python3 /home/cas/kitty/kitty_fundo_cli.py neofetch --source "/pasta/ou/foto" --darken 30 --save-config

# fetch (nosso "neofetch": foto + infos do sistema, usa kitten icat)
python3 /home/cas/kitty/kitty_fundo_cli.py fetch
python3 /home/cas/kitty/kitty_fundo_cli.py fetch --no-image
python3 /home/cas/kitty/kitty_fundo_cli.py fetch --image /caminho/foto.png
neofetch   # wrapper em ~/.local/bin/neofetch -> chama o fetch acima

# hook de abertura (register + apply em fork + NeoKit, 1 processo só)
python3 /home/cas/kitty/kitty_fundo_cli.py startup
neokit   # ~/.local/bin/neokit -> kfundo neokit
```

Debug:
```bash
python3 /home/cas/kitty/debug_contexto.py
python3 /home/cas/kitty/debug_open_capture.py   # abre kitty de teste com socket e captura env/ls via prints
```

## GUI (opcional)

```bash
./kitty-fundo.sh
# ou: python3 /home/cas/kitty/kitty_fundo_app.py
```

Não precisa ficar rodando. Use para configurar pasta/escurecimento, ver terminais, gerar keybinds.

## Como não interfere em outras janelas

- Detecta janela atual por `KITTY_PID`/`KITTY_WINDOW_ID`.
- Gera PNG escurecido único em `~/.cache/kitty_fundo/backgrounds/`.
- Aplica só no alvo: `kitten @ --to unix:/tmp/kitty_fundo-<pid>.sock set-background-image --match id:$KITTY_WINDOW_ID`.
- **Não usa `background.conf` global**: `ensure-remote` remove `include background.conf` do `kitty.conf` (evita `__watch_conf__` propagar para todas as janelas). O apply é por janela via `kitten @ --match id:...`, inclusive para janelas abertas antes do hook (descobertas por `kitten @ ls` + sockets em `/tmp`).
- Lock `~/.local/state/kitty_fundo/apply.lock` evita fila/acúmulo quando atalhos são pressionados repetidamente.
- Janelas novas abrem com a foto na hora: o `ensure-remote` grava `background_image` (symlink estável `~/.cache/kitty_fundo/current_background.png`) + layout no `kitty.conf`; o hook do shell então registra/aplica por janela com `kfundo startup`.
- Imagens corrompidas na pasta são ignoradas com retry automático (não quebra o apply/rotação).

## Config/estado

- Config: `~/.config/kitty_fundo/config.json` (compat: `~/.config/kitty_fundo/config`)
- Cache: `~/.cache/kitty_fundo/backgrounds/`
- Log: `~/.local/state/kitty_fundo/kitty_fundo.log`
- Registry: `~/.local/state/kitty_fundo/windows/*.json`

## Neofetch/fetch (foto + info)

- O pacote `neofetch` do sistema foi substituído por um wrapper `~/.local/bin/neofetch` que chama `kitty_fundo_cli.py fetch` (foto via `kitten icat` + infos do sistema), evitando o bug do neofetch upstream (timeout 0.05s no CSI 14t em Wayland/KDE sem xdotool/xwininfo, que fazia cair em ASCII).
- `neofetch` (comando `neofetch`) também gera/aplica imagem tratada (darken/lighten) e atualiza `~/.config/neofetch/config.conf`.
- O wrapper antigo `~/.config/neofetch_fundo/*` foi desativado (alias removido do `~/.profile`); legado salvo como `neokit_compat.py` / `neokit_legacy.py` (NeoKit).
- Comando `neokit` avulso em `~/.local/bin/neokit` (chama `kfundo neokit`). O resize da foto do NeoKit fica em cache em `~/.cache/kitty_fundo/neokit_display.png` e só é refeito quando a foto/o tamanho muda — abertura rápida, conversão preservada.

## Rotação automática (opcional, systemd --user)

```bash
python3 /home/cas/kitty/kitty_fundo_cli.py rotate enable --minutes 5
python3 /home/cas/kitty/kitty_fundo_cli.py rotate status
python3 /home/cas/kitty/kitty_fundo_cli.py rotate disable
```

Usa `kitty-fundo-rotate.timer` + `kitty-fundo-rotate.service` (user). Janelas antigas sem remote control são puladas (não falham o timer).

## Observações

- Janelas abertas antes da mudança de `listen_on`/hook precisam ser reabertas (instância antiga sem socket não é controlável por remote control).
- Serviço systemd da GUI é **opcional** (`install-service`) e não faz parte do fluxo padrão.
- Garuda/Arch `.bashrc: erro de sintaxe próximo ao token inesperado '('` na linha do wrapper `apt`: a distro cria o alias `apt` (para `man pacman`), o que quebra uma definição `apt() {...}` em shell interativo. O bloco gerado agora usa `function apt() {...}` — reaplique os ajustes de terminal na GUI para regenerar.
- Config/estado: `~/.config/kitty_fundo/config.json`, `~/.cache/kitty_fundo/backgrounds/`, `~/.cache/kitty_fundo/current_background.png` (symlink estável), `~/.local/state/kitty_fundo/kitty_fundo.log`.

## WebP animado

- Arquivos `.webp` continuam sendo aceitos na pasta de imagens.
- Ao aplicar um WebP como **papel de parede tradicional do Kitty**, o aplicativo usa um quadro estático. Em Configuração, escolha primeiro, do meio ou último quadro.
- Para reproduzir a animação completa, use **Reproduzir WebP animado…**. O Kitty Fundo abre uma janela Kitty dedicada com `icat`, em loop contínuo; isso não substitui o fundo das outras janelas.
- A reprodução animada de WebP pelo `icat` requer Kitty **0.45.0 ou superior**. Em versões anteriores, atualize o Kitty; os fundos estáticos continuam funcionando.
- O cabeçalho da janela agora exibe o ícone do aplicativo em tamanho maior (48 px).

## WebP animado (reprodução)

O botão **Reproduzir WebP animado** abre uma janela Kitty separada e usa `icat` com o decodificador `builtin`, que é necessário para WebP animado. É necessário Kitty **0.45.0 ou superior**. O fundo tradicional configurado com `background_image` permanece estático; esta função reproduz a animação numa janela de terminal dedicada.

No Arch Linux, atualize o Kitty com `sudo pacman -Syu kitty`. Para testar manualmente:

```bash
kitty --version
kitty +kitten icat --engine builtin --fit both --scale-up --loop -1 --hold /caminho/para/animacao.webp
```


## Fedora: gerenciadores gráficos de pacotes e COPR

No Fedora, o script auxiliar `fedora-package-manager-setup.sh` instala:
- `dnfdragora` (frontend gráfico tradicional do DNF);
- `dnf5-plugins` (inclui o comando `dnf copr`);
- por padrão, habilita o COPR `erikmn/dnf-ui` e instala o DNF UI como alternativa gráfica moderna.

Executar:

```bash
chmod +x ./fedora-package-manager-setup.sh
./fedora-package-manager-setup.sh
```

Para instalar somente DNFdragora e o suporte COPR pela linha de comando:

```bash
./fedora-package-manager-setup.sh --dnfdragora-only
```

O COPR `erikmn/dnf-ui` é um repositório de terceiros, habilitado explicitamente pelo script. DNFdragora e DNF UI são aplicativos separados; se um não funcionar bem na versão do Fedora instalada, o outro permanece disponível.

## Estrutura do projeto

```
kitty_fundo_cli.py     CLI principal (apply, status, diagnose, relocate, rotate, ...)
kitty_bg/              núcleo Python
  config.py            configuração (~/.config/kitty_fundo/config.json)
  paths.py             launcher estável (~/.local/bin/kfundo) + location.json
  cli_parser.py        definições do argparse (extraído de kitty_fundo_cli.py)
  picker.py            escolha/escurecimento/redimensionamento das fotos
  kitty_ctl.py         detecção de janelas e comandos do kitty (remote control)
  manager.py           aplica fundo por janela/slot/all
  neokit.py            "fetch" com foto + infos do sistema
  fetch.py             shim de compat. -> neokit.py
  rotation.py          rotação automática (systemd --user)
  terminal_tweaks.py   hook do shell, prompt e blocos gerenciados
  diagnostics.py       log e diagnóstico
kitty_fundo_app.py     GUI (PyQt6) opcional
bin/                   scripts dos atalhos globais
install.py / install.sh / bootstrap.sh   instalação local e remota
debug_*.py             scripts de depuração (referência)
kitty_src/             cópia sincronizada da árvore do app (referência; espelho da raiz)
```

## Uso livre

Este projeto é gratuito e feito para ser aberto: baixe, use, altere e compartilhe à vontade.
Não há cobrança nem intenção de restringir o uso. Se quiser um destino explícito para o código,
domínio público é a intenção do autor.
