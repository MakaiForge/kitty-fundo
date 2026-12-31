from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .config import load_config

# NeoKit - info+foto para terminal kitty (inspirado no neofetch)
# Mostra foto (kitten icat) + informações do sistema; fallback: ASCII logo + infos.

ARCH_LOGO = r"""
${c1}                   -`
                  .o+`
                 `ooo/
                `+oooo:
               `+oooooo:
               -+oooooo+:
             `/:-:++oooo+:
            `/++++/+++++++:
           `/++++++++++++++:
          `/+++o${c2}oooooooo${c1}oooo/`
${c2}         ${c1}./${c2}ooosssso++osssssso${c1}+`
${c2}        .oossssso-````/ossssss+`
       -osssssso.      :ssssssso.
      :osssssss/        osssso+++.
     /ossssssss/        +ssssooo/-
   `/ossssso+/:-        -:/+osssso+-
  `+sso+:-`                 `.-/+oso:
 `++:.                           `-/+/
 .`                                 `/
""".strip("\n")

CASOS_LOGO = r"""
${c1}   ██████╗ █████╗ ███████╗     ██████╗ ███████╗
  ██╔════╝██╔══██╗██╔════╝    ██╔═══██╗██╔════╝
  ██║     ███████║███████╗    ██║   ██║███████╗
  ██║     ██╔══██║╚════██║    ██║   ██║╚════██║
  ╚██████╗██║  ██║███████║    ╚██████╔╝███████║
   ╚═════╝╚═╝  ╚═╝╚══════╝     ╚═════╝ ╚══════╝
${c2}          kitty + fotos + info
""".strip("\n")

DISTRO_LOGOS = {
    "arch": (ARCH_LOGO, ["\033[1;36m", "\033[1;36m"]),
    "cas_os": (ARCH_LOGO, ["\033[1;36m", "\033[1;36m"]),  # arch-like
    "cachyos": (ARCH_LOGO, ["\033[1;36m", "\033[1;32m"]),
    "endeavouros": (ARCH_LOGO, ["\033[1;35m", "\033[1;36m"]),
    "manjaro": (ARCH_LOGO, ["\033[1;32m", "\033[1;32m"]),
    "garuda": (ARCH_LOGO, ["\033[1;31m", "\033[1;31m"]),
}


def _run(cmd: list[str], timeout: float = 2.0) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "").strip() if r.returncode == 0 else (r.stdout or "").strip()
    except Exception:
        return ""


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        return ""


def get_os() -> str:
    for p in ("/etc/os-release", "/usr/lib/os-release"):
        txt = _read(p)
        if not txt:
            continue
        data = {}
        for line in txt.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip().strip('"')
        pretty = data.get("PRETTY_NAME") or data.get("NAME")
        if pretty:
            return pretty
    return platform.system()


def get_distro_id() -> str:
    for p in ("/etc/os-release", "/usr/lib/os-release"):
        txt = _read(p)
        if not txt:
            continue
        for line in txt.splitlines():
            if line.startswith("ID="):
                return line.split("=", 1)[1].strip().strip('"').lower()
    return ""


def get_host() -> str:
    for p in ("/sys/devices/virtual/dmi/id/product_name", "/sys/devices/virtual/dmi/id/board_name"):
        v = _read(p)
        if v and v.lower() not in {"system product name", "to be filled by o.e.m.", ""}:
            return v
    return platform.node()


def get_kernel() -> str:
    return platform.release() or _run(["uname", "-r"])


def get_uptime() -> str:
    txt = _read("/proc/uptime")
    if txt:
        try:
            s = int(float(txt.split()[0]))
            d, rem = divmod(s, 86400)
            h, rem = divmod(rem, 3600)
            m, _ = divmod(rem, 60)
            parts = []
            if d: parts.append(f"{d} day{'s' if d != 1 else ''}")
            if h: parts.append(f"{h} hour{'s' if h != 1 else ''}")
            if m or not parts: parts.append(f"{m} min{'s' if m != 1 else ''}")
            return ", ".join(parts)
        except Exception:
            pass
    return _run(["uptime", "-p"])


