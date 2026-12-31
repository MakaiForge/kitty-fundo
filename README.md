# Kitty Fundo (per window, no daemon)

<p align="center">
  <img src="icone.png" alt="Kitty Fundo" width="256">
</p>

<p align="center">
  <b>Random wallpaper per Kitty window</b> · Python · Linux · no daemon
</p>

<p align="center">
  <a href="README.md">🇺🇸 English</a> ·
  <a href="README.pt.md">🇧🇷 Português</a> ·
  <a href="README.es.md">🇪🇸 Español</a>
</p>

<p align="center">
  <a href="#install-in-one-command"><img alt="Install with one command" src="https://img.shields.io/badge/install-1%20command-2ea44f?style=for-the-badge&logo=gnubash&logoColor=white"></a>
  <img alt="Distros" src="https://img.shields.io/badge/distros-Arch%20%7C%20Debian%2FUbuntu%20%7C%20Fedora%20%7C%20openSUSE-1793d1?style=for-the-badge&logo=linux&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/python-3-3776ab?style=for-the-badge&logo=python&logoColor=white">
  <img alt="Free to use" src="https://img.shields.io/badge/free%20to%20use-8a2be2?style=for-the-badge">
</p>

## Install in one command

Paste this in your PC's terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/MakaiForge/kitty-fundo/main/bootstrap.sh | bash
```

The command downloads the project to `~/kitty`, installs your system's dependencies and
sets everything up (launcher, shell hook, shortcuts and kitty keybinds). It works on
**Arch, Debian/Ubuntu, Fedora and openSUSE**. Afterwards:

```bash
kfundo status
```

A **Python** system to set a random background in Kitty, with per-window behavior:
- each Kitty window gets a different photo;
- opening a new window does **not** change the background of windows already open;
- a manual change only affects the chosen target (current window/slot/all);
- **no daemon**: nothing runs in the background. It only runs on hook/shortcut/command.

## Strategy (no daemon)

1. **Shell hook** (`~/.bashrc`/`~/.zshrc`/`~/.profile`): when a terminal opens in Kitty, it registers the window and applies 1 background.
2. **Kitty keybinds** (`~/.config/kitty/kitty_fundo_keybinds.conf`): work inside kitty.
3. **Global shortcuts** (auto: KDE/Plasma, GNOME, XFCE, Cinnamon, MATE, LXQt, i3, sway, Hyprland, sxhkd): call `.sh` scripts in `./bin/` (no daemon).
4. **GUI** (PyQt6): optional, only for configuring/testing.

## Installation

```bash
cd ~/kitty
./install.sh
# or: python3 install.py
```

### Remote installation (GitHub, one command)

```bash
curl -fsSL https://raw.githubusercontent.com/MakaiForge/kitty-fundo/main/bootstrap.sh | bash
```

`bootstrap.sh` downloads the repository to `~/kitty` (or `KITTY_FUNDO_DIR`), runs
`install.sh` and leaves the launcher at `~/.local/bin/kfundo`. It requires `python3`; it uses `git`
(or a tarball via `curl`/`wget` if git is missing). To choose another destination:

```bash
KITTY_FUNDO_DIR=/opt/kitty bash bootstrap.sh
```

After installing, update the code:

```bash
cd ~/kitty && git pull && bash install.sh
```

If you move the app folder, run once: `kfundo relocate /new/path`.

The installer detects `pacman`, `apt-get`, `dnf` or `zypper` and installs dependencies from the distribution repositories (no `pip install --user` and no bypassing PEP 668). It then sets `allow_remote_control yes` in Kitty, generates keybinds, installs the hook and the environment's global shortcuts + scripts in `./bin/`.

## Configure the folder

```bash
kfundo config --pasta "/path/to/photos" --escurecer 30
```

## Default shortcuts

- `Ctrl+Alt+W` = change the background of **all** registered windows
- `Ctrl+Alt+1..Ctrl+Alt+0` = change the background of **slot 1..10**

Kitty (inside the terminal): keybinds in `~/.config/kitty/kitty_fundo_keybinds.conf` (reload: `Ctrl+Shift+F5` in kitty).
- KDE/Plasma: `~/.config/kglobalshortcutsrc` (may require logout/login).
- GNOME/Cinnamon/MATE: `gsettings` (custom keybindings).
- XFCE: `xfconf-query` (`xfce4-keyboard-shortcuts`).
- i3/sway/Hyprland/sxhkd: managed block in the WM config file + reload.
- Others (openbox/awesome/qtile/dwm/etc): use `bin/shortcuts-universal.txt` and the scripts in `./bin/`.

## Scripts (no daemon)

```bash
./bin/kitty-fundo-all.sh
./bin/kitty-fundo-slot1.sh
./bin/kitty-fundo-slot2.sh ...
```

## CLI commands

```bash
kfundo apply --target current   # current window (inside kitty)
kfundo apply --target 1         # slot 1
kfundo apply --all              # all
kfundo list-windows             # slots/PIDs/registry
kfundo status
kfundo diagnose
kfundo logs --lines 80
kfundo install-shortcuts         # reinstall hook+keybinds+DE shortcuts
kfundo install-hook              # hook only
kfundo register                  # register current window

