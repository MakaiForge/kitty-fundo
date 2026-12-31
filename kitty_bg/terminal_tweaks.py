from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

BLOCK_START = "# >>> kitty_fundo_prompt >>>"
BLOCK_END = "# <<< kitty_fundo_prompt <<<"
TERM_BLOCK_START = "# >>> kitty_fundo_terminal >>>"
TERM_BLOCK_END = "# <<< kitty_fundo_terminal <<<"
HOOK_START = "# Kitty Fundo (python) + NeoKit"
HOOK_START_OLD = "# Kitty Fundo (python)"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLI_PATH = PROJECT_ROOT / "kitty_fundo_cli.py"
APP_PATH = PROJECT_ROOT / "kitty_fundo_app.py"


def _launcher() -> str:
    """Caminho absoluto do launcher estável (~/.local/bin/kfundo)."""
    from .paths import LAUNCHER, launcher_abs, record_location
    if not LAUNCHER.exists():
        try:
            record_location()
        except Exception:
            return str(CLI_PATH)
    return launcher_abs()


@dataclass
class PromptPreset:
    id: str
    name: str
    desc: str
    ps1: str
    preview: str


def _u() -> str:
    return os.environ.get("USER") or os.environ.get("LOGNAME") or "user"


def _h() -> str:
    return os.uname().nodename.split(".")[0]


