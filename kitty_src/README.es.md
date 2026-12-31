# Kitty Fundo (por ventana, sin daemon)

<p align="center">
  <img src="icone.png" alt="Kitty Fundo" width="256">
</p>

<p align="center">
  <b>Fondo de pantalla aleatorio por ventana en Kitty</b> · Python · Linux · sin daemon
</p>

<p align="center">
  <a href="README.md">🇺🇸 English</a> ·
  <a href="README.pt.md">🇧🇷 Português</a> ·
  <a href="README.es.md">🇪🇸 Español</a>
</p>

<p align="center">
  <a href="#instalar-en-un-comando"><img alt="Instalar con un comando" src="https://img.shields.io/badge/instalar-1%20comando-2ea44f?style=for-the-badge&logo=gnubash&logoColor=white"></a>
  <img alt="Distros" src="https://img.shields.io/badge/distros-Arch%20%7C%20Debian%2FUbuntu%20%7C%20Fedora%20%7C%20openSUSE-1793d1?style=for-the-badge&logo=linux&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/python-3-3776ab?style=for-the-badge&logo=python&logoColor=white">
  <img alt="Uso libre" src="https://img.shields.io/badge/uso-libre-8a2be2?style=for-the-badge">
</p>

## Instalar en un comando

Pega esto en la terminal de tu PC:

```bash
curl -fsSL https://raw.githubusercontent.com/MakaiForge/kitty-fundo/main/bootstrap.sh | bash
```

El comando descarga el proyecto en `~/kitty`, instala las dependencias de tu sistema y
configura todo (launcher, hook del shell, atajos y keybinds de kitty). Funciona en
**Arch, Debian/Ubuntu, Fedora y openSUSE**. Después:

```bash
kfundo status
```

Sistema en **Python** para definir un fondo aleatorio en Kitty, con comportamiento por ventana:
- cada ventana de Kitty recibe una foto diferente;
- abrir una nueva ventana **no** cambia el fondo de las ventanas ya abiertas;
- el cambio manual solo afecta al objetivo elegido (ventana actual/slot/todas);
- **sin daemon**: nada queda corriendo en segundo plano. Solo corre por hook/atajo/comando.

## Estrategia (sin daemon)

1. **Hook del shell** (`~/.bashrc`/`~/.zshrc`/`~/.profile`): al abrir una terminal en Kitty, registra la ventana y aplica 1 fondo.
2. **Keybinds de Kitty** (`~/.config/kitty/kitty_fundo_keybinds.conf`): funcionan dentro de kitty.
3. **Atajos globales** (auto: KDE/Plasma, GNOME, XFCE, Cinnamon, MATE, LXQt, i3, sway, Hyprland, sxhkd): llaman scripts `.sh` en `./bin/` (sin daemon).
4. **GUI** (PyQt6): opcional, solo para configurar/probar.

## Instalación

```bash
cd ~/kitty
./install.sh
# o: python3 install.py
```

### Instalación remota (GitHub, un comando)

```bash
curl -fsSL https://raw.githubusercontent.com/MakaiForge/kitty-fundo/main/bootstrap.sh | bash
```

`bootstrap.sh` descarga el repositorio en `~/kitty` (o `KITTY_FUNDO_DIR`), ejecuta
`install.sh` y deja el launcher en `~/.local/bin/kfundo`. Requiere `python3`; usa `git`
(o tarball vía `curl`/`wget` si no hay git). Para elegir otro destino:

```bash
KITTY_FUNDO_DIR=/opt/kitty bash bootstrap.sh
```

Después de instalar, actualiza el código:

```bash
cd ~/kitty && git pull && bash install.sh
```

Si mueves la carpeta de la app, ejecuta una vez: `kfundo relocate /nueva/ruta`.

El instalador detecta `pacman`, `apt-get`, `dnf` o `zypper` e instala las dependencias desde los repositorios de la distribución (sin `pip install --user` y sin eludir PEP 668). Después configura `allow_remote_control yes` en Kitty, genera keybinds, instala el hook y los atajos globales del entorno + scripts en `./bin/`.

## Configurar la carpeta

```bash
kfundo config --pasta "/ruta/a/fotos" --escurecer 30
```

## Atajos por defecto

- `Ctrl+Alt+W` = cambia el fondo de **todas** las ventanas registradas
- `Ctrl+Alt+1..Ctrl+Alt+0` = cambia el fondo del **slot 1..10**