def get_packages() -> str:
    counts = []
    commands = (
        ("pacman", ["pacman", "-Qq"], "pacman"),
        ("rpm", ["rpm", "-qa", "--qf", "%{NAME}\\n"], "rpm"),
        ("dpkg-query", ["dpkg-query", "-W", "-f=${binary:Package}\\n"], "dpkg"),
    )
    for binary, command, label in commands:
        if not shutil.which(binary):
            continue
        try:
            r = subprocess.run(command, capture_output=True, text=True, timeout=8)
            if r.returncode == 0:
                n = len([line for line in r.stdout.splitlines() if line.strip()])
                if n:
                    counts.append(f"{n} ({label})")
                    break
        except Exception:
            pass
    if shutil.which("flatpak"):
        try:
            r = subprocess.run(["flatpak", "list", "--app"], capture_output=True, text=True, timeout=8)
            if r.returncode == 0:
                n = len([line for line in r.stdout.splitlines() if line.strip()])
                if n:
                    counts.append(f"{n} (flatpak)")
        except Exception:
            pass
    return ", ".join(counts) or "?"


def get_shell() -> str:
    sh = os.environ.get("SHELL", "")
    name = Path(sh).name if sh else "?"
    ver = _run([sh, "--version"]) if sh else ""
    m = re.search(r"version\s+([0-9.]+)", ver)
    if not m:
        m = re.search(r"([0-9]+\.[0-9]+(?:\.[0-9]+)?)", ver.splitlines()[0] if ver else "")
    return f"{name} {m.group(1)}" if m else name


def get_resolution() -> str:
    try:
        r = subprocess.run(["xrandr", "--current"], capture_output=True, text=True, timeout=2)
        if r.returncode == 0:
            res = []
            for line in r.stdout.splitlines():
                if "*" in line:
                    parts = line.split()
                    if parts:
                        res.append(parts[0])
            if res:
                return ", ".join(res)
    except Exception:
        pass
    return "?"


def _plasma_version() -> str:
    cache = Path.home() / ".cache/kitty_fundo/plasma_version.txt"
    try:
        if cache.exists() and time.time() - cache.stat().st_mtime < 86400:
            return cache.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    ver = _run(["plasmashell", "--version"])
    m = re.search(r"(\d+\.[0-9.]+)", ver)
    out = m.group(1) if m else ""
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(out, encoding="utf-8")
    except Exception:
        pass
    return out


def get_de_wm() -> tuple[str, str]:
    de = os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or ""
    wm = ""
    if shutil.which("wmctrl"):
        wm = _run(["wmctrl", "-m"])
        for line in wm.splitlines():
            if line.lower().startswith("name:"):
                wm = line.split(":", 1)[1].strip()
                break
        else:
            wm = ""
    if not wm:
        for proc, name in (("kwin_wayland", "kwin"), ("kwin_x11", "kwin"), ("kwin_wayland_wrapper", "kwin"), ("sway", "sway"), ("hyprland", "Hyprland"), ("mutter", "Mutter"), ("openbox", "Openbox"), ("i3", "i3")):
            r = _run(["pgrep", "-x", proc])
            if r.strip().isdigit() or (r and r.splitlines()[0].strip().isdigit()):
                wm = name
                break
    if not wm:
        wm = "kwin" if ("kde" in de.lower() or "plasma" in de.lower()) else os.environ.get("XDG_SESSION_TYPE", "")
    if de.lower() == "kde":
        ver = _plasma_version()
        if ver:
            de = f"Plasma {ver}"
    return de or "?", wm or "?"


def get_terminal() -> str:
    if os.environ.get("KITTY_PID"):
        ver = _run(["kitty", "--version"])
        m = re.search(r"([0-9]+\.[0-9]+(?:\.[0-9]+)?)", ver)
        return f"kitty {m.group(1)}" if m else "kitty"
    return os.environ.get("TERM_PROGRAM") or os.environ.get("TERM", "?")