# global automatic rotation (systemd --user timer)
kfundo rotate status
kfundo rotate enable --minutes 5
kfundo rotate disable

# neofetch (side image in neofetch config)
kfundo neofetch --source "/folder/or/photo" --darken 30 --save-config

# fetch (our "neofetch": photo + system info, uses kitten icat)
kfundo fetch
kfundo fetch --no-image
kfundo fetch --image /path/photo.png

# startup hook (register + apply via background fork + NeoKit, single process)
kfundo startup
neokit                  # ~/.local/bin/neokit -> kfundo neokit
```

## GUI (optional)

```bash
./kitty-fundo.sh
# or: python3 kitty_fundo_app.py
```

It does not need to keep running. Use it to configure folder/darkness, view terminals, generate keybinds.
The GUI has a language selector (flag buttons) at the top: English, Portuguese, Spanish, French, Japanese and Russian. English is the default; adding a language only requires a new entry in `kitty_bg/i18n.py`.

## How it avoids interfering with other windows

- Detects the current window via `KITTY_PID`/`KITTY_WINDOW_ID`.
- Generates a unique darkened PNG in `~/.cache/kitty_fundo/backgrounds/` (downscaled to 1920×1080 by default).
- Applies only to the target: `kitten @ --to unix:/tmp/kitty_fundo-<pid>.sock set-background-image --match id:$KITTY_WINDOW_ID`.
- **Does not use a global `background.conf`**: `ensure-remote` removes `include background.conf` from `kitty.conf` (avoids `__watch_conf__` propagating to all windows). Applying is per window via `kitten @ --match id:...`, including windows opened before the hook (discovered via `kitten @ ls` + sockets in `/tmp`).
- Lock `~/.local/state/kitty_fundo/apply.lock` avoids queueing when shortcuts are pressed repeatedly.
- New windows open with the photo instantly: `ensure-remote` writes `background_image` (stable symlink `~/.cache/kitty_fundo/current_background.png`) + layout into `kitty.conf`; the shell hook then registers/applies per window with `kfundo startup`.
- Corrupted images in the folder are skipped with automatic retry (does not break apply/rotation).

## Config/state

- Config: `~/.config/kitty_fundo/config.json` (compat: `~/.config/kitty_fundo/config`)
- Cache: `~/.cache/kitty_fundo/backgrounds/`
- Log: `~/.local/state/kitty_fundo/kitty_fundo.log`
- Registry: `~/.local/state/kitty_fundo/windows/*.json`
- Launcher: `~/.local/bin/kfundo` (reads `~/.config/kitty_fundo/location.json`)

## Neofetch/fetch (photo + info)

- The system `neofetch` package was replaced by a `~/.local/bin/neofetch` wrapper that calls `kitty_fundo_cli.py fetch` (photo via `kitten icat` + system info), avoiding the upstream neofetch bug (0.05s timeout on CSI 14t on Wayland/KDE without xdotool/xwininfo, which made it fall back to ASCII).
- `neofetch` also generates/applies a treated image (darken/lighten) and updates `~/.config/neofetch/config.conf`.
- The old `~/.config/neofetch_fundo/*` wrapper was disabled; legacy kept as `neokit_compat.py` / `neokit_legacy.py` (NeoKit).
- Standalone `neokit` command at `~/.local/bin/neokit` (calls `kfundo neokit`). The NeoKit photo resize is cached in `~/.cache/kitty_fundo/neokit_display.png` and only reconverted when the photo/size changes — fast shell opening, conversion preserved.

## Automatic rotation (optional, systemd --user)

```bash
kfundo rotate enable --minutes 5
kfundo rotate status
kfundo rotate disable
```

Uses `kitty-fundo-rotate.timer` + `kitty-fundo-rotate.service` (user). Old windows without remote control are skipped (they don't fail the timer).

## Notes

- Windows opened before changing `listen_on`/hook must be reopened (an old instance without a socket is not controllable via remote control).
- The GUI systemd service is **optional** (`install-service`) and is not part of the default flow.
- Garuda/Arch `.bashrc: syntax error near unexpected token '('` on the `apt` wrapper line: the distro aliases `apt` (to `man pacman`), which breaks a plain `apt() {...}` definition in interactive shells. The generated block now uses `function apt() {...}` — reapply the terminal settings in the GUI to regenerate it.

## Animated WebP

- `.webp` files are still accepted in the images folder.
- When applying a WebP as the **traditional Kitty wallpaper**, the app uses a static frame. In Settings, choose the first, middle or last frame.
- To play the full animation, use **Play animated WebP…**. Kitty Fundo opens a dedicated Kitty window with `icat`, in a continuous loop; this does not replace other windows' backgrounds.
- Animated WebP playback through `icat` requires Kitty **0.45.0 or newer**. On older versions, update Kitty; static backgrounds keep working.

On Arch Linux, update Kitty with `sudo pacman -Syu kitty`. To test manually:

```bash
kitty --version
kitty +kitten icat --engine builtin --fit both --scale-up --loop -1 --hold /path/to/animation.webp
```

## Fedora: graphical package managers and COPR

On Fedora, the helper script `fedora-package-manager-setup.sh` installs:
- `dnfdragora` (traditional DNF graphical frontend);
- `dnf5-plugins` (includes the `dnf copr` command);
- by default, enables the `erikmn/dnf-ui` COPR and installs DNF UI as a modern graphical alternative.

Run:

```bash
chmod +x ./fedora-package-manager-setup.sh
./fedora-package-manager-setup.sh
```

To install only DNFdragora and COPR support from the command line:

```bash
./fedora-package-manager-setup.sh --dnfdragora-only
```

The `erikmn/dnf-ui` COPR is a third-party repository, explicitly enabled by the script. DNFdragora and DNF UI are separate applications; if one does not work well on the installed Fedora, the other remains available.

## Project structure

```
kitty_fundo_cli.py     main CLI (apply, status, diagnose, relocate, rotate, ...)
kitty_bg/              Python core
  config.py            configuration (~/.config/kitty_fundo/config.json)
  paths.py             stable launcher (~/.local/bin/kfundo) + location.json
  cli_parser.py        argparse definitions (extracted from kitty_fundo_cli.py)
  picker.py            photo selection/darkening/resizing
  kitty_ctl.py         window detection and kitty commands (remote control)
  manager.py           applies background per window/slot/all
  neokit.py            "fetch" with photo + system info
  fetch.py             compat shim -> neokit.py
  rotation.py          automatic rotation (systemd --user)
  terminal_tweaks.py   shell hook, prompt and managed blocks
  diagnostics.py       log and diagnostics
  i18n.py              translations for the GUI (English default)
kitty_fundo_app.py     optional GUI (PyQt6)
bin/                   global shortcut scripts
install.py / install.sh / bootstrap.sh   local and remote installation
debug_*.py             debug scripts (reference)
kitty_src/             synced copy of the app tree (reference; mirror of the root tree)
```

## Free to use

This project is free and meant to be open: download, use, modify and share as you like.
There is no charge and no intent to restrict use. If you want an explicit destination for the code,
public domain is the author's intent.