def prompt_presets() -> list[PromptPreset]:
    u = _u()
    h = _h()
    return [
        PromptPreset("default", "Padrão simples (colorido)", "Usuário@host:path$ com cores, limpo e clássico.",
                     r'\[\e[1;32m\]\u@\h\[\e[0m\]:\[\e[1;34m\]\w\[\e[0m\]\$ ', f"{u}@{h}:~/projeto$ "),
        PromptPreset("minimal_arrow", "Minimalista (seta)", "Só o caminho atual + seta. Bem limpo.",
                     r'\[\e[1;36m\]\w\[\e[0m\] \[\e[1;32m\]❯\[\e[0m\] ', "~/projeto ❯ "),
        PromptPreset("two_line", "Duas linhas (pro)", "Linha 1 com user/host/path/hora; linha 2 com prompt.",
                     r'\n\[\e[1;35m\]┌─\[\e[0m\][\[\e[1;32m\]\u\[\e[0m\]@\[\e[1;33m\]\h\[\e[0m\]] \[\e[1;34m\]\w\[\e[0m\] \[\e[2;37m\]\t\[\e[0m\]\n\[\e[1;35m\]└─\[\e[0m\]\$ ',
                     f"┌─[{u}@{h}] ~/projeto 13:45:00\n└─$ "),
        PromptPreset("git_status", "Git + status do último comando", "Mostra branch git e marca ✔/✘ conforme o último comando.",
                     r'SPECIAL_GIT_STATUS', f"{u}@{h}:~/projeto (main) ✔ $ "),
        PromptPreset("powerline_simple", "Powerline simples", "Blocos coloridos (funciona sem Nerd Font).",
                     r'\[\e[44;97m\] \u@\h \[\e[0;34;46m\]\[\e[30m\] \w \[\e[0;36m\]\[\e[0m\] ',
                     f" {u}@{h} > ~/projeto > "),
        PromptPreset("nerd_icons", "Nerd Font (ícones)", "Com ícones (requer Nerd Font instalada).",
                     r'\[\e[1;32m\] \u\[\e[0m\] \[\e[1;34m\] \w\[\e[0m\] \[\e[1;33m\]$(__git_ps1 " %s" 2>/dev/null)\[\e[0m\]\n\[\e[1;32m\]❯\[\e[0m\] ',
                     f" {u}  ~/projeto  main\n❯ "),
        PromptPreset("dollar_clean", "Só pasta + $ (básico)", "Minimalão, sem user/host.",
                     r'\[\e[1;34m\]\W\[\e[0m\] \$ ', "projeto $ "),
        PromptPreset("retro_box", "Retro box", "Estilo retro com hora.",
                     r'\[\e[1;36m\][\t]\[\e[0m\] \[\e[1;32m\]\u\[\e[0m\]:\[\e[1;35m\]\W\[\e[0m\]> ',
                     f"[13:45:00] {u}:projeto> "),
        PromptPreset("matrix", "Matrix (hacker verde)", "Verde neon, vibe hacker/Matrix.",
                     r'\[\e[1;32m\][\u@\h]\[\e[0m\] \[\e[0;32m\]\w\[\e[0m\] \[\e[1;32m\]λ\[\e[0m\] ',
                     f"[{u}@{h}] ~/projeto λ "),
        PromptPreset("cyberpunk", "Cyberpunk (magenta/ciano)", "Neon magenta e ciano, futurista.",
                     r'\[\e[1;35m\]⟦\u\[\e[0m\]@\[\e[1;36m\]\h\[\e[1;35m\]⟧\[\e[0m\] \[\e[1;36m\]\w\[\e[0m\] \[\e[1;35m\]⚡\[\e[0m\] ',
                     f"⟦{u}@{h}⟧ ~/projeto ⚡ "),
        PromptPreset("vaporwave", "Vaporwave (rosa/roxo/ciano)", "Estética vaporwave A E S T H E T I C.",
                     r'\[\e[1;35m\]✧\[\e[0m\] \[\e[1;36m\]\u\[\e[0m\] \[\e[1;35m\]//\[\e[0m\] \[\e[1;34m\]\w\[\e[0m\] \[\e[1;35m\]✧\[\e[0m\] ',
                     f"✧ {u} // ~/projeto ✧ "),
        PromptPreset("sakura", "Sakura (rosa suave)", "Tema rosa/feminino suave, delicado.",
                     r'\[\e[1;35m\]🌸 \u\[\e[0m\] \[\e[0;35m\]at\[\e[0m\] \[\e[1;95m\]\W\[\e[0m\] \[\e[1;35m\]❯\[\e[0m\] ',
                     f"🌸 {u} at projeto ❯ "),
        PromptPreset("rain", "Chuvoso (azul calmo)", "Azul frio, calmo, vibe chuva.",
                     r'\[\e[1;34m\]☔ \u\[\e[0m\]:\[\e[1;36m\]\w\[\e[0m\] \[\e[1;34m\]~>\[\e[0m\] ',
                     f"☔ {u}:~/projeto ~> "),
        PromptPreset("electric", "Elétrico (amarelo/raio)", "Energia alta, amarelo elétrico.",
                     r'\[\e[1;33m\]⚡\u\[\e[0m\]@\[\e[1;33m\]\h\[\e[0m\] \[\e[1;37m\]\w\[\e[0m\] \[\e[1;33m\]⚡\[\e[0m\] ',
                     f"⚡{u}@{h} ~/projeto ⚡ "),
        PromptPreset("fire", "Fogo (vermelho/laranja)", "Quente, vermelho intenso.",
                     r'\[\e[1;31m\]🔥 \u\[\e[0m\] \[\e[1;33m\]\w\[\e[0m\] \[\e[1;31m\]▸\[\e[0m\] ',
                     f"🔥 {u} ~/projeto ▸ "),
        PromptPreset("ocean", "Oceano (azul/verde água)", "Profundo, azul oceano.",
                     r'\[\e[1;36m\]🌊 \u\[\e[0m\] \[\e[0;34m\]\w\[\e[0m\] \[\e[1;36m\]›\[\e[0m\] ',
                     f"🌊 {u} ~/projeto › "),
        PromptPreset("dracula", "Dracula (roxo/rosa)", "Inspiração Dracula: roxo, rosa, ciano.",
                     r'\[\e[1;35m\]🦇 \u\[\e[0m\] \[\e[1;36m\]\w\[\e[0m\] \[\e[1;35m\]❯\[\e[0m\] ',
                     f"🦇 {u} ~/projeto ❯ "),
        PromptPreset("gruvbox", "Gruvbox (amarelo/verde)", "Cores quentes Gruvbox.",
                     r'\[\e[1;33m\][\u]\[\e[0m\] \[\e[1;32m\]\w\[\e[0m\] \[\e[1;31m\]➜\[\e[0m\] ',
                     f"[{u}] ~/projeto ➜ "),
        PromptPreset("nord", "Nord (azul gelo)", "Paleta Nord, fria e limpa.",
                     r'\[\e[1;94m\]\u\[\e[0m\] \[\e[1;96m\]\w\[\e[0m\] \[\e[1;34m\]❄\[\e[0m\] ',
                     f"{u} ~/projeto ❄ "),
        PromptPreset("monokai", "Monokai (verde/rosa/amarelo)", "Clássico Monokai.",
                     r'\[\e[1;32m\]\u\[\e[0m\]@\[\e[1;35m\]\h\[\e[0m\]:\[\e[1;33m\]\w\[\e[0m\]$ ',
                     f"{u}@{h}:~/projeto$ "),
        PromptPreset("tokyo_night", "Tokyo Night (azul/roxo)", "Noite em Tokyo, neon suave.",
                     r'\[\e[1;34m\]🌃 \u\[\e[0m\] \[\e[1;35m\]\w\[\e[0m\] \[\e[1;36m\]❯\[\e[0m\] ',
                     f"🌃 {u} ~/projeto ❯ "),
        PromptPreset("catppuccin", "Catppuccin (pastel)", "Tons pastel suaves (Mocha/Latte vibe).",
                     r'\[\e[1;35m\]󰄛 \u\[\e[0m\] \[\e[1;34m\]\w\[\e[0m\] \[\e[1;32m\]›\[\e[0m\] ',
                     f"🐱 {u} ~/projeto › "),
        PromptPreset("hacker_green", "Hacker (root green)", "Estilo root/hacker, verde forte.",
                     r'\[\e[1;32m\][\u@\h \W]\$\[\e[0m\] ',
                     f"[{u}@{h} projeto]$ "),
        PromptPreset("powerline_arrow", "Powerline arrow (setas)", "Setas powerline com blocos.",
                     r'\[\e[30;44m\] \u \[\e[34;42m\]\[\e[30m\] \h \[\e[32;43m\]\[\e[30m\] \w \[\e[33;0m\]\[\e[0m\] ',
                     f" {u} > {h} > ~/projeto > "),
        PromptPreset("powerline_blue", "Powerline Azul", "Powerline azul degradê (Nerd Font).",
                     r'\[\e[44;97;1m\] \u \[\e[0;34;104m\]\[\e[97m\] \h \[\e[0;94;46m\]\[\e[30m\] \w \[\e[0;36m\]\[\e[0m\] ',
                     f" {u} > {h} > ~/projeto > "),
        PromptPreset("powerline_purple", "Powerline Roxo/Magenta", "Powerline roxo neon (Nerd Font).",
                     r'\[\e[45;97;1m\] \u@\h \[\e[0;35;44m\]\[\e[97m\] \w \[\e[0;34;40m\]\[\e[0m\] ',
                     f" {u}@{h} > ~/projeto > "),
        PromptPreset("powerline_green", "Powerline Verde (hacker)", "Powerline verde estilo hacker (Nerd Font).",
                     r'\[\e[42;30;1m\] \u \[\e[0;32;100m\]\[\e[97m\] \w \[\e[0;90m\]\[\e[0m\] ',
                     f" {u} > ~/projeto > "),
        PromptPreset("powerline_fire", "Powerline Fogo", "Powerline vermelho/laranja (Nerd Font).",
                     r'\[\e[41;97;1m\] \u \[\e[0;31;43m\]\[\e[30m\] \w \[\e[0;33m\]\[\e[0m\] ',
                     f" {u} > ~/projeto > "),
        PromptPreset("powerline_cyan", "Powerline Ciano", "Powerline ciano/azul (Nerd Font).",
                     r'\[\e[46;30;1m\] \u@\h \[\e[0;36;44m\]\[\e[97m\] \w \[\e[0;34m\]\[\e[0m\] ',
                     f" {u}@{h} > ~/projeto > "),
        PromptPreset("powerline_two_line", "Powerline 2 linhas", "Powerline em duas linhas com hora (Nerd Font).",
                     r'\n\[\e[45;97;1m\] \u@\h \[\e[0;35;44m\]\[\e[97m\] \w \[\e[0;34;100m\]\[\e[97m\] \t \[\e[0;90m\]\[\e[0m\]\n\[\e[1;35m\] ❯\[\e[0m\] ',
                     f" {u}@{h} > ~/projeto > 13:45:00\\n ❯ "),
        PromptPreset("powerline_git", "Powerline + Git/Status", "Powerline com branch git e ✔/✘ (dinâmico).",
                     r'SPECIAL_POWERLINE_GIT',
                     f" {u} > ~/projeto (main) ✔ > "),
        PromptPreset("powerline_icons", "Powerline Ícones (Nerd)", "Powerline com ícones (requer Nerd Font).",
                     r'\[\e[44;97;1m\]  \u \[\e[0;34;42m\]\[\e[30m\]  \w \[\e[0;32m\]\[\e[0m\] ',
                     f"  {u} >  ~/projeto > "),
        PromptPreset("powerline_minimal", "Powerline Minimal", "Powerline limpo só com caminho.",
                     r'\[\e[44;97;1m\] \w \[\e[0;34m\]\[\e[0m\] ',
                     " ~/projeto > "),
        PromptPreset("minimal_zen", "Zen (minimal clean)", "Bem limpo, só caminho e seta.",
                     r'\[\e[2;37m\]\w\[\e[0m\] \[\e[1;37m\]›\[\e[0m\] ',
                     f"~/projeto › "),
        PromptPreset("emoji_fun", "Emoji Fun (colorido)", "Divertido com emoji e cores.",
                     r'\[\e[1;33m\]😺 \u\[\e[0m\] \[\e[1;36m\]📁 \W\[\e[0m\] \[\e[1;32m\]➜\[\e[0m\] ',
                     f"😺 {u} 📁 projeto ➜ "),
        PromptPreset("arch_blue", "Arch Linux (azul)", "Vibe Arch Linux azul.",
                     r'\[\e[1;34m\] \u\[\e[0m\] \[\e[1;37m\]\w\[\e[0m\] \[\e[1;34m\]❯\[\e[0m\] ',
                     f" {u} ~/projeto ❯ "),
        PromptPreset("ubuntu_orange", "Ubuntu (laranja/roxo)", "Cores Ubuntu.",
                     r'\[\e[1;32m\]\u@\h\[\e[0m\]:\[\e[1;34m\]\w\[\e[0m\]\[\e[1;33m\]$\[\e[0m\] ',
                     f"{u}@{h}:~/projeto$ "),
        PromptPreset("red_alert", "Red Alert (vermelho)", "Vermelho forte, alerta.",
                     r'\[\e[1;31m\][!\u!\h]\[\e[0m\] \[\e[1;31m\]\w\[\e[0m\] # ',
                     f"[!{u}!{h}] ~/projeto # "),
        PromptPreset("golden", "Golden (dourado)", "Dourado/amarelo elegante.",
                     r'\[\e[1;33m\]★ \u\[\e[0m\] \[\e[0;33m\]\w\[\e[0m\] \[\e[1;33m\]$\[\e[0m\] ',
                     f"★ {u} ~/projeto $ "),
        PromptPreset("ice", "Ice (azul claro)", "Azul gelo brilhante.",
                     r'\[\e[1;96m\]❄ \u\[\e[0m\] \[\e[0;96m\]\w\[\e[0m\] \[\e[1;97m\]❯\[\e[0m\] ',
                     f"❄ {u} ~/projeto ❯ "),
    ]


