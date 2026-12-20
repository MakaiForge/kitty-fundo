from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path

APP_NAME = "kitty_fundo"
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP_NAME
CONFIG_JSON = CONFIG_DIR / "config.json"
# compat com formato antigo (shell)
CONFIG_LEGACY = CONFIG_DIR / "config"
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / APP_NAME
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / APP_NAME
BACKGROUNDS_DIR = CACHE_DIR / "backgrounds"
CURRENT_BACKGROUND_LINK = CACHE_DIR / "current_background.png"
KITTY_CONF_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "kitty"
BACKGROUND_CONF = KITTY_CONF_DIR / "background.conf"
KITTY_CONF = KITTY_CONF_DIR / "kitty.conf"
KEYBINDS_CONF = KITTY_CONF_DIR / "kitty_fundo_keybinds.conf"
LOG_FILE = STATE_DIR / "kitty_fundo.log"


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, ""))
    except Exception:
        return default


@dataclass
class Config:
    pasta: str = ""
    escurecer: int = 30
    extensoes: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
    keybinds: dict[str, str] | None = None  # ex: {"alt+1": "slot:1", "alt+w": "all"}
    neofetch_enabled: bool = True
    neofetch_source: str = ""  # vazio = usa foto aleatória da pasta
    neofetch_output: str = "/tmp/neofetch_bg.png"
    neofetch_size: str = "250px"
    neofetch_backend: str = "kitty"
    neofetch_darken: int = 30
    auto_rotate_enabled: bool = False
    auto_rotate_minutes: int = 5
    background_layout: str = "scaled"
    webp_frame: str = "first"  # quadro usado quando WebP animado vira fundo estático
    terminal: dict | None = None

    def normalized(self) -> "Config":
        pasta = os.path.expanduser(self.pasta.strip())
        escurecer = max(0, min(100, int(self.escurecer)))
        keybinds = dict(self.keybinds or {})
        neofetch_darken = max(-100, min(100, int(self.neofetch_darken)))
        neofetch_size = str(self.neofetch_size or "250px").strip() or "250px"
        neofetch_backend = str(self.neofetch_backend or "kitty").strip() or "kitty"
        neofetch_output = os.path.expanduser(str(self.neofetch_output or "/tmp/neofetch_bg.png").strip())
        neofetch_source = os.path.expanduser(str(self.neofetch_source or "").strip())
        auto_rotate_minutes = int(self.auto_rotate_minutes)
        if auto_rotate_minutes not in (1, 5, 10, 15, 20, 30, 60):
            # aceita qualquer valor >=1 mas normaliza mínimo
            auto_rotate_minutes = max(1, min(1440, auto_rotate_minutes))
        terminal = dict(self.terminal or {})
        webp_frame = str(getattr(self, "webp_frame", "first") or "first").strip().lower()
        if webp_frame not in ("first", "middle", "last"):
            webp_frame = "first"
        background_layout = str(getattr(self, "background_layout", "scaled") or "scaled").strip().lower()
        if background_layout not in ("scaled", "cscaled", "tiled", "clamped", "centered", "mirror-tiled"):
            background_layout = "scaled"
        return Config(
            pasta=pasta, escurecer=escurecer, extensoes=self.extensoes, keybinds=keybinds,
            neofetch_enabled=bool(self.neofetch_enabled),
            neofetch_source=neofetch_source,
            neofetch_output=neofetch_output,
            neofetch_size=neofetch_size,
            neofetch_backend=neofetch_backend,
            neofetch_darken=neofetch_darken,
            auto_rotate_enabled=bool(self.auto_rotate_enabled),
            auto_rotate_minutes=auto_rotate_minutes,
            background_layout=background_layout,
            webp_frame=webp_frame,
            terminal=terminal,
        )

    def validate(self) -> list[str]:
        errs: list[str] = []
        c = self.normalized()
        if not c.pasta:
            errs.append("pasta não configurada")
        elif not os.path.isdir(c.pasta):
            errs.append(f"pasta não existe: {c.pasta}")
        if not (0 <= c.escurecer <= 100):
            errs.append("escurecer deve ser 0..100")
        return errs


def ensure_dirs() -> None:
    for p in (CONFIG_DIR, STATE_DIR, CACHE_DIR, BACKGROUNDS_DIR, KITTY_CONF_DIR):
        p.mkdir(parents=True, exist_ok=True)


def _load_legacy() -> dict:
    if not CONFIG_LEGACY.exists():
        return {}
    data: dict[str, str] = {}
    for line in CONFIG_LEGACY.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")
    out: dict = {}
    if "PASTA" in data:
        out["pasta"] = data["PASTA"]
    if "ESCURECER" in data:
        try:
            out["escurecer"] = int(data["ESCURECER"])
        except Exception:
            pass
    return out