Kitty (dentro de la terminal): keybinds en `~/.config/kitty/kitty_fundo_keybinds.conf` (recargar: `Ctrl+Shift+F5` en kitty).
- KDE/Plasma: `~/.config/kglobalshortcutsrc` (puede requerir cerrar/iniciar sesión).
- GNOME/Cinnamon/MATE: `gsettings` (custom keybindings).
- XFCE: `xfconf-query` (`xfce4-keyboard-shortcuts`).
- i3/sway/Hyprland/sxhkd: bloque gestionado en el archivo de config del WM + reload.
- Otros (openbox/awesome/qtile/dwm/etc): usa `bin/shortcuts-universal.txt` y los scripts en `./bin/`.

## Scripts (sin daemon)

```bash
./bin/kitty-fundo-all.sh
./bin/kitty-fundo-slot1.sh
./bin/kitty-fundo-slot2.sh ...
```

## Comandos CLI

```bash
kfundo apply --target current   # ventana actual (dentro de kitty)
kfundo apply --target 1         # slot 1
kfundo apply --all              # todas
kfundo list-windows             # slots/PIDs/registry
kfundo status
kfundo diagnose
kfundo logs --lines 80
kfundo install-shortcuts         # reinstala hook+keybinds+atajos DE
kfundo install-hook              # solo hook
kfundo register                  # registra ventana actual

# rotación automática global (systemd --user timer)
kfundo rotate status
kfundo rotate enable --minutes 5
kfundo rotate disable

# neofetch (imagen lateral en neofetch config)
kfundo neofetch --source "/carpeta/o/foto" --darken 30 --save-config

# fetch (nuestro "neofetch": foto + info del sistema, usa kitten icat)
kfundo fetch
kfundo fetch --no-image
kfundo fetch --image /ruta/foto.png

# hook de apertura (register + apply en fork + NeoKit, un solo proceso)
kfundo startup
neokit                  # ~/.local/bin/neokit -> kfundo neokit
```

## GUI (opcional)

```bash
./kitty-fundo.sh
# o: python3 kitty_fundo_app.py
```

No necesita quedar corriendo. Úsala para configurar carpeta/oscurecimiento, ver terminales, generar keybinds.
La GUI tiene un selector de idioma (botones de banderas) arriba: inglés, portugués, español, francés, japonés y ruso. El inglés es el predeterminado; agregar un idioma solo requiere una entrada nueva en `kitty_bg/i18n.py`.

## Cómo evita interferir con otras ventanas

- Detecta la ventana actual por `KITTY_PID`/`KITTY_WINDOW_ID`.
- Genera un PNG oscurecido único en `~/.cache/kitty_fundo/backgrounds/` (reducido a 1920×1080 por defecto).
- Aplica solo al objetivo: `kitten @ --to unix:/tmp/kitty_fundo-<pid>.sock set-background-image --match id:$KITTY_WINDOW_ID`.
- **No usa `background.conf` global**: `ensure-remote` elimina `include background.conf` del `kitty.conf` (evita que `__watch_conf__` se propague a todas las ventanas). El apply es por ventana vía `kitten @ --match id:...`, incluso para ventanas abiertas antes del hook (descubiertas por `kitten @ ls` + sockets en `/tmp`).
- El lock `~/.local/state/kitty_fundo/apply.lock` evita acumulación cuando se presionan los atajos repetidamente.
- Las ventanas nuevas se abren con la foto al instante: `ensure-remote` escribe `background_image` (enlace estable `~/.cache/kitty_fundo/current_background.png`) + layout en `kitty.conf`; el hook del shell registra/aplica por ventana con `kfundo startup`.
- Las imágenes corruptas en la carpeta se ignoran con reintento automático (no rompe el apply/rotación).

## Config/estado

- Config: `~/.config/kitty_fundo/config.json` (compat: `~/.config/kitty_fundo/config`)
- Caché: `~/.cache/kitty_fundo/backgrounds/`
- Log: `~/.local/state/kitty_fundo/kitty_fundo.log`
- Registry: `~/.local/state/kitty_fundo/windows/*.json`
- Launcher: `~/.local/bin/kfundo` (lee `~/.config/kitty_fundo/location.json`)

## Neofetch/fetch (foto + info)

- El paquete `neofetch` del sistema fue reemplazado por un wrapper `~/.local/bin/neofetch` que llama a `kitty_fundo_cli.py fetch` (foto vía `kitten icat` + info del sistema), evitando el bug del neofetch upstream (timeout de 0.05s en CSI 14t en Wayland/KDE sin xdotool/xwininfo, que hacía caer en ASCII).
- `neofetch` también genera/aplica la imagen tratada (darken/lighten) y actualiza `~/.config/neofetch/config.conf`.
- El wrapper antiguo `~/.config/neofetch_fundo/*` fue desactivado; legado guardado como `neokit_compat.py` / `neokit_legacy.py` (NeoKit).
- Comando `neokit` independiente en `~/.local/bin/neokit` (llama a `kfundo neokit`). El resize de la foto del NeoKit se cachea en `~/.cache/kitty_fundo/neokit_display.png` y solo se reconvierte cuando cambia la foto/el tamaño: apertura rápida, conversión preservada.