EMOJI_CHOICES = [
    ("(nenhum)", ""),
    ("🚀 foguete", "🚀"),
    ("😎 óculos", "😎"),
    ("🔥 fogo", "🔥"),
    ("💀 caveira", "💀"),
    ("🐱 gato", "🐱"),
    ("🐧 pinguim", "🐧"),
    ("⚡ raio", "⚡"),
    ("🎮 game", "🎮"),
    ("🧠 cérebro", "🧠"),
    ("👑 coroa", "👑"),
    ("🌙 lua", "🌙"),
    ("⭐ estrela", "⭐"),
    ("🛸 ovni", "🛸"),
    ("💻 laptop", "💻"),
]

COLOR_CHOICES = [
    ("verde", "32"),
    ("ciano", "36"),
    ("azul", "34"),
    ("magenta", "35"),
    ("amarelo", "33"),
    ("vermelho", "31"),
    ("branco", "97"),
]

WELCOME_CHOICES = [
    ("NeoKit (foto + info)", "neokit"),
    ("NeoKit só logo", "neokit_logo"),
    ("fastfetch", "fastfetch"),
    ("fortune + cowsay", "fortune"),
    ("mensagem simples", "simple"),
    ("nenhum", "none"),
]


def default_terminal_settings() -> dict:
    return {
        "prompt_preset": "default",
        "prompt_name": "",
        "prompt_emoji": "",
        "prompt_color": "32",
        "prompt_show_time": False,
        "prompt_show_git": False,
        "prompt_show_exit": False,
        "prompt_two_line": False,
        "prompt_bold": True,
        "prompt_italic": False,
        "prompt_underline": False,
        "prompt_dim": False,
        "prompt_strike": False,
        "use_starship": False,
        "welcome": "neokit",
        "sudo_emoji": False,
        "sudo_emoji_icon": "⚠️",
        "pkg_emoji": False,
        "pkg_emoji_icon": "📦",
        "cmd_not_found_fun": False,
        "aliases_pack": False,
        "history_pack": False,
        "completion_pack": False,
        "extract_alias": False,
        "git_aliases": False,
        "safety_confirm": False,
        "git_emoji": False,
        "git_emoji_icon": "🌿",
        "docker_emoji": False,
        "docker_emoji_icon": "🐳",
        "ssh_emoji": False,
        "ssh_emoji_icon": "🌐",
        "npm_emoji": False,
        "npm_emoji_icon": "📜",
        "python_emoji": False,
        "python_emoji_icon": "🐍",
        "msg_color": "36",
        "msg_bold": True,
    }


def _sanitize_name(name: str) -> str:
    name = (name or "").strip()
    # permite letras/numeros/espaço/emoji simples; remove chars perigosos de shell
    name = re.sub(r'[`$\\\"\';\n\r\t]', '', name)
    return name[:24]


def _color(code: str) -> str:
    return code if code in {c for _, c in COLOR_CHOICES} else "32"

_COLOR_NAME = {"32":"green","36":"cyan","34":"blue","35":"purple","33":"yellow","31":"red","97":"white"}

def _starship_color(code: str) -> str:
    return _COLOR_NAME.get(_color(code), "green")


def _preset_by_id(pid: str) -> PromptPreset:
    for p in prompt_presets():
        if p.id == pid:
            return p
    return prompt_presets()[0]