def load_config() -> Config:
    data: dict = {}
    if CONFIG_JSON.exists():
        try:
            data = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    # fallback/merge legacy (mantém compat com config antigo)
    legacy = _load_legacy()
    for k, v in legacy.items():
        data.setdefault(k, v)
    cfg = Config(
        pasta=str(data.get("pasta", "")),
        escurecer=int(data.get("escurecer", 30)),
        keybinds=data.get("keybinds") or default_keybinds(),
        neofetch_enabled=bool(data.get("neofetch_enabled", True)),
        neofetch_source=str(data.get("neofetch_source", "")),
        neofetch_output=str(data.get("neofetch_output", "/tmp/neofetch_bg.png")),
        neofetch_size=str(data.get("neofetch_size", "250px")),
        neofetch_backend=str(data.get("neofetch_backend", "kitty")),
        neofetch_darken=int(data.get("neofetch_darken", data.get("escurecer", 30))),
        auto_rotate_enabled=bool(data.get("auto_rotate_enabled", False)),
        auto_rotate_minutes=int(data.get("auto_rotate_minutes", 5)),
        background_layout=str(data.get("background_layout", "scaled")),
        webp_frame=str(data.get("webp_frame", "first")),
        terminal=data.get("terminal") or {},
    )
    return cfg.normalized()


def default_keybinds() -> dict[str, str]:
    # comandos padrão: troca todos, e slots 1..0
    return {
        "ctrl+alt+w": "all",
        "ctrl+alt+1": "1",
        "ctrl+alt+2": "2",
        "ctrl+alt+3": "3",
        "ctrl+alt+4": "4",
        "ctrl+alt+5": "5",
        "ctrl+alt+6": "6",
        "ctrl+alt+7": "7",
        "ctrl+alt+8": "8",
        "ctrl+alt+9": "9",
        "ctrl+alt+0": "10",
    }



def save_config(cfg: Config) -> Path:
    ensure_dirs()
    cfg = cfg.normalized()
    CONFIG_JSON.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # escreve também o formato antigo para compat com scripts existentes
    CONFIG_LEGACY.write_text(
        f'PASTA="{cfg.pasta}"\nESCURECER={cfg.escurecer}\n',
        encoding="utf-8",
    )
    return CONFIG_JSON


def _kitty_escape_arg(s: str) -> str:
    # kitty.conf interpreta espaços como separadores; escapa espaços e barras
    return s.replace("\\", "\\\\").replace(" ", "\\ ")


def generate_keybinds_conf(cfg: Config | None = None, cli_path: str | None = None) -> Path:
    """Gera include de keybinds para o kitty.conf."""
    ensure_dirs()
    cfg = (cfg or load_config()).normalized()
    cli = cli_path or str(Path.home() / "kitty" / "kitty_fundo_cli.py")
    # se o projeto estiver aqui, usa esse caminho
    repo_cli = Path(__file__).resolve().parent.parent / "kitty_fundo_cli.py"
    if repo_cli.exists():
        cli = str(repo_cli)
    cli_arg = _kitty_escape_arg(cli)
    lines = [
        "# Gerado por Kitty Fundo - não editar manualmente (use a GUI/CLI)",
        "# Atalhos para trocar fundo por janela/slot",
    ]
    for key, target in (cfg.keybinds or {}).items():
        target = str(target).strip()
        if not target:
            continue
        # usa launch --type=background para não abrir janela
        # para target all/current/slot, chama o cli
        if target == "all":
            cmd = f"launch --type=background --allow-remote-control python3 {cli_arg} apply --all --quiet"
        elif target == "current":
            cmd = f"launch --type=background --allow-remote-control python3 {cli_arg} apply --target current --quiet"
        else:
            cmd = f"launch --type=background --allow-remote-control python3 {cli_arg} apply --target {target} --quiet"
        lines.append(f"map {key} {cmd}")
    KEYBINDS_CONF.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return KEYBINDS_CONF


def ensure_keybinds_include() -> dict:
    """Garante include do arquivo de keybinds no kitty.conf."""
    ensure_dirs()
    KITTY_CONF.parent.mkdir(parents=True, exist_ok=True)
    if not KITTY_CONF.exists():
        KITTY_CONF.write_text("allow_remote_control yes\nlisten_on unix:/tmp/kitty_fundo-{kitty_pid}.sock\ninclude kitty_fundo_keybinds.conf\n", encoding="utf-8")
        return {"changed": True}
    content = KITTY_CONF.read_text(encoding="utf-8", errors="ignore")
    line = "include kitty_fundo_keybinds.conf"
    if line in content.splitlines():
        return {"changed": False}
    KITTY_CONF.write_text(content.rstrip() + "\n" + line + "\n", encoding="utf-8")
    return {"changed": True}


def config_summary(cfg: Config | None = None) -> dict:
    cfg = (cfg or load_config()).normalized()
    return {
        "config_json": str(CONFIG_JSON),
        "config_legacy": str(CONFIG_LEGACY),
        "pasta": cfg.pasta,
        "escurecer": cfg.escurecer,
        "auto_rotate": {
            "enabled": cfg.auto_rotate_enabled,
            "minutes": cfg.auto_rotate_minutes,
            "scope": "all",
        },
        "neofetch": {
            "enabled": cfg.neofetch_enabled,
            "source": cfg.neofetch_source,
            "output": cfg.neofetch_output,
            "size": cfg.neofetch_size,
            "backend": cfg.neofetch_backend,
            "darken": cfg.neofetch_darken,
        },
        "background_conf": str(BACKGROUND_CONF),
        "kitty_conf": str(KITTY_CONF),
        "keybinds_conf": str(KEYBINDS_CONF),
        "keybinds": cfg.keybinds,
        "cache_dir": str(BACKGROUNDS_DIR),
        "log_file": str(LOG_FILE),
        "existe_pasta": os.path.isdir(cfg.pasta) if cfg.pasta else False,
    }
