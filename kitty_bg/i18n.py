from __future__ import annotations

# Idiomas suportados: (código, nome nativo, bandeira)
LANGS: list[tuple[str, str, str]] = [
    ("en", "English", "🇺🇸"),
    ("pt", "Português", "🇧🇷"),
    ("es", "Español", "🇪🇸"),
    ("fr", "Français", "🇫🇷"),
    ("ja", "日本語", "🇯🇵"),
    ("ru", "Русский", "🇷🇺"),
]

DEFAULT_LANGUAGE = "en"

# Catálogo: a chave é o texto-fonte (em português, como estava no código original).
# en é obrigatório; outros idiomas caem para en e depois para a chave original.
CATALOG: dict[str, dict[str, str]] = {
    "en": {
        "Fundo aleatório por janela do Kitty (sem interferir nas outras).": "Random wallpaper per Kitty window (without touching the others).",
        "Configuração": "Settings",
        "Terminais": "Terminals",
        "NeoKit": "NeoKit",
        "Terminal": "Terminal",
        "Atalhos": "Shortcuts",
        "Pasta das fotos:": "Photos folder:",
        "Selecione a pasta com imagens...": "Select the folder with images...",
        "Escolher": "Browse",
        "Escurecimento:": "Darkness:",
        "Modo de exibição do fundo:": "Background display mode:",
        "Esticar (pode distorcer)": "Stretch (may distort)",
        "Ajustar (mantém proporção)": "Fit (keeps aspect ratio)",
        "Centralizar": "Center",
        "Ladrilho": "Tile",
        "Original (sem escalar)": "Original (no scaling)",
        "Quadro do WebP animado ao usar como fundo estático:": "Animated WebP frame when used as static background:",
        "Primeiro quadro": "First frame",
        "Quadro do meio": "Middle frame",
        "Último quadro": "Last frame",
        "Reproduzir WebP animado…": "Play animated WebP…",
        "Prévia: selecione uma pasta": "Preview: select a folder",
        "Nova prévia": "New preview",
        "Trocar fundo desta janela": "Change this window's background",
        "Salvar": "Save",
        "Diagnóstico": "Diagnostics",
        "Instalar/atualizar hook (auto)": "Install/update hook (auto)",
        "Aplicar remote control": "Apply remote control",
        "Rotação automática (global)": "Automatic rotation (global)",
        "Ativar troca automática": "Enable automatic change",
        "Intervalo:": "Interval:",
        "Aplicar rotação": "Apply rotation",
        "Parar rotação": "Stop rotation",
        "Status rotação": "Rotation status",
        "Janelas detectadas (registry local). Use os botões para trocar fundo por terminal.": "Detected windows (local registry). Use the buttons to change a terminal's background.",
        "Slot": "Slot",
        "Window ID": "Window ID",
        "PID": "PID",
        "Status": "Status",
        "Última imagem": "Last image",
        "Atualizado": "Updated",
        "Atualizar lista": "Refresh list",
        "Trocar fundo do selecionado": "Change selected background",
        "Trocar fundo de TODOS": "Change ALL backgrounds",
        "Abrir terminal de teste": "Open test terminal",
        "Dica: abra novas janelas do kitty após instalar o hook; cada uma será registrada automaticamente (slot 1..N).": "Tip: open new kitty windows after installing the hook; each is registered automatically (slot 1..N).",
        "NeoKit: foto + informações do sistema (substitui neofetch). Ajuste a foto/tamanho/efeito e veja o preview.": "NeoKit: photo + system info (replaces neofetch). Adjust photo/size/effect and see the preview.",
        "Vazio = usar pasta principal do Kitty Fundo": "Empty = use Kitty Fundo main folder",
        "Escolher pasta…": "Choose folder…",
        "Pasta/fonte": "Folder/source",
        "Saída (PNG)": "Output (PNG)",
        "Tamanho": "Size",
        "Backend": "Backend",
        "Escurecer/Clarear": "Darken/Lighten",
        "Aplicar NeoKit agora": "Apply NeoKit now",
        "Salvar config NeoKit": "Save NeoKit config",
        "Usar pasta principal": "Use main folder",
        "Prévia NeoKit": "NeoKit preview",
        "Idioma": "Language",
        "Pronto.": "Ready.",
        "Pronto para aplicar.": "Ready to apply.",
    },
    "pt": {},
    "es": {
        "Fundo aleatório por janela do Kitty (sem interferir nas outras).": "Fondo aleatorio por ventana de Kitty (sin afectar las demás).",
        "Configuración": "Configuración",
        "Terminais": "Terminales",
        "Atalhos": "Atajos",
        "Pasta das fotos:": "Carpeta de fotos:",
        "Escolher": "Elegir",
        "Escurecimento:": "Oscurecimiento:",
        "Salvar": "Guardar",
        "Diagnóstico": "Diagnóstico",
        "Idioma": "Idioma",
        "Pronto.": "Listo.",
        "Nova prévia": "Nueva vista previa",
        "Terminal": "Terminal",
        "Status": "Estado",
        "Tamanho": "Tamaño",
        "Backend": "Backend",
    },
    "fr": {
        "Fundo aleatório por janela do Kitty (sem interferir nas outras).": "Fond d'écran aléatoire par fenêtre Kitty (sans toucher les autres).",
        "Configuração": "Configuration",
        "Terminais": "Terminaux",
        "Atalhos": "Raccourcis",
        "Pasta das fotos:": "Dossier des photos :",
        "Escolher": "Choisir",
        "Escurecimento:": "Assombrissement :",
        "Salvar": "Enregistrer",
        "Diagnóstico": "Diagnostic",
        "Idioma": "Langue",
        "Pronto.": "Prêt.",
        "Nova prévia": "Nouvel aperçu",
        "Terminal": "Terminal",
        "Status": "Statut",
        "Tamanho": "Taille",
        "Backend": "Backend",
    },
    "ja": {
        "Fundo aleatório por janela do Kitty (sem interferir nas outras).": "Kitty のウィンドウごとにランダムな壁紙（他に影響なし）。",
        "Configuração": "設定",
        "Terminais": "ターミナル",
        "Atalhos": "ショートカット",
        "Pasta das fotos:": "写真フォルダ:",
        "Escolher": "選択",
        "Escurecimento:": "暗さ:",
        "Salvar": "保存",
        "Diagnóstico": "診断",
        "Idioma": "言語",
        "Pronto.": "準備完了。",
        "Nova prévia": "新しいプレビュー",
        "Terminal": "ターミナル",
        "Status": "状態",
        "Tamanho": "サイズ",
        "Backend": "バックエンド",
    },
    "ru": {
        "Fundo aleatório por janela do Kitty (sem interferir nas outras).": "Случайные обои для каждого окна Kitty (не затрагивая другие).",
        "Configuração": "Настройки",
        "Terminais": "Терминалы",
        "Atalhos": "Горячие клавиши",
        "Pasta das fotos:": "Папка с фото:",
        "Escolher": "Выбрать",
        "Escurecimento:": "Затемнение:",
        "Salvar": "Сохранить",
        "Diagnóstico": "Диагностика",
        "Idioma": "Язык",
        "Pronto.": "Готово.",
        "Nova prévia": "Новый предпросмотр",
        "Terminal": "Терминал",
        "Status": "Статус",
        "Tamanho": "Размер",
        "Backend": "Бэкенд",
    },
}

_LANG_CODES = {code for code, _name, _flag in LANGS}
_current = DEFAULT_LANGUAGE


def normalize_language(code: str | None) -> str:
    c = str(code or "").strip().lower()
    if c in _LANG_CODES:
        return c
    # aceita variantes tipo pt_BR, es-MX
    base = c.split("_")[0].split("-")[0]
    return base if base in _LANG_CODES else DEFAULT_LANGUAGE


def set_language(code: str | None) -> str:
    global _current
    _current = normalize_language(code)
    return _current


def get_language() -> str:
    return _current


def tr(text: str) -> str:
    """Traduz pelo catálogo: idioma atual -> inglês -> texto original."""
    if not text:
        return text
    cur = CATALOG.get(_current, {})
    if text in cur:
        return cur[text]
    # português é o idioma-fonte: se faltar tradução, mantém o original
    if _current == "pt":
        return text
    en = CATALOG.get("en", {})
    if text in en:
        return en[text]
    return text