def build_ps1(settings: dict) -> tuple[str, str]:
    """Retorna (ps1_ou_special, preview)."""
    s = {**default_terminal_settings(), **(settings or {})}
    preset = _preset_by_id(str(s.get("prompt_preset", "default")))
    name = _sanitize_name(str(s.get("prompt_name", ""))) or "\\u"
    emoji = str(s.get("prompt_emoji", "") or "").strip()
    emoji = re.sub(r'[`$\\\"\';\n\r\t]', '', emoji)
    if len(emoji) > 8:
        emoji = emoji[:8]
    color = _color(str(s.get("prompt_color", "32")))
    show_time = bool(s.get("prompt_show_time"))
    show_git = bool(s.get("prompt_show_git"))
    show_exit = bool(s.get("prompt_show_exit"))
    two_line = bool(s.get("prompt_two_line"))
    use_starship = bool(s.get("use_starship"))

    if use_starship:
        return ("__STARSHIP__", f"{emoji+' ' if emoji else ''}{name}@host:~/projeto$ (Starship)")

    style_codes = []
    if bool(s.get("prompt_bold", True)):
        style_codes.append("1")
    if bool(s.get("prompt_dim")):
        style_codes.append("2")
    if bool(s.get("prompt_italic")):
        style_codes.append("3")
    if bool(s.get("prompt_underline")):
        style_codes.append("4")
    if bool(s.get("prompt_strike")):
        style_codes.append("9")
    style_prefix = (";".join(style_codes) + ";") if style_codes else ""
    style_seq = f"\\[\\e[{style_prefix}{color}m\\]" 

    # preset git_status = dinâmico dedicado
    if preset.id == "git_status":
        parts = []
        if show_time:
            parts.append("\\[\\e[2;37m\\]\\t\\[\\e[0m\\] ")
        if emoji:
            parts.append(emoji + " ")
        parts.append(f"{style_seq}{name}@\\h\\[\\e[0m\\]")
        parts.append(":\\[\\e[1;34m\\]\\w\\[\\e[0m\\]")
        base = "".join(parts)
        preview = f"{(''+emoji+' ') if emoji else ''}{name}@host:~/projeto (main) ✔ $"
        if show_time:
            preview = "13:45:00 " + preview
        return ("__DYNAMIC__|" + base + "|" + ("1" if (show_git or True) else "0") + "|" + ("1" if (show_exit or True) else "0") + "|" + ("1" if two_line else "0") + "|" + ("1" if show_time else "0"), preview)

    # preset powerline_git = powerline dinâmico com git/status
    if preset.id == "powerline_git":
        e = (emoji + " ") if emoji else ""
        base = (
            f"{e}\\[\\e[44;97;1m\\] {name} \\[\\e[0;34;46m\\]"
            f"\\[\\e[30m\\] \\w \\[\\e[0;36m\\]\\[\\e[0m\\]"
        )
        # preview com ANSI (renderizável no GUI)
        preview = f"{e}\\[\\e[44;97;1m\\] {name} \\[\\e[0;34;46m\\]\\[\\e[30m\\] ~/projeto \\[\\e[0;36;43m\\]\\[\\e[30m\\] main \\[\\e[0;33m\\]\\[\\e[0m\\] \\[\\e[1;32m\\]✔\\[\\e[0m\\] "
        return ("__DYNAMIC_POWERLINE__|" + base + "|1|1|" + ("1" if two_line else "0") + "|" + ("1" if show_time else "0"), preview)

    # presets visuais: respeitam layout do preset.
    # se usuário pediu git/exit em cima de preset visual, usa PROMPT_COMMAND mas preserva o base do preset.
    if show_exit or show_git:
        ps1 = preset.ps1
        # aplica estilo/cor no nome quando possível
        def _apply_style_color_visual(text: str) -> str:
            m = re.search(r'(\\\[\\e\[[0-9;]*m\\\])\\u(?![A-Za-z])', text)
            if m:
                return text[:m.start(1)] + style_seq + text[m.end(1):]
            return text
        ps1 = _apply_style_color_visual(ps1)
        if name != "\\u":
            ps1 = ps1.replace("\\u", name)
        if emoji:
            ps1 = emoji + " " + ps1
        if show_time and "\\t" not in ps1:
            ps1 = r'\[\e[2;37m\]\t\[\e[0m\] ' + ps1
        if two_line and "\\n" not in ps1:
            ps1 = ps1.replace("\\$ ", "\\n\\$ ")
        base = ps1
        preview = preset.preview
        if name != "\\u":
            preview = preview.replace(_u(), name)
        if emoji:
            preview = emoji + " " + preview
        return ("__DYNAMIC_PRESET__|" + base + "|" + ("1" if show_git else "0") + "|" + ("1" if show_exit else "0") + "|" + ("1" if two_line else "0") + "|" + ("1" if show_time else "0"), preview)

    # static preset
    ps1 = preset.ps1
    style_codes = []
    if bool(s.get("prompt_bold", True)):
        style_codes.append("1")
    if bool(s.get("prompt_dim")):
        style_codes.append("2")
    if bool(s.get("prompt_italic")):
        style_codes.append("3")
    if bool(s.get("prompt_underline")):
        style_codes.append("4")
    if bool(s.get("prompt_strike")):
        style_codes.append("9")
    style_prefix = (";".join(style_codes) + ";") if style_codes else ""
    style_seq = f"\\[\\e[{style_prefix}{color}m\\]" 

    # aplica cor+estilo no segmento do usuário (onde aparece \u)
    import re as _re
    def _apply_style_color(text: str) -> str:
        # se há \u, aplica no color code imediatamente antes de \u
        m = re.search(r'(\\\[\\e\[[0-9;]*m\\\])\\u(?![A-Za-z])', text)
        if m:
            return text[:m.start(1)] + style_seq + text[m.end(1):]
        # fallback: primeira cor bold
        replaced = {'done': False}
        def repl(m2):
            if replaced['done']:
                return m2.group(0)
            replaced['done'] = True
            return style_seq
        return _re.sub(r'\\\[\\e\[1;(3[0-7]|9[0-7])m\\\]', repl, text, count=1)
    ps1 = _apply_style_color(ps1)
    if name != "\\u":
        ps1 = ps1.replace("\\u", name)
    if emoji:
        ps1 = emoji + " " + ps1
    if show_time and "\\t" not in ps1:
        ps1 = r'\[\e[2;37m\]\t\[\e[0m\] ' + ps1
    if two_line and "\\n" not in ps1:
        ps1 = ps1.replace("\\$ ", "\\n\\$ ")
    preview = preset.preview
    if name != "\\u":
        preview = preview.replace(_u(), name)
    if emoji:
        preview = emoji + " " + preview
    return (ps1, preview)