## Rotación automática (opcional, systemd --user)

```bash
kfundo rotate enable --minutes 5
kfundo rotate status
kfundo rotate disable
```

Usa `kitty-fundo-rotate.timer` + `kitty-fundo-rotate.service` (user). Las ventanas antiguas sin remote control se omiten (no fallan el timer).

## Observaciones

- Las ventanas abiertas antes del cambio de `listen_on`/hook deben reabrirse (una instancia antigua sin socket no es controlable por remote control).
- El servicio systemd de la GUI es **opcional** (`install-service`) y no forma parte del flujo estándar.
- Garuda/Arch `.bashrc: syntax error near unexpected token '('` en la línea del wrapper `apt`: la distro crea un alias `apt` (a `man pacman`) que rompe una definición `apt() {...}` en shells interactivos. El bloque generado ahora usa `function apt() {...}`: reaplica los ajustes de terminal en la GUI para regenerarlo.

## WebP animado

- Los archivos `.webp` siguen aceptándose en la carpeta de imágenes.
- Al aplicar un WebP como **fondo de pantalla tradicional de Kitty**, la app usa un cuadro estático. En Configuración, elige el primer cuadro, el del medio o el último.
- Para reproducir la animación completa, usa **Reproducir WebP animado…**. Kitty Fundo abre una ventana Kitty dedicada con `icat`, en bucle continuo; esto no reemplaza el fondo de las otras ventanas.
- La reproducción animada de WebP por `icat` requiere Kitty **0.45.0 o superior**. En versiones anteriores, actualiza Kitty; los fondos estáticos siguen funcionando.

En Arch Linux, actualiza Kitty con `sudo pacman -Syu kitty`. Para probar manualmente:

```bash
kitty --version
kitty +kitten icat --engine builtin --fit both --scale-up --loop -1 --hold /ruta/a/animacion.webp
```

## Fedora: gestores gráficos de paquetes y COPR

En Fedora, el script auxiliar `fedora-package-manager-setup.sh` instala:
- `dnfdragora` (frontend gráfico tradicional de DNF);
- `dnf5-plugins` (incluye el comando `dnf copr`);
- por defecto, habilita el COPR `erikmn/dnf-ui` e instala DNF UI como alternativa gráfica moderna.

Ejecutar:

```bash
chmod +x ./fedora-package-manager-setup.sh
./fedora-package-manager-setup.sh
```

Para instalar solo DNFdragora y el soporte COPR desde la línea de comandos:

```bash
./fedora-package-manager-setup.sh --dnfdragora-only
```

El COPR `erikmn/dnf-ui` es un repositorio de terceros, habilitado explícitamente por el script. DNFdragora y DNF UI son aplicaciones separadas; si una no funciona bien en la versión de Fedora instalada, la otra sigue disponible.

## Estructura del proyecto

```
kitty_fundo_cli.py     CLI principal (apply, status, diagnose, relocate, rotate, ...)
kitty_bg/              núcleo Python
  config.py            configuración (~/.config/kitty_fundo/config.json)
  paths.py             launcher estable (~/.local/bin/kfundo) + location.json
  cli_parser.py        definiciones de argparse (extraído de kitty_fundo_cli.py)
  picker.py            elección/oscurecimiento/redimensionado de las fotos
  kitty_ctl.py         detección de ventanas y comandos de kitty (remote control)
  manager.py           aplica fondo por ventana/slot/all
  neokit.py            "fetch" con foto + info del sistema
  fetch.py             shim de compat. -> neokit.py
  rotation.py          rotación automática (systemd --user)
  terminal_tweaks.py   hook del shell, prompt y bloques gestionados
  diagnostics.py       log y diagnóstico
  i18n.py              traducciones de la GUI (inglés por defecto)
kitty_fundo_app.py     GUI (PyQt6) opcional
bin/                   scripts de los atajos globales
install.py / install.sh / bootstrap.sh   instalación local y remota
debug_*.py             scripts de depuración (referencia)
kitty_src/             copia sincronizada del árbol de la app (referencia; espejo de la raíz)
```

## Uso libre

Este proyecto es gratuito y está hecho para ser abierto: descárgalo, úsalo, modifícalo y compártelo como quieras.
No hay cobro ni intención de restringir el uso. Si quieres un destino explícito para el código,
el dominio público es la intención del autor.