def get_cpu() -> str:
    txt = _read("/proc/cpuinfo")
    model = ""
    cores = 0
    for line in txt.splitlines():
        if line.lower().startswith("model name") and ":" in line:
            model = line.split(":", 1)[1].strip()
        if line.lower().startswith("processor") and ":" in line:
            cores += 1
    model = re.sub(r"\(R\)|\(TM\)|CPU|@.*", "", model).strip()
    model = re.sub(r"\s+", " ", model)
    freq = ""
    f = _read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq")
    if f.isdigit():
        freq = f" @ {int(f) / 1_000_000:.3f}GHz"
    if model:
        return f"{model} ({cores}){freq}" if cores else f"{model}{freq}"
    return platform.processor() or "?"


def get_gpu() -> str:
    try:
        r = subprocess.run(["lspci", "-mm"], capture_output=True, text=True, timeout=3)
        lines = r.stdout.splitlines() if r.returncode == 0 else []
    except Exception:
        lines = []
    gpus = []
    for line in lines:
        if not re.search(r'"(VGA|3D|Display)', line, re.IGNORECASE):
            continue
        parts = re.findall(r'"([^"]*)"', line)
        if len(parts) < 3:
            continue
        vendor = parts[1].strip()
        device = parts[2].strip()
        sdevice = parts[4].strip() if len(parts) >= 5 else ""
        generic_sdevice = (not sdevice) or sdevice.lower().startswith("device ") or sdevice.lower() in {"device", vendor.lower()}
        name = sdevice if not generic_sdevice else device
        vshort = vendor
        vshort = vshort.replace("Advanced Micro Devices, Inc. [AMD/ATI]", "AMD ATI")
        vshort = vshort.replace("Advanced Micro Devices, Inc.", "AMD")
        vshort = vshort.replace("NVIDIA Corporation", "NVIDIA")
        vshort = vshort.replace("Intel Corporation", "Intel")
        vshort = re.sub(r"\s+", " ", vshort).strip()
        full = name
        if vshort and vshort.lower() not in full.lower():
            full = f"{vshort} {name}"
        full = re.sub(r"\s+", " ", full).strip()
        if full:
            gpus.append(full)
    return "\n".join(gpus) if gpus else "?"


def get_memory() -> str:
    txt = _read("/proc/meminfo")
    vals = {}
    for line in txt.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            vals[k.strip()] = v.strip()
    def kb(key):
        m = re.match(r"(\d+)", vals.get(key, "0"))
        return int(m.group(1)) if m else 0
    total = kb("MemTotal")
    avail = kb("MemAvailable")
    used = total - avail
    def mib(x): return f"{x // 1024}MiB"
    if total:
        return f"{mib(used)} / {mib(total)}"
    return "?"


def _get_theme_icons_font() -> tuple[str, str, str]:
    theme = icons = font = "?"
    kdeglobals = Path.home() / ".config/kdeglobals"
    if kdeglobals.exists():
        txt = _read(str(kdeglobals))
        m = re.search(r"^\[Icons\]\s*\n(?:.*\n)*?Theme=(.+)$", txt, re.MULTILINE)
        if m: icons = m.group(1).strip()
        m = re.search(r"^ColorScheme=(.+)$", txt, re.MULTILINE)
        if m: theme = m.group(1).strip()
        m = re.search(r"^Name=(.+)$", txt, re.MULTILINE)
        if m and theme == "?": theme = m.group(1).strip()
        m = re.search(r"^fixed=(.+)$", txt, re.MULTILINE)
        if m: font = m.group(1).split(",")[0].strip()
    for gtk in (Path.home()/".config/gtk-3.0/settings.ini", Path.home()/".config/gtk-4.0/settings.ini"):
        if not gtk.exists():
            continue
        txt = _read(str(gtk))
        if theme == "?":
            m = re.search(r"gtk-theme-name\s*=\s*(.+)", txt)
            if m: theme = m.group(1).strip()
        if icons == "?":
            m = re.search(r"gtk-icon-theme-name\s*=\s*(.+)", txt)
            if m: icons = m.group(1).strip()
    if font == "?":
        kc = Path.home() / ".config/kitty/kitty.conf"
        if kc.exists():
            m = re.search(r"^\s*font_family\s+(.+)$", _read(str(kc)), re.MULTILINE)
            if m:
                v = m.group(1).strip()
                if v.lower() != "auto":
                    font = v
    if font == "?":
        if os.environ.get("KITTY_PID"):
            font = "monospace (kitty default)"
    return theme, icons, font