def render_starship_toml(settings: dict) -> str:
    s = {**default_terminal_settings(), **(settings or {})}
    name = _sanitize_name(str(s.get("prompt_name", ""))) or os.environ.get("USER") or "user"
    emoji = str(s.get("prompt_emoji", "") or "").strip()
    emoji = re.sub(r'[`$\\\"\';\n\r\t]', '', emoji)
    if len(emoji) > 8:
        emoji = emoji[:8]
    color = _starship_color(str(s.get("prompt_color", "32")))
    bold = bool(s.get("prompt_bold", True))
    dim = bool(s.get("prompt_dim", False))
    italic = bool(s.get("prompt_italic", False))
    underline = bool(s.get("prompt_underline", False))
    strike = bool(s.get("prompt_strike", False))
    style_bits = []
    if bold: style_bits.append("bold")
    if dim: style_bits.append("dimmed")
    if italic: style_bits.append("italic")
    if underline: style_bits.append("underline")
    if strike: style_bits.append("strikethrough")
    style_bits.append(color)
    style = " ".join(style_bits)

    # símbolo do prompt (emoji ou padrão)
    symbol = (emoji + " ❯") if emoji else "❯"
    symbol_err = (emoji + " ❯") if emoji else "❯"

    # username mostrado como nome cosmético fixo
    lines = []
    lines.append("# Gerado por Kitty Fundo / NeoKit (Starship)")
    lines.append('add_newline = false')
    lines.append('')
    lines.append('format = """$time$username$hostname$directory$git_branch$git_status$cmd_duration$line_break$character"""')
    lines.append('')
    lines.append('[username]')
    lines.append(f"style_user = \"{style}\"")
    lines.append('style_root = "bold red"')
    lines.append(f'format = "[{name}]($style) "')
    lines.append('disabled = false')
    lines.append('show_always = true')
    lines.append('')
    lines.append('[hostname]')
    lines.append('ssh_only = false')
    lines.append(f'format = "[@$hostname]({color}) "')
    lines.append('disabled = false')
    lines.append('')
    lines.append('[directory]')
    lines.append(f'style = "bold {color}"')
    lines.append('format = "[$path]($style) "')
    lines.append('truncation_length = 3')
    lines.append('')
    lines.append('[character]')
    lines.append(f'success_symbol = "[{symbol}](bold {color})"')
    lines.append(f'error_symbol = "[{symbol_err}](bold red)"')
    lines.append('')
    lines.append('[git_branch]')
    lines.append('format = "[$symbol$branch]($style) "')
    lines.append('style = "bold yellow"')
    lines.append('')
    lines.append('[git_status]')
    lines.append('format = "([$all_status$ahead_behind]($style)) "')
    lines.append('style = "bold yellow"')
    lines.append('')
    lines.append('[cmd_duration]')
    lines.append('min_time = 800')
    lines.append('format = "[⏱ $duration]($style) "')
    lines.append('style = "dimmed white"')
    lines.append('')
    lines.append('[time]')
    lines.append('disabled = false')
    lines.append('format = "[$time]($style) "')
    lines.append('style = "dimmed white"')
    lines.append('time_format = "%H:%M:%S"')
    lines.append('')
    return "\n".join(lines) + "\n"


def apply_starship_config(settings: dict) -> dict:
    cfg_dir = Path.home() / '.config'
    cfg_dir.mkdir(parents=True, exist_ok=True)
    target = cfg_dir / 'starship.toml'
    backup = cfg_dir / 'starship.toml.bak.neokit'
    # backup only once/original
    try:
        if target.exists() and not backup.exists():
            backup.write_text(target.read_text(encoding='utf-8', errors='ignore'), encoding='utf-8')
    except Exception:
        pass
    content = render_starship_toml(settings)
    target.write_text(content, encoding='utf-8')
    _debug_log('apply_starship_config', path=str(target), ok=True)
    return {"ok": True, "path": str(target), "backup": str(backup) if backup.exists() else None}