def _gpu_info() -> list[tuple[str, str]]:
    gpu_lines = [g for g in get_gpu().splitlines() if g.strip()]
    if gpu_lines:
        return [("GPU", g) for g in gpu_lines]
    return [("GPU", "?")]


def _collect_groups():
    """Grupos (keys, getter) por responsabilidade — so os grupos pedidos rodam."""
    def _de_wm():
        de, wm = get_de_wm()
        return [("DE", de), ("WM", wm)]

    def _theme_icons_font():
        theme, icons, font = _get_theme_icons_font()
        return [("Theme", theme), ("Icons", icons), ("Terminal Font", font)]

    return [
        (("OS",), lambda: [("OS", get_os())]),
        (("Host",), lambda: [("Host", get_host())]),
        (("Kernel",), lambda: [("Kernel", get_kernel())]),
        (("Uptime",), lambda: [("Uptime", get_uptime())]),
        (("Packages",), lambda: [("Packages", get_packages())]),
        (("Shell",), lambda: [("Shell", get_shell())]),
        (("Resolution",), lambda: [("Resolution", get_resolution())]),
        (("DE", "WM"), _de_wm),
        (("Theme", "Icons", "Terminal Font"), _theme_icons_font),
        (("Terminal",), lambda: [("Terminal", get_terminal())]),
        (("CPU",), lambda: [("CPU", get_cpu())]),
        (("GPU",), _gpu_info),
        (("Memory",), lambda: [("Memory", get_memory())]),
    ]


_INFO_ORDER = ["OS", "Host", "Kernel", "Uptime", "Packages", "Shell", "Resolution",
               "DE", "WM", "Theme", "Icons", "Terminal", "Terminal Font", "CPU", "GPU", "Memory"]


def _collect_info_raw(only: set[str] | None = None) -> list[tuple[str, str]]:
    """Coleta so os grupos pedidos (None=tudo), em paralelo (subprocessos curtos)."""
    groups = [(keys, fn) for keys, fn in _collect_groups() if only is None or set(keys) & only]
    got: dict[str, list[tuple[str, str]]] = {}
    if len(groups) <= 1:
        for keys, fn in groups:
            try:
                for k, v in fn():
                    got.setdefault(k, []).append((k, v))
            except Exception:
                pass
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(8, len(groups))) as ex:
            futs = [ex.submit(fn) for _keys, fn in groups]
            for fut in futs:
                try:
                    for k, v in fut.result():
                        got.setdefault(k, []).append((k, v))
                except Exception:
                    pass
    info: list[tuple[str, str]] = []
    for k in _INFO_ORDER:
        info.extend(got.get(k, []))
    return info


# -------- cache de infos (evita subprocessos pesados em cada shell) --------
_INFO_CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "kitty_fundo" / "neokit_info.json"
# campos "caros" duram mais; campos "vivos" duram menos
_SLOW_KEYS = {"Packages", "GPU", "Host", "OS", "Kernel", "CPU", "Terminal Font", "Theme", "Icons"}
_FAST_KEYS = {"DE", "WM", "Resolution", "Terminal", "Uptime", "Memory", "Shell"}
TTL_SLOW = 6 * 3600
TTL_FAST = 10 * 60