def render_terminal_block(settings: dict) -> str:
    s = {**default_terminal_settings(), **(settings or {})}
    lines: list[str] = [TERM_BLOCK_START, "# Gerado por Kitty Fundo / NeoKit - edite pela GUI (bloco modular)"]
    lines.append('[[ $- == *i* ]] || return 0 2>/dev/null || true')

    # prompt
    ps1_spec, _preview = build_ps1(s)
    use_starship = bool(s.get("use_starship"))
    if use_starship:
        lines.append('if command -v starship >/dev/null 2>&1; then')
        lines.append('  eval "$(starship init bash)"')
        lines.append('else')
        # fallback to simple
        fallback_name = _sanitize_name(str(s.get("prompt_name", ""))) or "\\u"
        fallback_emoji = re.sub(r'[`$\\\"\';\n\r\t]', '', str(s.get("prompt_emoji", "")) or "")
        lines.append(f"  PS1='{fallback_emoji + ' ' if fallback_emoji else ''}\\[\\e[1;32m\\]{fallback_name}@\\h\\[\\e[0m\\]:\\[\\e[1;34m\\]\\w\\[\\e[0m\\]\\$ '")
        lines.append('fi')
    elif ps1_spec.startswith("__DYNAMIC__|") or ps1_spec.startswith("__DYNAMIC_PRESET__|") or ps1_spec.startswith("__DYNAMIC_POWERLINE__|"):
        kind, base, show_git, show_exit, two_line, _show_time = ps1_spec.split("|", 5)
        lines.append('__kf_prompt() {')
        lines.append('  local e=$?; local g=""; local st="";')
        if show_git == "1":
            lines.append('  if command -v __git_ps1 >/dev/null 2>&1; then g=$(__git_ps1 " (%s)" 2>/dev/null); fi')
            lines.append('  if [ -z "$g" ] && command -v git >/dev/null 2>&1; then local b=$(git branch --show-current 2>/dev/null); [ -n "$b" ] && g=" ($b)"; fi')
        if show_exit == "1":
            lines.append('  if [ $e -eq 0 ]; then st=" \\[\\e[1;32m\\]✔\\[\\e[0m\\]"; else st=" \\[\\e[1;31m\\]✘$e\\[\\e[0m\\]"; fi')
        if kind == "__DYNAMIC_POWERLINE__":
            # powerline com segmento git/status embutido
            lines.append('  local gitseg=""; local endseg="";')
            lines.append('  if [ -n "$g" ]; then gitseg="\\[\\e[0;36;43m\\]\\[\\e[30m\\]${g# } \\[\\e[0;33m\\]\\[\\e[0m\\]"; else gitseg=""; fi')
            lines.append('  if [ $e -eq 0 ]; then endseg=" \\[\\e[1;32m\\]✔\\[\\e[0m\\] "; else endseg=" \\[\\e[1;31m\\]✘$e\\[\\e[0m\\] "; fi')
            lines.append(f'  PS1="{base}${{gitseg}}${{endseg}}"')
        elif kind == "__DYNAMIC_PRESET__":
            # preserva layout do preset; injeta git/exit antes do final
            nl = "\\n" if two_line == "1" else ""
            base_clean = base
            lines.append(f'  PS1="{base_clean}\\[\\e[0;33m\\]${{g}}\\[\\e[0m\\]${{st}} "')
        else:
            nl = "\\n" if two_line == "1" else ""
            lines.append(f'  PS1="{base}\\[\\e[0;33m\\]${{g}}\\[\\e[0m\\]${{st}}{nl}\\$ "')
        lines.append('}')
        lines.append('PROMPT_COMMAND=__kf_prompt')
    else:
        lines.append(f"PS1='{ps1_spec}'")

    # welcome
    welcome = str(s.get("welcome", "neokit"))
    # welcome is handled by hook (neokit) mostly; add extras only when not neokit
    if welcome == "fastfetch":
        lines.append('if command -v fastfetch >/dev/null 2>&1; then fastfetch; fi')
    elif welcome == "fortune":
        lines.append('if command -v fortune >/dev/null 2>&1; then if command -v cowsay >/dev/null 2>&1; then fortune | cowsay; else fortune; fi; fi')
    elif welcome == "simple":
        lines.append('echo "Olá, ${USER:-user}! Terminal pronto. $(date +%H:%M)"')

    # sudo emoji/wrapper
    msg_color = _color(str(s.get("msg_color", "36")))
    msg_bold = "1;" if bool(s.get("msg_bold", True)) else ""
    C = f"\\033[{msg_bold}{msg_color}m"
    R = "\\033[0m"
    if bool(s.get("sudo_emoji")):
        icon = re.sub(r'[`$\\\"\';\n\r\t]', '', str(s.get("sudo_emoji_icon", "⚠️") or "⚠️"))[:8]
        lines.append(f"function sudo() {{ printf '{C}{icon}  sudo: executando com privilégios...{R}\\n' >&2; command sudo \"$@\"; local r=$?; if [ $r -ne 0 ]; then printf '\\033[1;31m❌ sudo: erro (%s){R}\\n' \"$r\" >&2; fi; return $r; }}")

    # package manager emoji
    if bool(s.get("pkg_emoji")):
        icon = re.sub(r'[`$\\\"\';\n\r\t]', '', str(s.get("pkg_emoji_icon", "📦") or "📦"))[:8]
        for mgr in ["pacman", "yay", "paru", "apt", "dnf", "zypper", "brew"]:
            lines.append(f"function {mgr}() {{ printf '{C}{icon}  {mgr}:{R} %s\\n' \"$*\" >&2; command {mgr} \"$@\"; local r=$?; if [ $r -eq 0 ]; then printf '{C}{icon}  {mgr}: concluído ✅{R}\\n' >&2; else printf '\\033[1;31m❌ {mgr}: erro (%s){R}\\n' \"$r\" >&2; fi; return $r; }}")

    # git emoji
    if bool(s.get("git_emoji")):
        icon = re.sub(r'[`$\\\"\';\n\r\t]', '', str(s.get("git_emoji_icon", "🌿") or "🌿"))[:8]
        lines.append(f"function git() {{ printf '{C}{icon}  git:{R} %s\\n' \"$*\" >&2; command git \"$@\"; local r=$?; if [ $r -eq 0 ]; then printf '{C}{icon}  git: ok ✅{R}\\n' >&2; else printf '\\033[1;31m❌ git: erro (%s){R}\\n' \"$r\" >&2; fi; return $r; }}")

    # docker emoji
    if bool(s.get("docker_emoji")):
        icon = re.sub(r'[`$\\\"\';\n\r\t]', '', str(s.get("docker_emoji_icon", "🐳") or "🐳"))[:8]
        lines.append(f"function docker() {{ printf '{C}{icon}  docker:{R} %s\\n' \"$*\" >&2; command docker \"$@\"; local r=$?; if [ $r -eq 0 ]; then printf '{C}{icon}  docker: ok ✅{R}\\n' >&2; else printf '\\033[1;31m❌ docker: erro (%s){R}\\n' \"$r\" >&2; fi; return $r; }}")

    # ssh emoji
    if bool(s.get("ssh_emoji")):
        icon = re.sub(r'[`$\\\"\';\n\r\t]', '', str(s.get("ssh_emoji_icon", "🌐") or "🌐"))[:8]
        lines.append(f"function ssh() {{ printf '{C}{icon}  ssh:{R} %s\\n' \"$*\" >&2; command ssh \"$@\"; }}")

    # npm/yarn/pnpm emoji
    if bool(s.get("npm_emoji")):
        icon = re.sub(r'[`$\\\"\';\n\r\t]', '', str(s.get("npm_emoji_icon", "📜") or "📜"))[:8]
        for mgr in ["npm","pnpm","yarn","bun"]:
            lines.append(f"function {mgr}() {{ printf '{C}{icon}  {mgr}:{R} %s\\n' \"$*\" >&2; command {mgr} \"$@\"; local r=$?; if [ $r -eq 0 ]; then printf '{C}{icon}  {mgr}: ok ✅{R}\\n' >&2; else printf '\\033[1;31m❌ {mgr}: erro (%s){R}\\n' \"$r\" >&2; fi; return $r; }}")

    # python/pip emoji
    if bool(s.get("python_emoji")):
        icon = re.sub(r'[`$\\\"\';\n\r\t]', '', str(s.get("python_emoji_icon", "🐍") or "🐍"))[:8]
        for mgr in ["python","python3","pip","pip3"]:
            lines.append(f"function {mgr}() {{ printf '{C}{icon}  {mgr}:{R} %s\\n' \"$*\" >&2; command {mgr} \"$@\"; local r=$?; if [ $r -eq 0 ]; then printf '{C}{icon}  {mgr}: ok ✅{R}\\n' >&2; else printf '\\033[1;31m❌ {mgr}: erro (%s){R}\\n' \"$r\" >&2; fi; return $r; }}")

    # command not found
    if bool(s.get("cmd_not_found_fun")):
        lines.append('command_not_found_handle() { echo "🤔 comando não encontrado: $1" >&2; echo "   dica: tente: which $1  |  pacman -Ss $1  |  yay -Ss $1" >&2; return 127; }')

    # aliases
    if bool(s.get("aliases_pack")):
        lines += [
            "alias ll='ls -lah --color=auto'",
            "alias la='ls -A --color=auto'",
            "alias l='ls -CF --color=auto'",
            "alias ..='cd ..'",
            "alias ...='cd ../..'",
            "alias cls='clear'",
            "alias grep='grep --color=auto'",
            "alias ip='ip -color=auto'",
        ]
    if bool(s.get("git_aliases")):
        lines += [
            "alias gs='git status'",
            "alias ga='git add'",
            "alias gc='git commit'",
            "alias gp='git push'",
            "alias gl='git log --oneline --graph --decorate -20'",
            "alias gd='git diff'",
        ]
    if bool(s.get("extract_alias")):
        lines.append("""extract() { if [ -f "$1" ]; then case "$1" in *.tar.bz2) tar xjf "$1" ;; *.tar.gz) tar xzf "$1" ;; *.tar.xz) tar xJf "$1" ;; *.bz2) bunzip2 "$1" ;; *.rar) unrar x "$1" ;; *.gz) gunzip "$1" ;; *.tar) tar xf "$1" ;; *.tbz2) tar xjf "$1" ;; *.tgz) tar xzf "$1" ;; *.zip) unzip "$1" ;; *.Z) uncompress "$1" ;; *.7z) 7z x "$1" ;; *) echo "'$1' não suportado" ;; esac; else echo "'$1' não é arquivo"; fi }""")

    # history
    if bool(s.get("history_pack")):
        lines += [
            "export HISTSIZE=10000",
            "export HISTFILESIZE=20000",
            "export HISTCONTROL=ignoreboth:erasedups",
            "shopt -s histappend",
            "shopt -s checkwinsize",
        ]
    if bool(s.get("completion_pack")):
        lines += [
            "if ! shopt -oq posix; then",
            "  if [ -f /usr/share/bash-completion/bash_completion ]; then . /usr/share/bash-completion/bash_completion;",
            "  elif [ -f /etc/bash_completion ]; then . /etc/bash_completion; fi",
            "fi",
        ]
    if bool(s.get("safety_confirm")):
        lines += [
            "alias rm='rm -i'",
            "alias cp='cp -i'",
            "alias mv='mv -i'",
        ]

    # atalho: abrir GUI do Kitty Fundo (usa launcher estável quando existir)
    gui_target = str(APP_PATH)
    try:
        from .paths import current_root
        gui_target = str(current_root() / "kitty_fundo_app.py")
    except Exception:
        pass
    lines += [
        f"kitty_fundo() {{ python3 {gui_target} \"$@\" >/tmp/kitty_fundo_gui.log 2>&1 & disown; }}",
        "alias kitty-fundo='kitty_fundo'",
        "alias kfundo='kitty_fundo'",
    ]

    lines.append(TERM_BLOCK_END)
    return "\n".join(lines) + "\n"


def build_prompt_block(preset: PromptPreset, *, use_starship: bool = False, custom_name: str = "") -> str:
    # compat: old API used by existing GUI
    settings = default_terminal_settings()
    settings["prompt_preset"] = preset.id
    settings["prompt_name"] = custom_name
    settings["use_starship"] = bool(use_starship)
    return render_terminal_block(settings)


def _remove_block(content: str, start: str, end: str) -> tuple[str, int]:
    pattern = re.compile(r"\n?" + re.escape(start) + r".*?" + re.escape(end) + r"\n?", re.S)
    return pattern.subn("\n", content)


def apply_terminal_settings(rc_path: Path, settings: dict) -> dict:
    rc_path = Path(os.path.expanduser(str(rc_path)))
    rc_path.parent.mkdir(parents=True, exist_ok=True)
    content = rc_path.read_text(encoding="utf-8", errors="ignore") if rc_path.exists() else ""
    # remove old blocks
    content, n1 = _remove_block(content, TERM_BLOCK_START, TERM_BLOCK_END)
    content, n2 = _remove_block(content, BLOCK_START, BLOCK_END)
    block = render_terminal_block(settings)
    new_content = content.rstrip() + "\n\n" + block
    rc_path.write_text(new_content, encoding="utf-8")
    res = {"ok": True, "path": str(rc_path), "action": "replaced" if (n1 or n2) else "appended", "removed_old_blocks": n1 + n2}
    # se starship ativo, aplica também config do starship (nome/emoji/cor)
    try:
        s = {**default_terminal_settings(), **(settings or {})}
        if bool(s.get("use_starship")):
            res["starship_config"] = apply_starship_config(s)
    except Exception as e:
        res["starship_config_error"] = str(e)
    try:
        _debug_log('apply_terminal_settings', path=res.get('path'), action=res.get('action'), removed_old_blocks=res.get('removed_old_blocks'), use_starship=bool((settings or {}).get('use_starship')))
    except Exception:
        pass
    return res


def apply_prompt_block(rc_path: Path, preset: PromptPreset, *, use_starship: bool = False, custom_name: str = "") -> dict:
    settings = default_terminal_settings()
    settings["prompt_preset"] = preset.id
    settings["prompt_name"] = custom_name
    settings["use_starship"] = bool(use_starship)
    return apply_terminal_settings(rc_path, settings)


def remove_prompt_block(rc_path: Path) -> dict:
    rc_path = Path(os.path.expanduser(str(rc_path)))
    if not rc_path.exists():
        return {"ok": True, "path": str(rc_path), "action": "missing"}
    content = rc_path.read_text(encoding="utf-8", errors="ignore")
    content, n1 = _remove_block(content, TERM_BLOCK_START, TERM_BLOCK_END)
    content, n2 = _remove_block(content, BLOCK_START, BLOCK_END)
    if n1 or n2:
        rc_path.write_text(content, encoding="utf-8")
        return {"ok": True, "path": str(rc_path), "action": "removed", "removed": n1 + n2}
    return {"ok": True, "path": str(rc_path), "action": "not_found"}


# -------- hook --------

def build_hook_block(*, run_neokit: bool = True, run_apply: bool = True) -> str:
    launcher = _launcher()
    lines = [HOOK_START]
    lines.append('case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac')
    lines.append(f'if [ -n "$KITTY_PID" ] && [ -x "{launcher}" ]; then')
    if run_apply and run_neokit:
        # 1 processo so: register + apply em fork + neokit (startup pula
        # o neokit sem tty; o gate de interatividade esta no bloco gerado)
        lines.append(f'    [[ $- == *i* ]] && "{launcher}" startup 2>/dev/null || "{launcher}" register --quiet >/dev/null 2>&1')
    else:
        lines.append(f'    "{launcher}" register --quiet >/dev/null 2>&1')
        if run_apply:
            lines.append(f'    ("{launcher}" apply --quiet --no-notify >/dev/null 2>&1 &)')
        if run_neokit:
            lines.append(f'    [[ $- == *i* ]] && "{launcher}" neokit 2>/dev/null')
    lines.append('fi')
    return "\n".join(lines) + "\n"


def apply_hook_block(rc_path: Path, *, run_neokit: bool = True, run_apply: bool = True) -> dict:
    rc_path = Path(os.path.expanduser(str(rc_path)))
    rc_path.parent.mkdir(parents=True, exist_ok=True)
    content = rc_path.read_text(encoding="utf-8", errors="ignore") if rc_path.exists() else ""
    block = build_hook_block(run_neokit=run_neokit, run_apply=run_apply)
    patterns = [
        re.compile(r"# Kitty Fundo \(python\) \+ NeoKit\n.*?^fi\s*\n?", re.S | re.M),
        re.compile(r"# Kitty Fundo \(python\)\n.*?^fi\s*\n?", re.S | re.M),
    ]
    replaced = 0
    for pat in patterns:
        content, n = pat.subn('', content)
        replaced += n
    # limpa linhas em branco excessivas deixadas pela remoção
    content = re.sub(r'\n{3,}', '\n\n', content)
    content = content.rstrip() + "\n\n" + block
    action = "replaced" if replaced else "appended"
    rc_path.write_text(content, encoding="utf-8")
    return {"ok": True, "path": str(rc_path), "action": action, "run_neokit": run_neokit, "run_apply": run_apply, "removed_hooks": replaced}