def _cache_load() -> dict:
    try:
        data = json.loads(_INFO_CACHE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _cache_save(data: dict) -> None:
    try:
        _INFO_CACHE.parent.mkdir(parents=True, exist_ok=True)
        # escrita atomica (tmp+replace): dois shells nao corrompem o cache um do outro
        _tmp = _INFO_CACHE.with_name(f".{_INFO_CACHE.name}.{os.getpid()}.tmp")
        _tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _tmp.replace(_INFO_CACHE)
    except Exception:
        pass


def collect_info() -> list[tuple[str, str]]:
    """Infos com cache TTL: 2ª abertura de shell é quase instantânea."""
    now = time.time()
    cache = _cache_load()
    fresh: dict[str, dict] = {}
    for k, v in cache.items():
        if isinstance(v, dict) and isinstance(v.get("ts"), (int, float)):
            fresh[k] = v

    # so recoleta as chaves vencidas/ausentes (antes: qualquer vencimento
    # reexecutava TUDO, inclusive pacman/lspci, e descartava o resultado)
    stale = {
        k for k in (_SLOW_KEYS | _FAST_KEYS)
        if k not in fresh or (now - float(fresh[k]["ts"])) > (TTL_SLOW if k in _SLOW_KEYS else TTL_FAST)
    }
    if stale:
        try:
            raw = _collect_info_raw(only=stale)
        except Exception:
            raw = []
        for k, v in raw:
            ttl = TTL_SLOW if k in _SLOW_KEYS else TTL_FAST
            old = fresh.get(k)
            # reaproveita valor se ainda fresco
            if old and (now - float(old["ts"])) <= ttl and old.get("v") == v:
                continue
            fresh[k] = {"v": v, "ts": now}
        _cache_save(fresh)

    order = ["OS", "Host", "Kernel", "Uptime", "Packages", "Shell", "Resolution", "DE", "WM",
             "Theme", "Icons", "Terminal", "Terminal Font", "CPU", "GPU", "Memory"]
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for k in order:
        if k in fresh:
            out.append((k, str(fresh[k].get("v", "?"))))
            seen.add(k)
    for k, v in fresh.items():
        if k not in seen:
            out.append((k, str(v.get("v", "?"))))
    return out


def _term_size() -> tuple[int, int]:
    try:
        s = shutil.get_terminal_size((100, 30))
        return s.columns, s.lines
    except Exception:
        return 100, 30


def _term_pixels() -> tuple[int, int, int, int]:
    # (cols, rows, px_w, px_h)
    cols, rows = _term_size()
    px_w = px_h = 0
    try:
        import array, fcntl, termios as _t
        buf = array.array('H', [0, 0, 0, 0])
        fcntl.ioctl(sys.stdout.fileno(), _t.TIOCGWINSZ, buf)
        rows, cols, px_w, px_h = buf[0], buf[1], buf[2], buf[3]
    except Exception:
        pass
    return cols, rows, px_w, px_h


def _colorize_logo(logo: str, colors: list[str]) -> list[str]:
    # substitui ${c1} ${c2}...
    out = []
    for line in logo.splitlines():
        s = line
        for i, c in enumerate(colors, start=1):
            s = s.replace("${c" + str(i) + "}", c)
        # remove placeholders restantes
        s = re.sub(r"\$\{c\d+\}", "", s)
        s = s + "\033[0m"
        out.append(s)
    return out


def _visible_len(s: str) -> int:
    return len(re.sub(r"\x1b\[[0-9;]*m", "", s))


def _pick_logo() -> list[str]:
    distro = get_distro_id()
    logo, colors = DISTRO_LOGOS.get(distro, DISTRO_LOGOS.get("arch"))
    return _colorize_logo(logo, colors)


def _cursor_pos() -> tuple[int, int] | None:
    # (row, col) 1-based
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return None
    try:
        import select as _sel
        import termios as _termios
        import tty as _tty
        fd = sys.stdin.fileno()
        old = _termios.tcgetattr(fd)
        try:
            _tty.setraw(fd)
            sys.stdout.write('\033[6n')
            sys.stdout.flush()
            resp = b''
            deadline = time.time() + 0.25
            while time.time() < deadline:
                r, _, _ = _sel.select([fd], [], [], 0.05)
                if not r:
                    continue
                ch = os.read(fd, 1)
                if not ch:
                    break
                resp += ch
                if ch == b'R':
                    break
            m = re.search(br'(\d+);(\d+)R', resp)
            if m:
                return int(m.group(1)), int(m.group(2))
        finally:
            _termios.tcsetattr(fd, _termios.TCSADRAIN, old)
    except Exception:
        return None
    return None


def _resize_for_display(img_path: Path, cfg) -> Path:
    # Redimensiona para exibição (estilo neofetch): respeita neofetch_size (ex: 250px, 320px, auto)
    size_cfg = str(getattr(cfg, "neofetch_size", "") or "320px").strip().lower()
    target_w = 400
    if size_cfg.endswith("px"):
        try:
            target_w = int(size_cfg[:-2])
        except Exception:
            target_w = 400
    elif size_cfg.endswith("%"):
        try:
            pct = int(size_cfg[:-1])
            cols, _rows = _term_size()
            # aproximação: 9px por célula
            target_w = max(120, int(cols * 9 * pct / 100))
        except Exception:
            target_w = 320
    elif size_cfg == "auto":
        cols, rows = _term_size()
        # parecido com neofetch: largura ~1/3 do terminal, altura limitada
        target_w = max(220, min(480, int(cols * 9 * 0.35)))
    target_w = max(120, min(900, target_w))

    # Cache do resize: converter a MESMA foto a cada shell custava 80-150ms.
    # A conversao continua igual — so e refeita quando a foto/tamanho muda.
    _cache_dir = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "kitty_fundo"
    out = _cache_dir / "neokit_display.png"
    _meta = _cache_dir / "neokit_display.json"
    _key: dict | None = None
    try:
        _st = img_path.resolve().stat()
        _key = {"src": str(img_path.resolve()), "mtime_ns": _st.st_mtime_ns,
                "size": _st.st_size, "target_w": target_w}
        if out.exists() and json.loads(_meta.read_text(encoding="utf-8")) == _key:
            return out
    except Exception:
        _key = None

    def _save_meta() -> None:
        if _key is not None:
            try:
                _cache_dir.mkdir(parents=True, exist_ok=True)
                _meta.write_text(json.dumps(_key), encoding="utf-8")
            except Exception:
                pass

    try:
        from PIL import Image  # type: ignore
        im = Image.open(img_path)
        w, h = im.size
        if w <= 0 or h <= 0:
            return img_path
        # limita também por altura para não estourar o terminal
        target_h = 460
        scale = min(target_w / w, target_h / h, 1.0)
        # se for muito pequeno, não amplia demais
        if scale >= 1.0 and w <= target_w and h <= target_h:
            return img_path
        new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
        im = im.convert("RGB").resize(new_size, Image.LANCZOS)
        _cache_dir.mkdir(parents=True, exist_ok=True)
        im.save(out, format="PNG", optimize=False)
        _save_meta()
        return out
    except Exception:
        # fallback: magick
        magick = shutil.which("magick") or shutil.which("convert")
        if magick:
            _cache_dir.mkdir(parents=True, exist_ok=True)
            try:
                cmd = [magick, str(img_path), "-resize", f"{target_w}x420>", str(out)]
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                if r.returncode == 0 and out.exists():
                    _save_meta()
                    return out
            except Exception:
                pass
        return img_path


def render_neokit(*, image: str | None = None, no_image: bool = False, verbose: bool = False, logo_mode: bool = False) -> int:
    cfg = load_config()
    img = image
    if not img:
        nf = Path(os.path.expanduser(cfg.neofetch_output or "/tmp/neofetch_bg.png"))
        if nf.exists():
            img = str(nf)
        else:
            cur = Path.home() / ".cache/kitty_fundo/current_background.png"
            if cur.exists():
                img = str(cur)

    info = collect_info()
    user = os.environ.get("USER") or os.environ.get("LOGNAME") or "user"
    host = platform.node() or "host"
    title = f"{user}@{host}"
    sep = "-" * len(title)

    c_title = "\033[1;36m"
    c_key = "\033[1;36m"
    c_reset = "\033[0m"

    info_lines: list[str] = []
    info_lines.append(f"{c_title}{title}{c_reset}")
    info_lines.append(f"{c_title}{sep}{c_reset}")
    for k, v in info:
        if "\n" in v:
            for i, line in enumerate(v.splitlines()):
                kk = k if i == 0 else " " * len(k)
                info_lines.append(f"{c_key}{kk}{c_reset}: {line}")
        else:
            info_lines.append(f"{c_key}{k}{c_reset}: {v}")
    # corzinhas estilo neofetch
    info_lines.append("")
    blocks = "".join(f"\033[4{i}m   \033[0m" for i in range(0, 8))
    info_lines.append(blocks)

    img_path = Path(img) if img else None
    in_kitty = bool(os.environ.get("KITTY_PID") or os.environ.get("KITTY_WINDOW_ID") or os.environ.get("TERM", "").startswith("xterm-kitty"))
    can_image = bool(img_path and img_path.exists() and not no_image and not logo_mode and in_kitty and (shutil.which("kitten") or shutil.which("kitty")) and sys.stdout.isatty())

    if can_image:
        kitten = shutil.which("kitten") or shutil.which("kitty") or "kitten"
        try:
            show_img = _resize_for_display(img_path, cfg)
            cols, rows_term, px_w, px_h = _term_pixels()
            cell_w = (px_w / cols) if cols and px_w else 9
            cell_h = (px_h / rows_term) if rows_term and px_h else 18
            # tamanho da imagem em px
            img_px_w = img_px_h = None
            try:
                from PIL import Image  # type: ignore
                with Image.open(show_img) as im:
                    img_px_w, img_px_h = im.size
            except Exception:
                pass

            placed = False
            pos = _cursor_pos()
            if pos is not None and img_px_w and img_px_h:
                img_cols = max(10, min(cols // 2, int((img_px_w / cell_w) + 0.99)))
                img_rows = max(8, int((img_px_h / cell_h) + 0.99))
                # garante que infos caibam ao lado
                left_col = img_cols + 2
                if left_col < cols - 20:
                    row, _ = pos
                    # reserva espaço
                    block_rows = max(img_rows, len(info_lines))
                    sys.stdout.write("\n" * block_rows)
                    sys.stdout.flush()
                    sys.stdout.write(f"\033[{block_rows}A")
                    sys.stdout.flush()
                    # reaproveita a posição inicial (evita 2ª consulta ao cursor)
                    base_row = row
                    if verbose:
                        print(f"[neokit] side image={show_img} px={img_px_w}x{img_px_h} cells={img_cols}x{img_rows} at row={base_row}", file=sys.stderr)
                    cmd = [kitten, "icat", "--transfer-mode=file", f"--place={img_cols}x{img_rows}@0x{base_row - 1}", str(show_img)]
                    r = subprocess.run(cmd, timeout=5)
                    if r.returncode == 0:
                        for i, line in enumerate(info_lines):
                            sys.stdout.write(f"\033[{base_row + i};{left_col}H{line}")
                        end_row = base_row + block_rows
                        sys.stdout.write(f"\033[{end_row};1H\n")
                        sys.stdout.flush()
                        placed = True
                    elif verbose:
                        print(f"[neokit] icat place falhou rc={r.returncode}")
            if not placed:
                # fallback simples
                if verbose:
                    print(f"[neokit] fallback simples image={show_img}")
                cmd = [kitten, "icat", "--align", "left", str(show_img)]
                r = subprocess.run(cmd, timeout=5)
                if r.returncode == 0:
                    print()
                for line in info_lines:
                    print(line)
            return 0
        except Exception as e:
            if verbose:
                print(f"[neokit] erro imagem: {e}")
            # cai para logo ASCII

    # fallback: logo ASCII + infos lado a lado
    logo_lines = _pick_logo()
    width = max((_visible_len(l) for l in logo_lines), default=0) + 2
    total = max(len(logo_lines), len(info_lines))
    for i in range(total):
        left = logo_lines[i] if i < len(logo_lines) else ""
        right = info_lines[i] if i < len(info_lines) else ""
        pad = " " * max(1, width - _visible_len(left))
        if right:
            print(f"{left}{pad}{right}")
        else:
            print(left)
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="neokit", description="NeoKit - foto + info do sistema (kitty)")
    ap.add_argument("--image", default=None, help="imagem a exibir (default: neofetch_output/current_background)")
    ap.add_argument("--no-image", action="store_true", help="não mostrar foto (usa logo ASCII)")
    ap.add_argument("--logo", action="store_true", help="forçar logo ASCII")
    ap.add_argument("--verbose", action="store_true")
    # compat com args comuns do neofetch
    ap.add_argument("--source", default=None)
    ap.add_argument("--backend", default=None)
    ap.add_argument("--size", default=None)
    ap.add_argument("--off", action="store_true")
    args, _unknown = ap.parse_known_args(argv)
    img = args.image or args.source
    no_image = args.no_image or args.off
    return render_neokit(image=img, no_image=no_image, verbose=args.verbose, logo_mode=bool(args.logo))


if __name__ == "__main__":
    raise SystemExit(main())