def detect_hook_state(rc_path: Path) -> dict:
    rc_path = Path(os.path.expanduser(str(rc_path)))
    if not rc_path.exists():
        return {"exists": False, "has_hook": False, "run_neokit": False}
    content = rc_path.read_text(encoding="utf-8", errors="ignore")
    has = (HOOK_START in content) or (HOOK_START_OLD in content)
    run_neokit = "neokit" in content and has
    return {"exists": True, "has_hook": has, "run_neokit": run_neokit}


# -------- commands / fun catalog --------

@dataclass
class FunCommand:
    id: str
    name: str
    desc: str
    check: str
    run: str
    install: str
    category: str


def fun_commands() -> list[FunCommand]:
    pac = "sudo pacman -S --needed"
    return [
        FunCommand("neokit", "NeoKit (fetch)", "Nosso fetch: foto + infos do sistema.", "neokit", "neokit", "(já integrado)", "info"),
        FunCommand("fastfetch", "fastfetch", "Fetch rápido (alternativa moderna).", "fastfetch", "fastfetch", f"{pac} fastfetch", "info"),
        FunCommand("hyfetch", "hyfetch", "Neofetch/fastfetch com cores pride.", "hyfetch", "hyfetch", f"{pac} hyfetch", "info"),
        FunCommand("cpufetch", "cpufetch", "Info detalhada da CPU em ASCII.", "cpufetch", "cpufetch", f"{pac} cpufetch", "info"),
        FunCommand("onefetch", "onefetch", "Resumo bonito de um repo git.", "onefetch", "onefetch", f"{pac} onefetch", "info"),
        FunCommand("btop", "btop", "Monitor de sistema bonito (CPU/RAM/rede).", "btop", "btop", f"{pac} btop", "monitor"),
        FunCommand("htop", "htop", "Monitor de processos.", "htop", "htop", f"{pac} htop", "monitor"),
        FunCommand("cmatrix", "cmatrix", "Chuva estilo Matrix no terminal.", "cmatrix", "cmatrix -ab", f"{pac} cmatrix", "fun"),
        FunCommand("cowsay", "cowsay", "Vaquinha falando (combine com fortune).", "cowsay", "fortune | cowsay 2>/dev/null || echo 'Instale fortune-mod + cowsay' | cowsay", f"{pac} cowsay fortune-mod", "fun"),
        FunCommand("fortune", "fortune", "Frase aleatória (bom com cowsay).", "fortune", "fortune", f"{pac} fortune-mod", "fun"),
        FunCommand("lolcat", "lolcat", "Coloriza saída em arco-íris.", "lolcat", "neokit --logo | lolcat", f"{pac} lolcat", "fun"),
        FunCommand("figlet", "figlet", "Texto grande em ASCII.", "figlet", "figlet NeoKit", f"{pac} figlet", "fun"),
        FunCommand("toilet", "toilet", "Texto grande colorido em ASCII.", "toilet", "toilet --gay NeoKit", f"{pac} toilet", "fun"),
        FunCommand("sl", "sl", "Trem passando (clássico).", "sl", "sl", f"{pac} sl", "fun"),
        FunCommand("asciiquarium", "asciiquarium", "Aquário em ASCII.", "asciiquarium", "asciiquarium", f"{pac} asciiquarium", "fun"),
        FunCommand("cbonsai", "cbonsai (AUR)", "Bonsai animado no terminal.", "cbonsai", "cbonsai -l", "yay -S cbonsai  # AUR", "fun"),
        FunCommand("pipes", "pipes.sh (AUR)", "Pipes coloridos animados.", "pipes.sh", "pipes.sh", "yay -S pipes.sh  # AUR", "fun"),
        FunCommand("nyancat", "nyancat", "Nyan cat animado.", "nyancat", "nyancat", f"{pac} nyancat", "fun"),
        FunCommand("tty-clock", "tty-clock", "Relógio grande no terminal.", "tty-clock", "tty-clock -sc", f"{pac} tty-clock", "fun"),
        FunCommand("nsnake", "nsnake (AUR)", "Jogo da cobrinha (terminal).", "nsnake", "nsnake", "yay -S nsnake  # AUR", "game"),
        FunCommand("bastet", "bastet (AUR)", "Tetris 'bastardo' no terminal.", "bastet", "bastet", "yay -S bastet  # AUR", "game"),
        FunCommand("ninvaders", "ninvaders (AUR)", "Space Invaders no terminal.", "ninvaders", "ninvaders", "yay -S ninvaders  # AUR", "game"),
        FunCommand("moon-buggy", "moon-buggy (AUR)", "Jogo do buggy na lua (terminal).", "moon-buggy", "moon-buggy", "yay -S moon-buggy  # AUR", "game"),
        FunCommand("2048", "2048 (AUR/gnome)", "2048 no terminal (ou gnome-2048).", "2048", "bash -lc 'command -v 2048 >/dev/null && 2048 || echo \"Instale: yay -S 2048-cli (AUR) ou sudo pacman -S gnome-2048\"; read -p \"Enter...\"'", "yay -S 2048-cli  # AUR", "game"),
        FunCommand("nethack", "nethack", "Roguelike clássico.", "nethack", "nethack", f"{pac} nethack", "game"),
        FunCommand("crawl", "crawl (Dungeon Crawl)", "Roguelike no terminal (ncurses).", "crawl", "crawl", f"{pac} crawl-ncurses", "game"),
        FunCommand("doomretro", "DOOM (doomretro)", "DOOM source port (precisa WAD).", "doomretro", "doomretro", f"{pac} doomretro", "game"),
        FunCommand("chocolate-doom", "DOOM (chocolate-doom)", "DOOM clássico (precisa WAD).", "chocolate-doom", "chocolate-doom", f"{pac} chocolate-doom", "game"),
    ]


def is_installed(cmd: FunCommand) -> bool:
    if cmd.check == "neokit":
        return Path(os.path.expanduser("~/.local/bin/neokit")).exists() or shutil.which("neokit") is not None
    return shutil.which(cmd.check) is not None


def command_statuses() -> list[dict]:
    out = []
    for c in fun_commands():
        out.append({
            "id": c.id, "name": c.name, "desc": c.desc, "run": c.run,
            "install": c.install, "category": c.category,
            "installed": is_installed(c), "check": c.check,
        })
    return out
