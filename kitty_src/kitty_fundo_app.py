#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import random
import subprocess
import shutil
import sys
import time
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QProcess, QThread, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QIcon, QPixmap, QPainter, QBrush, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSystemTrayIcon,
    QMenu,
    QVBoxLayout,
    QWidget,
    QLineEdit,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QTextEdit,
    QPlainTextEdit,
    QScrollArea,
    QSplitter,
)

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kitty_bg.config import (  # noqa: E402
    Config, load_config, save_config, config_summary, ensure_dirs,
    generate_keybinds_conf, ensure_keybinds_include, default_keybinds,
)
from kitty_bg.picker import list_images, make_background, cleanup_old_backgrounds, darken_image, pick_random_image  # noqa: E402
from kitty_bg.kitty_ctl import (  # noqa: E402
    apply_background_current_window, ensure_kitty_remote_control, inside_kitty, kitty_env,
)
from kitty_bg.manager import (  # noqa: E402
    apply_neofetch,
    list_registered_windows, register_current_window, apply_to_selector, list_kitty_pids,
)
from kitty_bg.diagnostics import collect_diagnostics, log, log_event  # noqa: E402
from kitty_bg import i18n  # noqa: E402

# tradução global (padrão: inglês; muda na GUI)
t = i18n.tr
from kitty_bg.terminal_tweaks import (
    prompt_presets, build_prompt_block, apply_prompt_block, remove_prompt_block,
    fun_commands, command_statuses, is_installed, apply_hook_block, detect_hook_state,
    default_terminal_settings, render_terminal_block, apply_terminal_settings,
    EMOJI_CHOICES, WELCOME_CHOICES, COLOR_CHOICES,
)  # noqa: E402


DARK_QSS = """
QWidget { background: #141414; color: #f2f2f2; font-size: 13px; }
QLineEdit, QTextEdit, QTableWidget {
    background: #1f1f1f; border: 1px solid #333; border-radius: 6px; padding: 6px;
    selection-background-color: #3b82f6;
}
QPushButton {
    background: #232323; border: 1px solid #3a3a3a; border-radius: 8px; padding: 8px 14px;
}
QPushButton:hover { background: #2d2d2d; }
QPushButton#primary { background: #2563eb; border: 1px solid #2563eb; color: white; font-weight: 600; }
QPushButton#primary:hover { background: #1d4ed8; }
QSlider::groove:horizontal { height: 6px; background: #333; border-radius: 3px; }
QSlider::handle:horizontal { background: #3b82f6; width: 16px; margin: -5px 0; border-radius: 8px; }
QLabel#title { font-size: 22px; font-weight: 700; color: #ffffff; }
QLabel#muted { color: #a0a0a0; }
QFrame#preview { background: #0f0f0f; border: 1px solid #2f2f2f; border-radius: 10px; }
QMenu { background: #1b1b1b; border: 1px solid #333; }
QMenu::item:selected { background: #2d2d2d; }
QTabWidget::pane { border: 1px solid #2a2a2a; border-radius: 8px; }
QTabBar::tab { background: #1d1d1d; padding: 8px 14px; border-top-left-radius: 6px; border-top-right-radius: 6px; }
QTabBar::tab:selected { background: #2a2a2a; }
QHeaderView::section { background: #1f1f1f; border: 1px solid #333; padding: 4px; }
"""


def make_icon() -> QIcon:
    # usa ícone PNG do projeto (raiz) quando existir (multi-size)
    icon = QIcon()
    loaded = False
    for name, size in (("icone.png", 512), ("icone_256.png", 256), ("icone_128.png", 128), ("icone_64.png", 64)):
        p = ROOT / name
        if p.exists():
            pix = QPixmap(str(p))
            if not pix.isNull():
                if pix.width() != size:
                    pix = pix.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                icon.addPixmap(pix)
                loaded = True
    if loaded:
        return icon
    # fallback desenhado
    pix = QPixmap(128, 128)
    pix.fill(QColor("#141414"))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QBrush(QColor("#3b82f6")))
    p.setPen(QPen(QColor("#93c5fd"), 3))
    p.drawRoundedRect(20, 28, 88, 72, 14, 14)
    p.setPen(QPen(QColor("#ffffff"), 4))
    p.drawLine(40, 80, 60, 60)
    p.drawLine(60, 60, 76, 72)
    p.drawLine(76, 72, 92, 52)
    p.end()
    return QIcon(pix)


class _DebugKitWorker(QThread):
    finished_with = pyqtSignal(str, str, str)

    def run(self):
        msg, out, out2 = "", "", ""
        try:
            r = subprocess.run(['python3', str(ROOT / 'debug_kit.py')], capture_output=True, text=True, timeout=180)
            out = (r.stdout or '') + ('\n' + r.stderr if r.stderr else '')
            r2 = subprocess.run(['python3', str(ROOT / 'debug_apply_visual.py')], capture_output=True, text=True, timeout=180)
            out2 = (r2.stdout or '') + ('\n' + r2.stderr if r2.stderr else '')
            def _load(p):
                try:
                    return json.loads(Path(p).read_text()) if Path(p).exists() else {}
                except Exception:
                    return {}
            summary = _load('/tmp/kitty_debug/summary.json')
            vis = _load('/tmp/kitty_debug/apply_visual_report.json')
            msg = (f"Debug: {summary.get('ok',0)}/{summary.get('total',0)} ok, falhas={summary.get('fail',0)}. "
                   f"Temas visuais PTY: {vis.get('ok',0)}/{vis.get('total',0)} ok, falhas={vis.get('fail',0)}. "
                   "Reports: /tmp/kitty_debug/")
        except Exception as e:
            msg = f"Debug erro: {e}"
        self.finished_with.emit(msg, out, out2)


def _fit_minimum(w: int, h: int, screen_w: int, screen_h: int) -> tuple[int, int]:
    return (max(1, min(w, max(240, screen_w - 24))), max(1, min(h, max(200, screen_h - 24))))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kitty Fundo")
        scr = QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr else None
        mw, mh = _fit_minimum(760, 620, avail.width() if avail else 1024, avail.height() if avail else 768)
        self.setMinimumSize(mw, mh)
        self.resize(mw, mh)
        self._icon = make_icon()
        self.setWindowIcon(self._icon)
        self.cfg = load_config()
        # idioma: config salva -> padrão (inglês)
        i18n.set_language(getattr(self.cfg, "language", None) or i18n.DEFAULT_LANGUAGE)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header = QHBoxLayout()
        logo = QLabel()
        logo_pix = self._icon.pixmap(48, 48)
        if not logo_pix.isNull():
            logo.setPixmap(logo_pix)
            logo.setFixedSize(52, 52)
        header.addWidget(logo)
        title = QLabel("Kitty Fundo")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch()

        # seletor de idioma com bandeiras
        lang_label = QLabel(t("Idioma") + ":")
        header.addWidget(lang_label)
        self.lang_combo = QComboBox()
        self.lang_combo.setToolTip(t("Idioma"))
        for code, name, flag in i18n.LANGS:
            self.lang_combo.addItem(f"{flag} {name}", code)
        idx = self.lang_combo.findData(i18n.get_language())
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)
        header.addWidget(self.lang_combo)
        layout.addLayout(header)
        subtitle = QLabel(t("Fundo aleatório por janela do Kitty (sem interferir nas outras)."))
        subtitle.setObjectName("muted")
        layout.addWidget(subtitle)

        self.tabs = QTabWidget()
        self.tabs.currentChanged.connect(self._on_tab_changed)
        layout.addWidget(self.tabs)

        self._build_config_tab()
        self._build_windows_tab()
        self._build_neofetch_tab()
        self._build_terminal_tab()
        self._build_shortcuts_tab()

        self.status = QLabel(t("Pronto."))
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self._setup_tray()
        QTimer.singleShot(0, self.refresh_info)
        QTimer.singleShot(100, self.show_cached_preview)
        QTimer.singleShot(200, self.refresh_windows)
        QTimer.singleShot(300, self.refresh_rotation_status)
        QTimer.singleShot(400, self.show_cached_neofetch_preview)

    # ---------------- config tab ----------------
    def _build_config_tab(self):
        tab = QWidget()
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(0,0,0,0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)
        content = QWidget()
        scroll.setWidget(content)
        v = QVBoxLayout(content)
        v.setSpacing(10)
        v.setContentsMargins(10,10,10,10)

        v.addWidget(QLabel(t("Pasta das fotos:")))
        row = QHBoxLayout()
        self.folder_input = QLineEdit(self.cfg.pasta)
        self.folder_input.setPlaceholderText(t("Selecione a pasta com imagens..."))
        row.addWidget(self.folder_input)
        btn_browse = QPushButton(t("Escolher"))
        btn_browse.clicked.connect(self.browse_folder)
        row.addWidget(btn_browse)
        v.addLayout(row)

        v.addWidget(QLabel(t("Escurecimento:")))
        row2 = QHBoxLayout()
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setMinimum(0)
        self.slider.setMaximum(95)
        self.slider.setValue(int(self.cfg.escurecer))
        self.slider.valueChanged.connect(self.on_darkness_changed)
        row2.addWidget(self.slider)
        self.dark_label = QLabel(f"{self.cfg.escurecer}%")
        self.dark_label.setFixedWidth(48)
        row2.addWidget(self.dark_label)
        v.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel(t("Modo de exibição do fundo:")))
        self.bg_layout_combo = QComboBox()
        self._bg_layout_options = [
            ("scaled", t("Esticar (pode distorcer)")),
            ("cscaled", t("Ajustar (mantém proporção)")),
            ("centered", t("Centralizar")),
            ("tiled", t("Ladrilho")),
            ("clamped", t("Original (sem escalar)")),
        ]
        for key, label in self._bg_layout_options:
            self.bg_layout_combo.addItem(label, key)
        cur = str(getattr(self.cfg, 'background_layout', 'scaled') or 'scaled')
        idx = max(0, self.bg_layout_combo.findData(cur))
        self.bg_layout_combo.setCurrentIndex(idx)
        row3.addWidget(self.bg_layout_combo)
        row3.addStretch()
        v.addLayout(row3)

        webp_row = QHBoxLayout()
        webp_row.addWidget(QLabel(t("Quadro do WebP animado ao usar como fundo estático:")))
        self.webp_frame_combo = QComboBox()
        self.webp_frame_combo.addItem(t("Primeiro quadro"), "first")
        self.webp_frame_combo.addItem(t("Quadro do meio"), "middle")
        self.webp_frame_combo.addItem(t("Último quadro"), "last")
        webp_idx = max(0, self.webp_frame_combo.findData(getattr(self.cfg, "webp_frame", "first")))
        self.webp_frame_combo.setCurrentIndex(webp_idx)
        webp_row.addWidget(self.webp_frame_combo)
        self.btn_webp_play = QPushButton(t("Reproduzir WebP animado…"))
        self.btn_webp_play.clicked.connect(self.play_animated_webp)
        webp_row.addWidget(self.btn_webp_play)
        v.addLayout(webp_row)
        webp_hint = QLabel("O fundo de wallpaper continua estático. Para ver a animação, use o botão: ela abre uma janela Kitty separada e requer Kitty 0.45+ (decodificador builtin).")
        webp_hint.setObjectName("muted")
        webp_hint.setWordWrap(True)
        v.addWidget(webp_hint)

        self.preview = QLabel(t("Prévia: selecione uma pasta"))
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(180)
        self.preview.setMaximumHeight(320)
        self.preview.setFrameShape(QFrame.Shape.StyledPanel)
        self.preview.setObjectName("preview")
        v.addWidget(self.preview)

        info_row = QHBoxLayout()
        self.info_label = QLabel("")
        self.info_label.setObjectName("muted")
        info_row.addWidget(self.info_label)
        info_row.addStretch()
        v.addLayout(info_row)

        btn_row = QHBoxLayout()
        for text, fn in [
            (t("Nova prévia"), self.update_preview),
            (t("Trocar fundo desta janela"), self.apply_now),
        ]:
            b = QPushButton(text); b.clicked.connect(fn); btn_row.addWidget(b)
        self.btn_save = QPushButton(t("Salvar"))
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self.save)
        btn_row.addWidget(self.btn_save)
        v.addLayout(btn_row)

        btn_row2 = QHBoxLayout()
        for text, fn in [
            (t("Diagnóstico"), self.show_diagnostics),
            (t("Instalar/atualizar hook (auto)"), self.install_hook),
            (t("Aplicar remote control"), self.apply_remote_control),
        ]:
            b = QPushButton(text); b.clicked.connect(fn); btn_row2.addWidget(b)
        v.addLayout(btn_row2)

        # --- rotação automática global ---
        rot_box = QFrame()
        rot_box.setFrameShape(QFrame.Shape.StyledPanel)
        rot_v = QVBoxLayout(rot_box)
        rot_v.addWidget(QLabel(t("Rotação automática (global)")))
        rot_row = QHBoxLayout()
        self.rotate_enabled = QCheckBox(t("Ativar troca automática"))
        self.rotate_enabled.setChecked(bool(self.cfg.auto_rotate_enabled))
        rot_row.addWidget(self.rotate_enabled)
        rot_row.addWidget(QLabel(t("Intervalo:")))
        self.rotate_minutes = QComboBox()
        for m in [1, 5, 10, 15, 20, 30, 60]:
            self.rotate_minutes.addItem(f"{m} min", m)
        idx = max(0, self.rotate_minutes.findData(int(self.cfg.auto_rotate_minutes)))
        self.rotate_minutes.setCurrentIndex(idx)
        rot_row.addWidget(self.rotate_minutes)
        self.rotate_status_label = QLabel("")
        self.rotate_status_label.setObjectName("muted")
        rot_row.addWidget(self.rotate_status_label)
        rot_row.addStretch()
        rot_v.addLayout(rot_row)
        rot_btns = QHBoxLayout()
        for text, fn in [
            (t("Aplicar rotação"), self.apply_rotation),
            (t("Parar rotação"), self.disable_rotation),
            (t("Status rotação"), self.refresh_rotation_status),
        ]:
            b = QPushButton(text); b.clicked.connect(fn); rot_btns.addWidget(b)
        rot_v.addLayout(rot_btns)
        v.addWidget(rot_box)

        v.addStretch()
        self.tabs.addTab(tab, t("Configuração"))

    # ---------------- windows tab ----------------
    def _build_windows_tab(self):
        tab = QWidget()
        v = QVBoxLayout(tab)
        v.addWidget(QLabel(t("Janelas detectadas (registry local). Use os botões para trocar fundo por terminal.")))

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([t("Slot"), t("Window ID"), t("PID"), t("Status"), t("Última imagem"), t("Atualizado")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        v.addWidget(self.table)

        row = QHBoxLayout()
        for text, fn in [
            (t("Atualizar lista"), self.refresh_windows),
            (t("Trocar fundo do selecionado"), self.apply_selected_slot),
            (t("Trocar fundo de TODOS"), self.apply_all),
            (t("Abrir terminal de teste"), self.open_test_terminal),
        ]:
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        v.addLayout(row)

        hint = QLabel(t("Dica: abra novas janelas do kitty após instalar o hook; cada uma será registrada automaticamente (slot 1..N)."))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        v.addWidget(hint)
        self.tabs.addTab(tab, t("Terminais"))

    # ---------------- neofetch tab ----------------
    def _build_neofetch_tab(self):
        tab = QWidget()
        v = QVBoxLayout(tab)
        v.addWidget(QLabel(t("NeoKit: foto + informações do sistema (substitui neofetch). Ajuste a foto/tamanho/efeito e veja o preview.")))
        form = QGridLayout()
        self.nf_source = QLineEdit(self.cfg.neofetch_source)
        self.nf_source.setPlaceholderText(t("Vazio = usar pasta principal do Kitty Fundo"))
        btn_src = QPushButton(t("Escolher pasta…"))
        btn_src.clicked.connect(self.browse_neofetch_source)
        self.nf_output = QLineEdit(self.cfg.neofetch_output or "/tmp/neofetch_bg.png")
        self.nf_size = QLineEdit(self.cfg.neofetch_size or "250px")
        self.nf_backend = QLineEdit(self.cfg.neofetch_backend or "kitty")
        self.nf_darken = QSlider(Qt.Orientation.Horizontal)
        self.nf_darken.setMinimum(-100); self.nf_darken.setMaximum(100)
        self.nf_darken.setValue(int(getattr(self.cfg, 'neofetch_darken', 30)))
        self.nf_darken.valueChanged.connect(lambda v: self.nf_darken_label.setText(f"{v} (negativo=clarear, positivo=escurecer)"))
        self.nf_darken_label = QLabel(f"{int(getattr(self.cfg,'neofetch_darken',30))} (negativo=clarear, positivo=escurecer)")
        row_d = QHBoxLayout(); row_d.addWidget(self.nf_darken); row_d.addWidget(self.nf_darken_label)
        form.addWidget(QLabel("Pasta/fonte"), 0, 0)
        form.addWidget(self.nf_source, 0, 1)
        form.addWidget(btn_src, 0, 2)
        form.addWidget(QLabel("Saída (PNG)"), 1, 0)
        form.addWidget(self.nf_output, 1, 1, 1, 2)
        form.addWidget(QLabel("Tamanho"), 2, 0)
        form.addWidget(self.nf_size, 2, 1)
        form.addWidget(QLabel("ex: 250px / 300px"), 2, 2)
        form.addWidget(QLabel("Backend"), 3, 0)
        form.addWidget(self.nf_backend, 3, 1)
        form.addWidget(QLabel("kitty / iterm2 / chafa / off"), 3, 2)
        form.addWidget(QLabel("Escurecer/Clarear"), 4, 0)
        form.addLayout(row_d, 4, 1, 1, 2)
        v.addLayout(form)

        actions = QHBoxLayout()
        for text, fn in [
            (t("Nova prévia"), self.update_neofetch_preview),
            (t("Aplicar NeoKit agora"), self.apply_neofetch_now),
            (t("Salvar config NeoKit"), self.save_neofetch_config),
            (t("Usar pasta principal"), lambda: (self.nf_source.setText(""), self.update_neofetch_preview())),
        ]:
            b = QPushButton(text); b.clicked.connect(fn); actions.addWidget(b)
        v.addLayout(actions)

        self.nf_preview = QLabel(t("Prévia NeoKit"))
        self.nf_preview.setMinimumHeight(220)
        self.nf_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.nf_preview.setFrameShape(QFrame.Shape.StyledPanel)
        self.nf_preview.setObjectName("preview")
        v.addWidget(self.nf_preview)

        self.nf_info = QLabel("")
        self.nf_info.setObjectName("muted")
        self.nf_info.setWordWrap(True)
        v.addWidget(self.nf_info)
        self.tabs.addTab(tab, t("NeoKit"))

    def browse_neofetch_source(self):
        path = QFileDialog.getExistingDirectory(self, "Escolher pasta de fotos (NeoKit)", os.path.expanduser("~"))
        if path:
            self.nf_source.setText(path)
            self.update_neofetch_preview()

    def _apply_neofetch_ui_to_cfg(self, cfg: Config) -> Config:
        cfg.neofetch_source = self.nf_source.text().strip()
        cfg.neofetch_output = self.nf_output.text().strip() or "/tmp/neofetch_bg.png"
        cfg.neofetch_size = self.nf_size.text().strip() or "250px"
        cfg.neofetch_backend = self.nf_backend.text().strip() or "kitty"
        cfg.neofetch_darken = int(self.nf_darken.value())
        return cfg

    def _run_bg(self, fn, on_done, *, poll_ms: int = 100):
        import threading
        box: dict = {}
        def target():
            try:
                box['ok'] = fn()
            except Exception as e:
                box['err'] = e
        t = threading.Thread(target=target, daemon=True)
        t.start()
        def poll():
            if t.is_alive():
                QTimer.singleShot(poll_ms, poll)
                return
            if 'err' in box:
                on_done(None, box['err'])
            else:
                on_done(box.get('ok'), None)
        QTimer.singleShot(poll_ms, poll)

    def _resolve_neofetch_source_for_preview(self, cfg: Config) -> Path | None:
        src = (self.nf_source.text().strip() or cfg.neofetch_source or "").strip()
        if src:
            p = Path(os.path.expanduser(src))
            if p.is_dir():
                imgs = list_images(str(p), cfg.extensoes)
                return random.choice(imgs) if imgs else None
            if p.is_file():
                return p
            return None
        # fallback: pasta principal
        if cfg.pasta and os.path.isdir(cfg.pasta):
            imgs = list_images(cfg.pasta, cfg.extensoes)
            return random.choice(imgs) if imgs else None
        return None

    def update_neofetch_preview(self):
        try:
            cfg = self._apply_neofetch_ui_to_cfg(self.current_config())
            darken = int(self.nf_darken.value())
            src_text = (self.nf_source.text().strip() or cfg.neofetch_source or "").strip()
            main_pasta = cfg.pasta
            extensoes = cfg.extensoes
            out = Path(f"/tmp/neofetch_preview_gui_{os.getpid()}_{time.time_ns()}.png")
            self.nf_preview.setText("Gerando prévia...")
            self.status.setText("Gerando prévia NeoKit...")
            print(f"[kitty_fundo/neokit_gui] preview start darken={darken} src={src_text!r}")

            def work():
                src = None
                if src_text:
                    p = Path(os.path.expanduser(src_text))
                    if p.is_dir():
                        imgs = list_images(str(p), extensoes)
                        src = random.choice(imgs) if imgs else None
                    elif p.is_file():
                        src = p
                if src is None and main_pasta and os.path.isdir(main_pasta):
                    imgs = list_images(main_pasta, extensoes)
                    src = random.choice(imgs) if imgs else None
                if src is None:
                    return {"ok": False, "error": "sem fonte"}
                out.parent.mkdir(parents=True, exist_ok=True)
                img_path, method = darken_image(src, out, darken)
                return {"ok": True, "src": str(src), "name": src.name, "path": str(img_path), "method": method, "darken": darken, "output": cfg.neofetch_output}

            def done(result, err):
                if err:
                    self.nf_preview.setText(f"Erro na prévia: {err}")
                    self.nf_info.setText(str(err))
                    self.status.setText(f"Erro prévia NeoKit: {err}")
                    print(f"[kitty_fundo/neokit_gui] preview error: {err}")
                    return
                if not result or not result.get("ok"):
                    self.nf_preview.setText("Prévia: selecione uma pasta válida (ou configure a pasta principal)")
                    self.nf_info.setText("Sem fonte de imagem para NeoKit.")
                    return
                pix = QPixmap(result["path"])
                if pix.isNull():
                    self.nf_preview.setText("Falha ao carregar prévia")
                    return
                scaled = pix.scaled(self.nf_preview.size().width() - 20, max(120, self.nf_preview.size().height() - 20), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                self.nf_preview.setPixmap(scaled)
                self.nf_info.setText(f"Fonte: {result['name']} | darken={result['darken']} | método={result['method']} | saída={result['output']}")
                self.status.setText(f"Prévia neofetch: {result['name']}")
                print(f"[kitty_fundo/neofetch_gui] preview done source={result['src']} darken={result['darken']} method={result['method']}")

            self._run_bg(work, done)
        except Exception as e:
            self.nf_preview.setText(f"Erro na prévia: {e}")
            self.nf_info.setText(str(e))
            print(f"[kitty_fundo/neokit_gui] preview error: {e}")

    def save_neofetch_config(self):
        try:
            self.cfg = self._apply_neofetch_ui_to_cfg(self.current_config())
            path = save_config(self.cfg)
            log_event("neofetch_config_save", path=str(path), neofetch=self.cfg.neofetch_source)
            self.status.setText(f"Config neofetch salva: {path}")
            print(f"[kitty_fundo/neofetch_gui] save ok path={path}")
        except Exception as e:
            log_event("neofetch_config_save_error", error=str(e))
            self.status.setText(f"Erro ao salvar neofetch: {e}")
            print(f"[kitty_fundo/neofetch_gui] save error: {e}")
            QMessageBox.critical(self, "Erro neofetch", str(e))

    def apply_neofetch_now(self):
        try:
            self.cfg = self._apply_neofetch_ui_to_cfg(self.current_config())
            save_config(self.cfg)
            src = (self.cfg.neofetch_source or "").strip() or None
            darken = int(self.cfg.neofetch_darken)
            print(f"[kitty_fundo/neofetch_gui] apply start source={src!r} darken={darken} output={self.cfg.neofetch_output}")
            self.status.setText("Aplicando neofetch...")
            self.nf_info.setText("Aplicando...")

            def work():
                return apply_neofetch(source=src, darken=darken)

            def done(r, err):
                if err:
                    log_event("neofetch_apply_gui_exception", error=str(err))
                    print(f"[kitty_fundo/neofetch_gui] exception: {err}")
                    self.status.setText(f"Erro neofetch: {err}")
                    QMessageBox.critical(self, "Erro neofetch", str(err))
                    return
                print(f"[kitty_fundo/neofetch_gui] apply result={r}")
                if r and r.get("ok"):
                    pix = QPixmap(r["output"])
                    if not pix.isNull():
                        scaled = pix.scaled(self.nf_preview.size().width() - 20, max(120, self.nf_preview.size().height() - 20), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                        self.nf_preview.setPixmap(scaled)
                    self.nf_info.setText(f"Fonte: {r.get('source_name')} | darken={r.get('darken')} | método={r.get('method')} | saída={r.get('output')}")
                    self.status.setText(f"Neofetch aplicado: {r.get('source_name')} -> {r.get('output')} (darken={r.get('darken')})")
                    log_event("neofetch_apply_gui", ok=True, source=r.get("source_name"), output=r.get("output"))
                else:
                    msg = str((r or {}).get("error") or "erro desconhecido")
                    self.status.setText(f"Falha neofetch: {msg}")
                    self.nf_info.setText(msg)
                    log_event("neofetch_apply_gui", ok=False, error=msg)
                    QMessageBox.warning(self, "Neofetch", msg)

            self._run_bg(work, done)
        except Exception as e:
            log_event("neofetch_apply_gui_exception", error=str(e))
            print(f"[kitty_fundo/neofetch_gui] exception: {e}")
            self.status.setText(f"Erro neofetch: {e}")
            QMessageBox.critical(self, "Erro neofetch", str(e))

    # ---------------- terminal tab ----------------
    def _build_terminal_tab(self):
        tab = QWidget()
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        outer.addWidget(splitter)

        # esquerda: controles (scroll)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumWidth(520)
        content = QWidget()
        scroll.setWidget(content)
        v = QVBoxLayout(content)
        v.setContentsMargins(10,10,10,10)
        v.setSpacing(12)

        # direita: preview + terminal real
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(10,10,10,10)
        right_layout.setSpacing(8)
        self.right_tabs = QTabWidget()

        preview_page = QWidget(); pv_layout = QVBoxLayout(preview_page); pv_layout.setContentsMargins(0,0,0,0)
        pv_layout.addWidget(QLabel("Preview (simulação) — atualiza ao mudar opções"))
        self.term_preview = QTextEdit(); self.term_preview.setReadOnly(True); self.term_preview.setMinimumWidth(360)
        self.term_preview.setStyleSheet("background:#0f1115; color:#d8dee9; border:1px solid #333; border-radius:8px; font-family: monospace; font-size: 12px;")
        self.term_preview.setPlainText("Clique em 'Atualizar preview'.")
        pv_layout.addWidget(self.term_preview, 1)
        self.right_tabs.addTab(preview_page, "Preview")

        real_page = QWidget(); rt_layout = QVBoxLayout(real_page); rt_layout.setContentsMargins(0,0,0,0); rt_layout.setSpacing(6)
        rt_layout.addWidget(QLabel("Terminal real (bash) — teste comandos aqui (cores/efeitos renderizados)"))
        self.real_term_out = QTextEdit(); self.real_term_out.setReadOnly(True)
        self.real_term_out.setStyleSheet("background:#0b0d10; color:#d8dee9; border:1px solid #333; border-radius:8px; font-family: monospace; font-size: 12px;")
        self.real_term_out.setPlainText("Terminal real pronto. Clique em 'Iniciar bash' ou digite um comando abaixo.\n")
        rt_layout.addWidget(self.real_term_out, 1)
        inp_row = QHBoxLayout(); inp_row.setSpacing(6)
        self.real_term_input = QLineEdit(); self.real_term_input.setPlaceholderText("Digite um comando e Enter (ex: neokit, echo $PS1, alias ll)")
        self.real_term_input.returnPressed.connect(self._real_term_send)
        inp_row.addWidget(self.real_term_input, 1)
        btn_send = QPushButton("Enviar"); btn_send.clicked.connect(self._real_term_send); inp_row.addWidget(btn_send)
        rt_layout.addLayout(inp_row)
        btn_row2 = QHBoxLayout(); btn_row2.setSpacing(6)
        for text, fn in [("Iniciar bash", self._real_term_start), ("Parar", self._real_term_stop), ("Limpar", lambda: self.real_term_out.setPlainText("")), ("Rodar neokit", lambda: self._real_term_run('neokit --no-image')), ("Recarregar bashrc", lambda: self._real_term_run('source ~/.bashrc && echo bashrc-recarregado'))]:
            b = QPushButton(text); b.clicked.connect(fn); btn_row2.addWidget(b)
        btn_row2.addStretch(1); rt_layout.addLayout(btn_row2)
        self.right_tabs.addTab(real_page, "Terminal real")

        right_layout.addWidget(self.right_tabs, 1)
        self.term_apply_status = QLabel("Pronto para aplicar."); self.term_apply_status.setObjectName("muted"); self.term_apply_status.setWordWrap(True)
        right_layout.addWidget(self.term_apply_status)

        splitter.addWidget(scroll)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        title = QLabel("Terminal / NeoKit / Bash (modular)")
        title.setStyleSheet("font-size:16px; font-weight:700; color:#ffffff;")
        v.addWidget(title)
        hint = QLabel("Configure por blocos: prompt, nome, emoji, comandos, aliases e boas-vindas. O preview atualiza embaixo; 'Aplicar' grava no bashrc.")
        hint.setObjectName("muted"); hint.setWordWrap(True); v.addWidget(hint)

        self._term_settings = {**default_terminal_settings(), **(self.cfg.terminal or {})}

        # --- NeoKit visual ---
        neokit_box = self._term_box("NeoKit (foto + info)")
        nv = neokit_box.layout()
        grid = QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(8)
        self.term_size = QLineEdit(self.cfg.neofetch_size or "400px"); self.term_size.setMaximumWidth(180)
        self.term_darken = QSlider(Qt.Orientation.Horizontal); self.term_darken.setRange(-100,100)
        self.term_darken.setValue(int(getattr(self.cfg, 'neofetch_darken', 0)))
        self.term_darken_label = QLabel(str(self.term_darken.value())); self.term_darken_label.setFixedWidth(40)
        self.term_darken.valueChanged.connect(lambda v: self.term_darken_label.setText(str(v)))
        self.term_show_image = QCheckBox("Mostrar foto no NeoKit"); self.term_show_image.setChecked(True)
        self.term_logo_only = QCheckBox("Somente logo ASCII (sem foto)"); self.term_logo_only.setChecked(False)
        hook_state = detect_hook_state(Path.home() / '.bashrc')
        self.term_autorun = QCheckBox("Mostrar NeoKit ao abrir terminal (hook)"); self.term_autorun.setChecked(bool(hook_state.get('run_neokit', True)))
        grid.addWidget(QLabel("Tamanho da foto"), 0, 0); grid.addWidget(self.term_size, 0, 1)
        grid.addWidget(QLabel("Darken/Clarear"), 1, 0); grid.addWidget(self.term_darken, 1, 1); grid.addWidget(self.term_darken_label, 1, 2)
        grid.addWidget(self.term_show_image, 2, 0, 1, 3)
        grid.addWidget(self.term_logo_only, 3, 0, 1, 3)
        grid.addWidget(self.term_autorun, 4, 0, 1, 3)
        nv.addLayout(grid)
        row = QHBoxLayout(); row.setSpacing(8)
        for text, fn in [("Aplicar no preview", self.refresh_terminal_preview), ("Salvar NeoKit+hook", self.save_terminal_neokit_settings), ("Abrir terminal teste", self.open_test_terminal), ("320px", lambda: self.term_size.setText("320px")), ("400px", lambda: self.term_size.setText("400px"))]:
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1); nv.addLayout(row)
        v.addWidget(neokit_box)

        # --- Prompt & identidade ---
        prompt_box = self._term_box("Prompt (PS1) — nome, emoji, cores e estilo")
        pv = prompt_box.layout()
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8)

        self.prompt_name = QLineEdit(str(self._term_settings.get('prompt_name','')))
        self.prompt_name.setPlaceholderText("Nome cosmético (ex: cas) — não muda usuário real")
        self.prompt_name.textChanged.connect(self._on_starship_style_changed)

        self.prompt_emoji = QComboBox()
        for label, val in EMOJI_CHOICES:
            self.prompt_emoji.addItem(label, val)
        self._set_combo_by_data(self.prompt_emoji, self._term_settings.get('prompt_emoji',''))
        self.prompt_emoji.currentIndexChanged.connect(self._on_starship_style_changed)

        self.prompt_preset = QComboBox(); self.prompt_preset.setMinimumWidth(260)
        self._prompt_presets = prompt_presets()
        for p in self._prompt_presets:
            self.prompt_preset.addItem(p.name, p.id)
        self._set_combo_by_data(self.prompt_preset, self._term_settings.get('prompt_preset','default'))
        self.prompt_preset.currentIndexChanged.connect(self._on_preset_changed)

        self.prompt_color = QComboBox()
        for label, val in COLOR_CHOICES:
            self.prompt_color.addItem(label, val)
        self._set_combo_by_data(self.prompt_color, self._term_settings.get('prompt_color','32'))
        self.prompt_color.currentIndexChanged.connect(self._on_starship_style_changed)

        self.prompt_use_starship = QCheckBox("Usar Starship (se instalado) — DESMARQUE para usar os presets/cores/nome abaixo")
        self.prompt_use_starship.setChecked(bool(self._term_settings.get('use_starship')))
        self.prompt_use_starship.toggled.connect(self._on_starship_toggled)

        self.prompt_bold = QCheckBox("Negrito"); self.prompt_bold.setChecked(bool(self._term_settings.get('prompt_bold', True)))
        self.prompt_bold.toggled.connect(self._on_starship_style_changed)
        self.prompt_dim = QCheckBox("Dim"); self.prompt_dim.setChecked(bool(self._term_settings.get('prompt_dim', False)))
        self.prompt_dim.toggled.connect(self._on_starship_style_changed)
        self.prompt_italic = QCheckBox("Itálico"); self.prompt_italic.setChecked(bool(self._term_settings.get('prompt_italic', False)))
        self.prompt_italic.toggled.connect(self._on_starship_style_changed)
        self.prompt_underline = QCheckBox("Sublinhado"); self.prompt_underline.setChecked(bool(self._term_settings.get('prompt_underline', False)))
        self.prompt_underline.toggled.connect(self._on_starship_style_changed)
        self.prompt_strike = QCheckBox("Riscado"); self.prompt_strike.setChecked(bool(self._term_settings.get('prompt_strike', False)))
        self.prompt_strike.toggled.connect(self._on_starship_style_changed)

        g.addWidget(QLabel("Nome no prompt"), 0, 0); g.addWidget(self.prompt_name, 0, 1, 1, 3)
        g.addWidget(QLabel("Emoji"), 1, 0); g.addWidget(self.prompt_emoji, 1, 1)
        g.addWidget(QLabel("Cor principal"), 1, 2); g.addWidget(self.prompt_color, 1, 3)
        g.addWidget(QLabel("Efeito texto"), 2, 0)
        eff = QHBoxLayout(); eff.setSpacing(10)
        for w in [self.prompt_bold, self.prompt_dim, self.prompt_italic, self.prompt_underline, self.prompt_strike]:
            eff.addWidget(w)
        eff.addStretch(1)
        g.addLayout(eff, 2, 1, 1, 3)
        g.addWidget(QLabel("Preset"), 3, 0); g.addWidget(self.prompt_preset, 3, 1, 1, 2); g.addWidget(self.prompt_use_starship, 3, 3)
        pv.addLayout(g)

        toggles = QHBoxLayout(); toggles.setSpacing(12)
        self.prompt_show_git = QCheckBox("Mostrar branch git"); self.prompt_show_git.setChecked(bool(self._term_settings.get('prompt_show_git')))
        self.prompt_show_exit = QCheckBox("Mostrar ✔/✘ do comando"); self.prompt_show_exit.setChecked(bool(self._term_settings.get('prompt_show_exit')))
        self.prompt_show_time = QCheckBox("Mostrar hora"); self.prompt_show_time.setChecked(bool(self._term_settings.get('prompt_show_time')))
        self.prompt_two_line = QCheckBox("Prompt em 2 linhas"); self.prompt_two_line.setChecked(bool(self._term_settings.get('prompt_two_line')))
        for w in [self.prompt_show_git, self.prompt_show_exit, self.prompt_show_time, self.prompt_two_line]:
            w.toggled.connect(self._on_prompt_control_changed); toggles.addWidget(w)
        toggles.addStretch(1); pv.addLayout(toggles)

        self.prompt_desc = QLabel(""); self.prompt_desc.setObjectName("muted"); self.prompt_desc.setWordWrap(True); pv.addWidget(self.prompt_desc)
        self.starship_warn = QLabel("")
        self.starship_warn.setWordWrap(True)
        self.starship_warn.setStyleSheet("color:#fbbf24; background:transparent; border:none;")
        pv.addWidget(self.starship_warn)
        v.addWidget(prompt_box)

        # --- Comportamento de comandos ---
        beh_box = self._term_box("Comportamento de comandos (mensagens/emoji)")
        bv = beh_box.layout()
        bg = QGridLayout(); bg.setHorizontalSpacing(10); bg.setVerticalSpacing(8)
        self.sudo_emoji = QCheckBox("Aviso ao usar sudo (emoji/mensagem)"); self.sudo_emoji.setChecked(bool(self._term_settings.get('sudo_emoji')))
        self.sudo_emoji.toggled.connect(self._on_term_setting_changed)
        self.sudo_emoji_icon = QComboBox(); 
        for label,val in [("⚠️ aviso","⚠️"),("🔐 cadeado","🔐"),("🚨 alerta","🚨"),("🧨 bomba","🧨"),("😎 sudo","😎")]:
            self.sudo_emoji_icon.addItem(label,val)
        self._set_combo_by_data(self.sudo_emoji_icon, self._term_settings.get('sudo_emoji_icon','⚠️'))
        self.sudo_emoji_icon.currentIndexChanged.connect(self._on_term_setting_changed)

        self.pkg_emoji = QCheckBox("Emoji ao usar pacman/yay/apt/dnf (antes/depois)"); self.pkg_emoji.setChecked(bool(self._term_settings.get('pkg_emoji')))
        self.pkg_emoji.toggled.connect(self._on_term_setting_changed)
        self.pkg_emoji_icon = QComboBox()
        for label,val in [("📦 pacote","📦"),("⬇️ download","⬇️"),("🛠️ ferramenta","🛠️"),("🚀 foguete","🚀"),("🎮 game","🎮")]:
            self.pkg_emoji_icon.addItem(label,val)
        self._set_combo_by_data(self.pkg_emoji_icon, self._term_settings.get('pkg_emoji_icon','📦'))
        self.pkg_emoji_icon.currentIndexChanged.connect(self._on_term_setting_changed)

        self.cmd_not_found_fun = QCheckBox("Mensagem amigável quando comando não existe"); self.cmd_not_found_fun.setChecked(bool(self._term_settings.get('cmd_not_found_fun')))
        self.cmd_not_found_fun.toggled.connect(self._on_term_setting_changed)

        self.git_emoji = QCheckBox("Emoji no git"); self.git_emoji.setChecked(bool(self._term_settings.get('git_emoji')))
        self.git_emoji.toggled.connect(self._on_term_setting_changed)
        self.git_emoji_icon = QComboBox()
        for label,val in [("🌿 branch","🌿"),("🔧 ferramenta","🔧"),("📌 pin","📌"),("🚀 deploy","🚀"),("🐙 polvo","🐙")]:
            self.git_emoji_icon.addItem(label,val)
        self._set_combo_by_data(self.git_emoji_icon, self._term_settings.get('git_emoji_icon','🌿'))
        self.git_emoji_icon.currentIndexChanged.connect(self._on_term_setting_changed)

        self.docker_emoji = QCheckBox("Emoji no docker"); self.docker_emoji.setChecked(bool(self._term_settings.get('docker_emoji')))
        self.docker_emoji.toggled.connect(self._on_term_setting_changed)
        self.docker_emoji_icon = QComboBox()
        for label,val in [("🐳 baleia","🐳"),("📦 container","📦"),("⚙️ engrenagem","⚙️"),("🚢 navio","🚢")]:
            self.docker_emoji_icon.addItem(label,val)
        self._set_combo_by_data(self.docker_emoji_icon, self._term_settings.get('docker_emoji_icon','🐳'))
        self.docker_emoji_icon.currentIndexChanged.connect(self._on_term_setting_changed)

        self.ssh_emoji = QCheckBox("Emoji no ssh"); self.ssh_emoji.setChecked(bool(self._term_settings.get('ssh_emoji')))
        self.ssh_emoji.toggled.connect(self._on_term_setting_changed)
        self.ssh_emoji_icon = QComboBox()
        for label,val in [("🌐 rede","🌐"),("🔐 chave","🔐"),("🛰️ satélite","🛰️"),("💻 remoto","💻")]:
            self.ssh_emoji_icon.addItem(label,val)
        self._set_combo_by_data(self.ssh_emoji_icon, self._term_settings.get('ssh_emoji_icon','🌐'))
        self.ssh_emoji_icon.currentIndexChanged.connect(self._on_term_setting_changed)

        self.npm_emoji = QCheckBox("Emoji no npm/pnpm/yarn/bun"); self.npm_emoji.setChecked(bool(self._term_settings.get('npm_emoji')))
        self.npm_emoji.toggled.connect(self._on_term_setting_changed)
        self.npm_emoji_icon = QComboBox()
        for label,val in [("📜 script","📜"),("📦 pacote","📦"),("🧶 yarn","🧶"),("⚡ bun","⚡")]:
            self.npm_emoji_icon.addItem(label,val)
        self._set_combo_by_data(self.npm_emoji_icon, self._term_settings.get('npm_emoji_icon','📜'))
        self.npm_emoji_icon.currentIndexChanged.connect(self._on_term_setting_changed)

        self.python_emoji = QCheckBox("Emoji no python/pip"); self.python_emoji.setChecked(bool(self._term_settings.get('python_emoji')))
        self.python_emoji.toggled.connect(self._on_term_setting_changed)
        self.python_emoji_icon = QComboBox()
        for label,val in [("🐍 cobra","🐍"),("🧪 teste","🧪"),("📦 pip","📦"),("🚀 run","🚀")]:
            self.python_emoji_icon.addItem(label,val)
        self._set_combo_by_data(self.python_emoji_icon, self._term_settings.get('python_emoji_icon','🐍'))
        self.python_emoji_icon.currentIndexChanged.connect(self._on_term_setting_changed)

        self.msg_color = QComboBox()
        for label,val in [("ciano","36"),("verde","32"),("azul","34"),("magenta","35"),("amarelo","33"),("vermelho","31"),("branco","97")]:
            self.msg_color.addItem(label,val)
        self._set_combo_by_data(self.msg_color, self._term_settings.get('msg_color','36'))
        self.msg_color.currentIndexChanged.connect(self._on_term_setting_changed)
        self.msg_bold = QCheckBox("Mensagem em negrito (efeito)"); self.msg_bold.setChecked(bool(self._term_settings.get('msg_bold', True)))
        self.msg_bold.toggled.connect(self._on_term_setting_changed)

        bg.addWidget(self.sudo_emoji, 0, 0, 1, 2); bg.addWidget(QLabel("Ícone sudo:"), 0, 2); bg.addWidget(self.sudo_emoji_icon, 0, 3)
        bg.addWidget(self.pkg_emoji, 1, 0, 1, 2); bg.addWidget(QLabel("Ícone pacote:"), 1, 2); bg.addWidget(self.pkg_emoji_icon, 1, 3)
        bg.addWidget(self.git_emoji, 2, 0, 1, 2); bg.addWidget(QLabel("Ícone git:"), 2, 2); bg.addWidget(self.git_emoji_icon, 2, 3)
        bg.addWidget(self.docker_emoji, 3, 0, 1, 2); bg.addWidget(QLabel("Ícone docker:"), 3, 2); bg.addWidget(self.docker_emoji_icon, 3, 3)
        bg.addWidget(self.ssh_emoji, 4, 0, 1, 2); bg.addWidget(QLabel("Ícone ssh:"), 4, 2); bg.addWidget(self.ssh_emoji_icon, 4, 3)
        bg.addWidget(self.npm_emoji, 5, 0, 1, 2); bg.addWidget(QLabel("Ícone npm:"), 5, 2); bg.addWidget(self.npm_emoji_icon, 5, 3)
        bg.addWidget(self.python_emoji, 6, 0, 1, 2); bg.addWidget(QLabel("Ícone python:"), 6, 2); bg.addWidget(self.python_emoji_icon, 6, 3)
        bg.addWidget(QLabel("Cor/efeito mensagens:"), 7, 0); bg.addWidget(self.msg_color, 7, 1); bg.addWidget(self.msg_bold, 7, 2, 1, 2)
        bg.addWidget(self.cmd_not_found_fun, 8, 0, 1, 4)
        bv.addLayout(bg)
        v.addWidget(beh_box)

        # --- Extras ---
        extra_box = self._term_box("Extras úteis (aliases/funções)")
        ev = extra_box.layout()
        eg = QGridLayout(); eg.setHorizontalSpacing(10); eg.setVerticalSpacing(8)
        self.aliases_pack = QCheckBox("Aliases básicos (ll, la, .., cls, grep colorido)"); self.aliases_pack.setChecked(bool(self._term_settings.get('aliases_pack')))
        self.git_aliases = QCheckBox("Aliases git (gs, ga, gc, gp, gl, gd)"); self.git_aliases.setChecked(bool(self._term_settings.get('git_aliases')))
        self.extract_alias = QCheckBox("Função extract (descompacta .zip/.tar.gz/...)"); self.extract_alias.setChecked(bool(self._term_settings.get('extract_alias')))
        self.history_pack = QCheckBox("Histórico melhor (maior, sem duplicatas)"); self.history_pack.setChecked(bool(self._term_settings.get('history_pack')))
        self.completion_pack = QCheckBox("Bash completion (se existir)"); self.completion_pack.setChecked(bool(self._term_settings.get('completion_pack')))
        self.safety_confirm = QCheckBox("Confirmar antes de rm/cp/mv (segurança)"); self.safety_confirm.setChecked(bool(self._term_settings.get('safety_confirm')))
        extra_widgets = [self.aliases_pack, self.git_aliases, self.extract_alias, self.history_pack, self.completion_pack, self.safety_confirm]
        for i,w in enumerate(extra_widgets):
            w.toggled.connect(self._on_term_setting_changed)
            eg.addWidget(w, i//2, i%2)
        ev.addLayout(eg)
        v.addWidget(extra_box)

        # --- Boas-vindas ---
        welcome_box = self._term_box("Boas-vindas ao abrir terminal")
        wv = welcome_box.layout()
        wr = QHBoxLayout()
        wr.addWidget(QLabel("Ao abrir terminal:"))
        self.welcome_mode = QComboBox()
        for label,val in WELCOME_CHOICES:
            self.welcome_mode.addItem(label,val)
        self._set_combo_by_data(self.welcome_mode, self._term_settings.get('welcome','neokit'))
        self.welcome_mode.currentIndexChanged.connect(self._on_term_setting_changed)
        wr.addWidget(self.welcome_mode, 1)
        wr.addStretch(1)
        wv.addLayout(wr)
        wv.addWidget(QLabel("Obs: NeoKit já é controlado pelo hook; outras opções adicionam comando no bloco modular."))
        v.addWidget(welcome_box)

        # --- Ações ---
        action_box = self._term_box("Aplicar / Testar")
        av = action_box.layout()
        arow = QHBoxLayout(); arow.setSpacing(8)
        for text, fn in [
            ("✅ Aplicar tudo no ~/.bashrc", self.apply_terminal_bashrc),
            ("Aplicar no ~/.zshrc", self.apply_terminal_zshrc),
            ("Remover bloco (bashrc)", self.remove_prompt_bashrc),
            ("👁 Atualizar preview", self._on_term_setting_changed),
            ("🧪 Abrir terminal teste", self.open_test_terminal),
            ("🔎 Debug completo", self.run_debug_kit),
        ]:
            b = QPushButton(text); b.clicked.connect(fn); arow.addWidget(b)
        arow.addStretch(1); av.addLayout(arow)
        # status mostrado no painel direito
        if not hasattr(self, 'term_apply_status'):
            self.term_apply_status = QLabel("Pronto para aplicar.")
            self.term_apply_status.setObjectName("muted")
            self.term_apply_status.setWordWrap(True)
        v.addWidget(action_box)

        # --- comandos/jogos ---
        cmd_box = self._term_box("Comandos / jogos (rodar ou instalar)")
        cv = cmd_box.layout()
        self.cmd_table = QTableWidget(0, 5)
        self.cmd_table.setHorizontalHeaderLabels(["Nome", "Categoria", "Instalado", "Descrição", "Comando"])
        self.cmd_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.cmd_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.cmd_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.cmd_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.cmd_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.cmd_table.verticalHeader().setVisible(False)
        self.cmd_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.cmd_table.setAlternatingRowColors(True)
        self.cmd_table.setMinimumHeight(220)
        cv.addWidget(self.cmd_table)
        crow = QHBoxLayout(); crow.setSpacing(8)
        for text, fn in [("Atualizar lista", self.refresh_command_table), ("▶ Rodar", self.run_selected_command), ("⬇ Instalar", self.install_selected_command), ("Copiar", self.copy_selected_command)]:
            b = QPushButton(text); b.clicked.connect(fn); crow.addWidget(b)
        crow.addStretch(1); cv.addLayout(crow)
        self.cmd_info = QLabel(""); self.cmd_info.setObjectName("muted"); self.cmd_info.setWordWrap(True); cv.addWidget(self.cmd_info)
        v.addWidget(cmd_box)

        v.addStretch(1)
        self.tabs.addTab(tab, "Terminal")
        QTimer.singleShot(200, self._on_term_setting_changed)
        QTimer.singleShot(500, self.refresh_command_table)

    def _term_box(self, title: str) -> QFrame:
        box = QFrame(); box.setFrameShape(QFrame.Shape.StyledPanel)
        box.setStyleSheet("QFrame { background:#181818; border:1px solid #2e2e2e; border-radius:10px; } QLabel{border:none;background:transparent;} QCheckBox{border:none;background:transparent;}")
        lay = QVBoxLayout(box); lay.setContentsMargins(12,12,12,12); lay.setSpacing(8)
        t = QLabel(title); t.setStyleSheet("font-weight:600; color:#f2f2f2; border:none;"); lay.addWidget(t)
        return box

    def _set_combo_by_data(self, combo: QComboBox, data):
        idx = combo.findData(data)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _on_starship_toggled(self, checked: bool):
        # apenas atualiza preview/estado
        self._on_term_setting_changed()

    def _on_prompt_control_changed(self, *_):
        # controles de PS1 puro: se starship está ligado, desliga para o preset PS1 valer
        if hasattr(self, 'prompt_use_starship') and self.prompt_use_starship.isChecked():
            self.prompt_use_starship.blockSignals(True)
            self.prompt_use_starship.setChecked(False)
            self.prompt_use_starship.blockSignals(False)
            if hasattr(self, 'term_apply_status'):
                self.term_apply_status.setText("Starship desmarcado para usar preset/PS1 custom. (Se quiser Starship, marque de novo — nome/emoji/cor também serão aplicados no starship.toml.)")
        self._on_term_setting_changed()

    def _on_starship_style_changed(self, *_):
        # nome/emoji/cor/efeitos: funcionam tanto no PS1 quanto no Starship (via starship.toml)
        self._on_term_setting_changed()

    def _on_preset_changed(self, *_):
        # ao escolher preset visual, aplica defaults coerentes para o preset "funcionar" na hora
        preset_id = self.prompt_preset.currentData() or 'default'
        # desliga starship (preset PS1)
        if hasattr(self, 'prompt_use_starship') and self.prompt_use_starship.isChecked():
            self.prompt_use_starship.blockSignals(True)
            self.prompt_use_starship.setChecked(False)
            self.prompt_use_starship.blockSignals(False)
        # presets que têm layout próprio: desligar git/exit/two_line forçados para não destruir o layout
        if preset_id in ('git_status', 'powerline_git'):
            for w, val in [(self.prompt_show_git, True), (self.prompt_show_exit, True)]:
                w.blockSignals(True); w.setChecked(val); w.blockSignals(False)
        else:
            # presets visuais: por padrão sem injeção git/exit que destrói layout
            for w, val in [(self.prompt_show_git, False), (self.prompt_show_exit, False), (self.prompt_show_time, False), (self.prompt_two_line, False)]:
                w.blockSignals(True); w.setChecked(val); w.blockSignals(False)
        if hasattr(self, 'term_apply_status'):
            self.term_apply_status.setText(f"Preset '{self.prompt_preset.currentText()}' selecionado. Clique em 'Aplicar tudo no ~/.bashrc' para aplicar.")
        self._on_term_setting_changed()

    def _collect_terminal_settings(self) -> dict:
        s = {**default_terminal_settings(), **(self.cfg.terminal or {})}
        s["prompt_name"] = self.prompt_name.text().strip()
        s["prompt_emoji"] = self.prompt_emoji.currentData() or ""
        s["prompt_preset"] = self.prompt_preset.currentData() or "default"
        s["prompt_color"] = self.prompt_color.currentData() or "32"
        s["use_starship"] = bool(self.prompt_use_starship.isChecked())
        s["prompt_show_git"] = bool(self.prompt_show_git.isChecked())
        s["prompt_show_exit"] = bool(self.prompt_show_exit.isChecked())
        s["prompt_show_time"] = bool(self.prompt_show_time.isChecked())
        s["prompt_two_line"] = bool(self.prompt_two_line.isChecked())
        s["prompt_bold"] = bool(self.prompt_bold.isChecked()) if hasattr(self,'prompt_bold') else bool(s.get('prompt_bold',True))
        s["prompt_dim"] = bool(self.prompt_dim.isChecked()) if hasattr(self,'prompt_dim') else bool(s.get('prompt_dim',False))
        s["prompt_italic"] = bool(self.prompt_italic.isChecked()) if hasattr(self,'prompt_italic') else bool(s.get('prompt_italic',False))
        s["prompt_underline"] = bool(self.prompt_underline.isChecked()) if hasattr(self,'prompt_underline') else bool(s.get('prompt_underline',False))
        s["prompt_strike"] = bool(self.prompt_strike.isChecked()) if hasattr(self,'prompt_strike') else bool(s.get('prompt_strike',False))
        s["sudo_emoji"] = bool(self.sudo_emoji.isChecked())
        s["sudo_emoji_icon"] = self.sudo_emoji_icon.currentData() or "⚠️"
        s["pkg_emoji"] = bool(self.pkg_emoji.isChecked())
        s["pkg_emoji_icon"] = self.pkg_emoji_icon.currentData() or "📦"
        s["cmd_not_found_fun"] = bool(self.cmd_not_found_fun.isChecked())
        s["git_emoji"] = bool(getattr(self,'git_emoji',None) and self.git_emoji.isChecked())
        s["git_emoji_icon"] = self.git_emoji_icon.currentData() or "🌿" if hasattr(self,'git_emoji_icon') else s.get("git_emoji_icon","🌿")
        s["docker_emoji"] = bool(getattr(self,'docker_emoji',None) and self.docker_emoji.isChecked())
        s["docker_emoji_icon"] = self.docker_emoji_icon.currentData() or "🐳" if hasattr(self,'docker_emoji_icon') else s.get("docker_emoji_icon","🐳")
        s["ssh_emoji"] = bool(getattr(self,'ssh_emoji',None) and self.ssh_emoji.isChecked())
        s["ssh_emoji_icon"] = self.ssh_emoji_icon.currentData() or "🌐" if hasattr(self,'ssh_emoji_icon') else s.get("ssh_emoji_icon","🌐")
        s["npm_emoji"] = bool(getattr(self,'npm_emoji',None) and self.npm_emoji.isChecked())
        s["npm_emoji_icon"] = self.npm_emoji_icon.currentData() or "📜" if hasattr(self,'npm_emoji_icon') else s.get("npm_emoji_icon","📜")
        s["python_emoji"] = bool(getattr(self,'python_emoji',None) and self.python_emoji.isChecked())
        s["python_emoji_icon"] = self.python_emoji_icon.currentData() or "🐍" if hasattr(self,'python_emoji_icon') else s.get("python_emoji_icon","🐍")
        s["msg_color"] = self.msg_color.currentData() or "36" if hasattr(self,'msg_color') else s.get("msg_color","36")
        s["msg_bold"] = bool(self.msg_bold.isChecked()) if hasattr(self,'msg_bold') else bool(s.get("msg_bold",True))
        s["aliases_pack"] = bool(self.aliases_pack.isChecked())
        s["git_aliases"] = bool(self.git_aliases.isChecked())
        s["extract_alias"] = bool(self.extract_alias.isChecked())
        s["history_pack"] = bool(self.history_pack.isChecked())
        s["completion_pack"] = bool(self.completion_pack.isChecked())
        s["safety_confirm"] = bool(self.safety_confirm.isChecked())
        s["welcome"] = self.welcome_mode.currentData() or "neokit"
        return s

    # ---------------- shortcuts tab ----------------
    def _build_shortcuts_tab(self):
        tab = QWidget()
        v = QVBoxLayout(tab)
        v.addWidget(QLabel(t("Atalhos (keybinds do Kitty). Formato: uma linha por atalho:  tecla = alvo")))
        v.addWidget(QLabel(t("alvo: all (todos), current (janela atual), ou número do slot (1,2,3...)")))
        self.keybinds_edit = QTextEdit()
        self.keybinds_edit.setPlainText(self._keybinds_to_text(self.cfg.keybinds or default_keybinds()))
        v.addWidget(self.keybinds_edit)

        row = QHBoxLayout()
        for text, fn in [
            (t("Restaurar padrão"), self.reset_keybinds),
            (t("Salvar e gerar keybinds"), self.save_keybinds),
        ]:
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        v.addLayout(row)

        self.keybinds_info = QLabel(t("Arquivo: ~/.config/kitty/kitty_fundo_keybinds.conf (incluído no kitty.conf)"))
        self.keybinds_info.setObjectName("muted")
        self.keybinds_info.setWordWrap(True)
        v.addWidget(self.keybinds_info)
        self.tabs.addTab(tab, t("Atalhos"))

    def _on_term_setting_changed(self, *_):
        try:
            s = self._collect_terminal_settings()
            self._term_settings = s
            # desc
            preset = self._selected_prompt_preset()
            self.prompt_desc.setText(preset.desc)
            if hasattr(self, 'starship_warn'):
                if s.get('use_starship'):
                    self.starship_warn.setText("⚠ Starship ATIVO: o Starship controla o formato do prompt. Mas seu nome/emoji/cor/efeitos SERÃO aplicados no ~/.config/starship.toml ao clicar Aplicar. (Preset/✔/git/2-linhas do PS1 só valem com Starship desligado.)")
                else:
                    self.starship_warn.setText("✅ Starship desligado: preset/cor/nome/emoji/efeitos do PS1 vão valer no bash.")
            block = render_terminal_block(s)
            # preview visual + bloco
            from kitty_bg.terminal_tweaks import build_ps1
            _spec, preview = build_ps1(s)
            name = s.get('prompt_name') or os.environ.get('USER','user')
            emoji = s.get('prompt_emoji','')
            demo = []
            demo.append("=== PREVIEW (simulação) ===")
            if s.get('use_starship'):
                demo.append("[STARSHIP ATIVO] Prompt será gerado pelo Starship + seu starship.toml personalizado.")
                fx = ("bold " if s.get('prompt_bold',True) else "") + ("dim " if s.get('prompt_dim') else "") + ("italic " if s.get('prompt_italic') else "") + ("underline " if s.get('prompt_underline') else "") + ("strike" if s.get('prompt_strike') else "")
                demo.append(f"  nome: {name} | emoji: {emoji or '(nenhum)'} | cor: {s.get('prompt_color')} | efeitos: {fx.strip() or '(nenhum)'}")
                demo.append("")
                demo.append("Preview aproximado (Starship):")
                demo.append(f"{emoji+' ' if emoji else ''}{name} @host ~/projeto 🌿main ⏱ 1s")
                demo.append(f"{emoji+' ' if emoji else ''}❯ ")
                demo.append("")
                demo.append("Preview do preset PS1 (se Starship fosse desligado):")
            demo.append(preview)
            demo.append("")
            if s.get('sudo_emoji'):
                demo.append(f"$ sudo pacman -S algo")
                demo.append(f"{s.get('sudo_emoji_icon','⚠️')}  sudo: executando com privilégios...")
            if s.get('pkg_emoji'):
                demo.append(f"{s.get('pkg_emoji_icon','📦')}  pacman: -S algo")
                demo.append(f"{s.get('pkg_emoji_icon','📦')}  pacman: concluído ✅")
            if s.get('git_emoji'):
                demo.append(f"$ git status")
                demo.append(f"{s.get('git_emoji_icon','🌿')}  git: status")
            if s.get('docker_emoji'):
                demo.append(f"$ docker ps")
                demo.append(f"{s.get('docker_emoji_icon','🐳')}  docker: ps")
            if s.get('ssh_emoji'):
                demo.append(f"$ ssh user@servidor")
                demo.append(f"{s.get('ssh_emoji_icon','🌐')}  ssh: user@servidor")
            if s.get('npm_emoji'):
                demo.append(f"$ npm install")
                demo.append(f"{s.get('npm_emoji_icon','📜')}  npm: install")
            if s.get('python_emoji'):
                demo.append(f"$ python script.py")
                demo.append(f"{s.get('python_emoji_icon','🐍')}  python: script.py")
            if s.get('cmd_not_found_fun'):
                demo.append("$ comando_que_nao_existe")
                demo.append("🤔 comando não encontrado: comando_que_nao_existe")
            if s.get('aliases_pack'):
                demo.append("(aliases ativos: ll la .. cls grep colorido)")
            if s.get('git_aliases'):
                demo.append("(aliases git: gs ga gc gp gl gd)")

            # preview colorido (renderiza escapes PS1 como cores reais)
            # (a variavel real e `preview`, vinda de build_ps1 acima)
            rendered_prompt = self._ps1_escapes_to_ansi(preview)
            # tenta também extrair PS1 real do bloco
            ps1_line = ''
            for _ln in block.splitlines():
                _s = _ln.strip()
                if _s.startswith("PS1="):
                    ps1_line = _s[4:].strip()
                    if (ps1_line.startswith("'") and ps1_line.endswith("'")) or (ps1_line.startswith('"') and ps1_line.endswith('"')):
                        ps1_line = ps1_line[1:-1]
                    break
            # para presets dinâmicos (PROMPT_COMMAND) o PS1 tem placeholders ${g}/${st}; preferir preview textual renderizado
            if '${g}' in ps1_line or '${st}' in ps1_line or '${gitseg}' in ps1_line or '${endseg}' in ps1_line:
                rendered_ps1 = rendered_prompt
            else:
                rendered_ps1 = self._ps1_escapes_to_ansi(ps1_line) if ps1_line else rendered_prompt

            import html as _html
            parts = []
            parts.append('<div style="font-family:monospace;font-size:12px;color:#d8dee9;background:#0f1115;">')
            parts.append('<div style="color:#8be9fd;font-weight:700;margin-bottom:6px;">=== PREVIEW (simulação visual) ===</div>')
            if s.get('use_starship'):
                parts.append('<div style="color:#ffcc66;font-weight:700;margin-bottom:6px;">⚠ STARSHIP ATIVO: o preset PS1 visual NÃO será usado. O Starship controla o prompt. Nome/emoji/cor/efeitos vão para ~/.config/starship.toml. Para usar o preset Cyberpunk/Matrix/etc, DESMARQUE "Usar Starship".</div>')
            else:
                parts.append(f'<div style="color:#7ee787;margin-bottom:4px;">Modo PS1 ativo — preset: <b>{_html.escape(str(s.get("prompt_preset")))}</b> (esse layout será aplicado no bashrc).</div>')
            parts.append('<div style="color:#888;margin-bottom:4px;">Assim o prompt deve aparecer (cores/efeitos):</div>')
            parts.append(f'<div style="margin:8px 0;padding:8px;background:#11141a;border:1px solid #333;border-radius:6px;">{self._ansi_to_html_fragment(rendered_ps1)}</div>')
            parts.append('<div style="color:#888;margin:8px 0 4px 0;">Simulação comandos/avisos:</div>')
            parts.append('<pre style="margin:0;white-space:pre-wrap;color:#d8dee9;">' + _html.escape(chr(10).join(demo)) + '</pre>')
            parts.append('<div style="color:#8be9fd;font-weight:700;margin:10px 0 6px 0;">=== BLOCO QUE SERÁ SALVO NO BASHRC ===</div>')
            parts.append('<pre style="margin:0;white-space:pre-wrap;color:#9aa4b2;font-size:11px;">' + _html.escape(block) + '</pre>')
            parts.append('</div>')
            self.term_preview.setHtml(''.join(parts))
            self.term_apply_status.setText("Preview atualizado. Clique em 'Aplicar tudo no ~/.bashrc' para salvar.")
        except Exception as e:
            self.term_apply_status.setText(f"Erro no preview: {e}")

    def _on_prompt_preset_changed(self):
        i = self.prompt_preset.currentIndex()
        if i < 0 or not hasattr(self, '_prompt_presets'):
            return
        p = self._prompt_presets[i]
        self.prompt_desc.setText(p.desc)
        sample = build_prompt_block(p, use_starship=self.prompt_use_starship.isChecked(), custom_name=self.prompt_name.text().strip())
        self.prompt_ps1_preview.setPlainText(f"Preview: {p.preview}\n\n{sample}")

    def _selected_prompt_preset(self):
        i = self.prompt_preset.currentIndex()
        return self._prompt_presets[max(0, i)]

    def apply_terminal_bashrc(self):
        try:
            s = self._collect_terminal_settings()
            self._term_settings = s
            self.cfg.terminal = s
            save_config(self.cfg)
            res = apply_terminal_settings(Path.home() / '.bashrc', s)
            # também aplica hook conforme toggle NeoKit
            hook_res = apply_hook_block(Path.home() / '.bashrc', run_neokit=bool(self.term_autorun.isChecked()), run_apply=True)
            self.term_apply_status.setText(f"Aplicado no bashrc: {res} | hook: {hook_res}")
            self.status.setText("Configuração de terminal aplicada no ~/.bashrc")
            # aplica no terminal embutido em tempo real
            try:
                running = hasattr(self, '_real_proc') and self._real_proc is not None and self._real_proc.state() != QProcess.ProcessState.NotRunning
                if not running:
                    # inicia terminal real para mostrar resultado
                    try:
                        self._real_term_start()
                    except Exception:
                        pass
                preset_name = s.get('prompt_preset','default')
                self._real_term_run(f'source ~/.bashrc && echo "=== TEMA APLICADO: {preset_name} ===" && echo "PS1 atual: $PS1"')
                self.term_apply_status.setText(self.term_apply_status.text() + f" | terminal real: recarregado ({preset_name})")
                # mostra aba Terminal real
                try:
                    if hasattr(self, 'right_tabs'):
                        self.right_tabs.setCurrentIndex(1)
                except Exception:
                    pass
            except Exception:
                pass
            self._on_term_setting_changed()
        except Exception as e:
            self.term_apply_status.setText(f"Erro ao aplicar: {e}")

    def apply_terminal_zshrc(self):
        try:
            s = self._collect_terminal_settings()
            self._term_settings = s
            self.cfg.terminal = s
            save_config(self.cfg)
            res = apply_terminal_settings(Path.home() / '.zshrc', s)
            hook_res = apply_hook_block(Path.home() / '.zshrc', run_neokit=bool(self.term_autorun.isChecked()), run_apply=True)
            self.term_apply_status.setText(f"Aplicado no zshrc: {res} | hook: {hook_res}")
            self.status.setText("Configuração de terminal aplicada no ~/.zshrc")
            self._on_term_setting_changed()
        except Exception as e:
            self.term_apply_status.setText(f"Erro ao aplicar: {e}")

    def apply_prompt_bashrc(self):
        p = self._selected_prompt_preset()
        res = apply_prompt_block(Path.home() / '.bashrc', p, use_starship=self.prompt_use_starship.isChecked(), custom_name=self.prompt_name.text().strip())
        self.status.setText(f"Prompt aplicado no bashrc: {res}")
        self._on_prompt_preset_changed()

    def apply_prompt_zshrc(self):
        p = self._selected_prompt_preset()
        res = apply_prompt_block(Path.home() / '.zshrc', p, use_starship=self.prompt_use_starship.isChecked(), custom_name=self.prompt_name.text().strip())
        self.status.setText(f"Prompt aplicado no zshrc: {res}")
        self._on_prompt_preset_changed()

    def remove_prompt_bashrc(self):
        res = remove_prompt_block(Path.home() / '.bashrc')
        self.status.setText(f"Prompt removido do bashrc: {res}")

    def refresh_command_table(self):
        rows = command_statuses()
        self.cmd_table.setRowCount(0)
        for r in rows:
            i = self.cmd_table.rowCount(); self.cmd_table.insertRow(i)
            vals = [r['name'], r['category'], 'sim' if r['installed'] else 'não', r['desc'], r['run']]
            for col, val in enumerate(vals):
                item = QTableWidgetItem(str(val))
                if col == 2:
                    item.setForeground(QColor('#7ee787') if r['installed'] else QColor('#ffb86b'))
                self.cmd_table.setItem(i, col, item)
        self._cmd_rows = rows
        installed = sum(1 for r in rows if r['installed'])
        self.cmd_info.setText(f"{installed}/{len(rows)} instalados. Selecione e clique em Rodar/Instalar.")

    def _selected_command(self):
        row = self.cmd_table.currentRow()
        rows = getattr(self, '_cmd_rows', [])
        if row < 0 or row >= len(rows):
            return None
        return rows[row]

    def run_selected_command(self):
        cmd = self._selected_command()
        if not cmd:
            QMessageBox.information(self, 'Comando', 'Selecione um comando na tabela.'); return
        run = cmd['run']
        try:
            subprocess.Popen(['kitty', '--detach', 'bash', '-lc', f"{run}; echo; echo '[fim] pressione Enter para fechar'; read"])
            self.status.setText(f"Rodando: {cmd['name']}")
        except Exception as e:
            QMessageBox.critical(self, 'Erro', str(e))

    def install_selected_command(self):
        cmd = self._selected_command()
        if not cmd:
            QMessageBox.information(self, 'Comando', 'Selecione um comando na tabela.'); return
        inst = cmd['install']
        if inst.startswith('('):
            QMessageBox.information(self, 'Instalação', inst); return
        try:
            subprocess.Popen(['kitty', '--detach', 'bash', '-lc', f"echo 'Instalando: {cmd['name']}'; echo; {inst}; echo; echo '[fim] pressione Enter'; read"])
            self.status.setText(f"Instalação aberta no terminal: {cmd['name']}")
        except Exception as e:
            QMessageBox.critical(self, 'Erro', str(e))

    def copy_selected_command(self):
        cmd = self._selected_command()
        if not cmd:
            return
        QApplication.clipboard().setText(cmd['run'])
        self.status.setText(f"Comando copiado: {cmd['run']}")

    def _ansi_to_html(self, text: str) -> str:
        # conversão simples ANSI -> HTML (cores básicas)
        import html as _html
        esc = _html.escape(text)
        # cores básicas
        color_map = {
            '30': '#4c566a', '31': '#bf616a', '32': '#a3be8c', '33': '#ebcb8b',
            '34': '#81a1c1', '35': '#b48ead', '36': '#88c0d0', '37': '#e5e9f0',
            '90': '#6e7681', '91': '#ff7b72', '92': '#7ee787', '93': '#ffa657',
            '94': '#79c0ff', '95': '#d2a8ff', '96': '#a5d6ff', '97': '#ffffff',
        }
        out = []
        open_span = False
        cur_style = ''
        # parse SGR
        pattern = re.compile(r'\x1b\[([0-9;]*)m')
        last = 0
        for m in pattern.finditer(esc):
            out.append(esc[last:m.start()])
            codes = [c for c in m.group(1).split(';') if c != '']
            if not codes:
                codes = ['0']
            if '0' in codes:
                if open_span:
                    out.append('</span>')
                    open_span = False
                cur_style = ''
            else:
                styles = []
                for c in codes:
                    if c == '1': styles.append('font-weight:700')
                    elif c in color_map: styles.append(f'color:{color_map[c]}')
                    elif c.startswith('4') and c[1:] in {str(x) for x in range(0,8)}:
                        bg = {'40':'#2e3440','41':'#bf616a','42':'#a3be8c','43':'#ebcb8b','44':'#5e81ac','45':'#b48ead','46':'#88c0d0','47':'#d8dee9'}.get(c)
                        if bg: styles.append(f'background:{bg}')
                if styles:
                    if open_span:
                        out.append('</span>')
                    cur_style = ';'.join(styles)
                    out.append(f'<span style="{cur_style}">')
                    open_span = True
            last = m.end()
        out.append(esc[last:])
        if open_span:
            out.append('</span>')
        html = ''.join(out)
        html = html.replace('\n', '<br>')
        return f'<pre style="margin:0; font-family:monospace; font-size:12px; line-height:1.25; color:#d8dee9;">{html}</pre>'

    def refresh_terminal_preview(self):
        try:
            cfg = self._apply_neofetch_ui_to_cfg(self.current_config())
            # sincroniza com campos da aba terminal
            size = self.term_size.text().strip() or cfg.neofetch_size or '400px'
            cfg.neofetch_size = size
            cfg.neofetch_darken = int(self.term_darken.value())
            save_config(cfg)
            self.cfg = cfg
            args = [sys.executable, str(ROOT / 'kitty_fundo_cli.py'), 'neokit']
            if self.term_logo_only.isChecked() or not self.term_show_image.isChecked():
                args.append('--logo')
            env = os.environ.copy()
            env['TERM'] = 'xterm-256color'
            r = subprocess.run(args, capture_output=True, text=True, timeout=15, env=env)
            out = r.stdout or r.stderr or '(sem saída)'
            self.term_preview.setHtml(self._ansi_to_html(out))
            self.status.setText('Preview NeoKit atualizado.')
        except Exception as e:
            self.term_preview.setPlainText(f'Erro no preview: {e}')
            self.status.setText(f'Erro preview NeoKit: {e}')

    def save_terminal_neokit_settings(self):
        try:
            cfg = self._apply_neofetch_ui_to_cfg(self.current_config())
            cfg.neofetch_size = self.term_size.text().strip() or '400px'
            cfg.neofetch_darken = int(self.term_darken.value())
            if hasattr(self, '_collect_terminal_settings'):
                cfg.terminal = self._collect_terminal_settings()
            save_config(cfg)
            self.cfg = cfg
            # também aplica geração da imagem neokit/neofetch
            res = apply_neofetch(source=cfg.neofetch_source or None, darken=cfg.neofetch_darken)
            ok = bool(res.get('ok'))
            # aplica estado do hook (NeoKit ao abrir terminal)
            hook_res = []
            for rc in [Path.home() / '.bashrc', Path.home() / '.zshrc']:
                if rc.exists():
                    hook_res.append(apply_hook_block(rc, run_neokit=bool(self.term_autorun.isChecked()), run_apply=True))
            self.status.setText(('NeoKit salvo/aplicado: ' if ok else 'Falha NeoKit: ') + str(res.get('output') or res.get('error')) + f" | hook={hook_res}")
            self.refresh_terminal_preview()
        except Exception as e:
            self.status.setText(f'Erro ao salvar NeoKit: {e}')

    # ---------------- idioma ----------------
    def _on_language_changed(self, *_):
        code = self.lang_combo.currentData()
        i18n.set_language(code)
        try:
            self.cfg.language = i18n.get_language()
            save_config(self.cfg)
        except Exception:
            pass
        self._apply_language_to_widgets()

    def _apply_language_to_widgets(self):
        """Reaplica textos traduzíveis sem reconstruir a janela."""
        self.setWindowTitle("Kitty Fundo")
        # chaves-fonte (catálogo traduz por idioma)
        names = ["Configuração", "Terminais", "NeoKit", "Terminal", "Atalhos"]
        for i in range(self.tabs.count()):
            if i < len(names):
                self.tabs.setTabText(i, t(names[i]))
        self.status.setText(t("Pronto."))

    # ---------------- tray ----------------
    def _setup_tray(self):
        self.tray = QSystemTrayIcon(self._icon, self)
        self.tray.setToolTip("Kitty Fundo")
        menu = QMenu()
        act_show = QAction("Abrir", self); act_show.triggered.connect(self.show_normal); menu.addAction(act_show)
        act_apply = QAction("Trocar fundo desta janela", self); act_apply.triggered.connect(self.apply_now); menu.addAction(act_apply)
        act_all = QAction("Trocar fundo de todas as janelas", self); act_all.triggered.connect(self.apply_all); menu.addAction(act_all)
        menu.addSeparator()
        act_quit = QAction("Sair", self); act_quit.triggered.connect(QApplication.instance().quit); menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.show_normal() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def show_normal(self):
        self.show(); self.raise_(); self.activateWindow()

    def _on_tab_changed(self, idx: int):
        try:
            name = self.tabs.tabText(idx)
            if name == 'Terminal' and hasattr(self, 'refresh_command_table'):
                self.refresh_command_table()
                # garante preview/aviso preenchidos ao abrir a aba (o timer de
                # 200ms em _build_terminal_tab pode disparar antes do layout)
                self._on_term_setting_changed()
        except Exception:
            pass

    def apply_rotation(self):
        from kitty_bg.rotation import install_units
        self.save()
        cfg = self.current_config()
        minutes = int(cfg.auto_rotate_minutes)
        if not cfg.auto_rotate_enabled:
            # se usuário clicou "Aplicar rotação" mas checkbox está off, liga
            self.rotate_enabled.setChecked(True)
            cfg.auto_rotate_enabled = True
            save_config(cfg)
        r = install_units(minutes=minutes, enable=True, start=True)
        ok = bool(r.get("ok"))
        self.status.setText(("Rotação ativada" if ok else "Falha na rotação") + f" ({minutes} min, global): " + json.dumps(r, ensure_ascii=False, default=str)[:500])
        self.refresh_rotation_status()
        if not ok:
            QMessageBox.warning(self, "Rotação", "Falha ao ativar timer systemd --user. Veja o status/log.")

    def disable_rotation(self):
        from kitty_bg.rotation import disable_rotation as _disable
        cfg = self.current_config()
        cfg.auto_rotate_enabled = False
        save_config(cfg)
        self.rotate_enabled.setChecked(False)
        r = _disable(stop=True, disable=True)
        self.status.setText("Rotação desativada: " + json.dumps(r, ensure_ascii=False, default=str)[:500])
        self.refresh_rotation_status()

    def refresh_rotation_status(self):
        try:
            from kitty_bg.rotation import rotation_status
            st = rotation_status()
            enabled = st.get("enabled", "?")
            active = st.get("active", "?")
            mins = self.rotate_minutes.currentData() if hasattr(self, "rotate_minutes") else "?"
            self.rotate_status_label.setText(f"systemd: enabled={enabled} active={active} | {mins} min | global")
        except Exception as e:
            if hasattr(self, "rotate_status_label"):
                self.rotate_status_label.setText(f"erro status: {e}")

    def closeEvent(self, event):
        if self.tray.isVisible():
            self.hide()
            self.status.setText("Rodando na tray. Use o ícone para abrir/sair.")
            event.ignore()
            return
        super().closeEvent(event)

    # ---------------- helpers ----------------
    def current_config(self) -> Config:
        cfg = Config(
            pasta=self.folder_input.text().strip(),
            escurecer=int(self.slider.value()),
            keybinds=self._text_to_keybinds(self.keybinds_edit.toPlainText()) if hasattr(self, 'keybinds_edit') else (self.cfg.keybinds or default_keybinds()),
            neofetch_enabled=bool(self.cfg.neofetch_enabled),
            neofetch_source=self.nf_source.text().strip() if hasattr(self, 'nf_source') else self.cfg.neofetch_source,
            neofetch_output=self.nf_output.text().strip() if hasattr(self, 'nf_output') else self.cfg.neofetch_output,
            neofetch_size=self.nf_size.text().strip() if hasattr(self, 'nf_size') else self.cfg.neofetch_size,
            neofetch_backend=self.nf_backend.text().strip() if hasattr(self, 'nf_backend') else self.cfg.neofetch_backend,
            neofetch_darken=int(self.nf_darken.value()) if hasattr(self, 'nf_darken') else self.cfg.neofetch_darken,
            auto_rotate_enabled=bool(self.rotate_enabled.isChecked()) if hasattr(self, 'rotate_enabled') else self.cfg.auto_rotate_enabled,
            auto_rotate_minutes=int(self.rotate_minutes.currentData()) if hasattr(self, 'rotate_minutes') and self.rotate_minutes.currentData() is not None else self.cfg.auto_rotate_minutes,
            background_layout=(self.bg_layout_combo.currentData() if hasattr(self, 'bg_layout_combo') else getattr(self.cfg, 'background_layout', 'scaled')),
            webp_frame=(self.webp_frame_combo.currentData() if hasattr(self, 'webp_frame_combo') else getattr(self.cfg, 'webp_frame', 'first')),
            background_max_width=getattr(self.cfg, 'background_max_width', 1920),
            background_max_height=getattr(self.cfg, 'background_max_height', 1080),
            language=i18n.get_language(),
            terminal=(self._collect_terminal_settings() if hasattr(self, '_collect_terminal_settings') else (self.cfg.terminal or {})),
        )
        return cfg.normalized()

    def refresh_info(self):
        cfg = self.current_config()
        n = len(list_images(cfg.pasta, cfg.extensoes)) if cfg.pasta and os.path.isdir(cfg.pasta) else 0
        env = kitty_env()
        ctx = f"janela kitty={env.get('KITTY_WINDOW_ID')} pid={env.get('KITTY_PID')}" if inside_kitty() else "fora do kitty"
        self.info_label.setText(f"Imagens: {n} | {ctx} | PIDs kitty: {list_kitty_pids()}")

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Selecionar pasta de fotos", os.path.expanduser("~"))
        if folder:
            self.folder_input.setText(folder)
            self.refresh_info(); self.update_preview()

    def on_darkness_changed(self, value: int):
        self.dark_label.setText(f"{value}%")

    def _pick_cached_background(self) -> Path | None:
        # prefere symlink atual, senão último do cache
        from kitty_bg.config import CURRENT_BACKGROUND_LINK, BACKGROUNDS_DIR
        for cand in [CURRENT_BACKGROUND_LINK]:
            if cand.exists() and cand.is_file():
                return cand
        if BACKGROUNDS_DIR.exists():
            imgs = sorted(BACKGROUNDS_DIR.glob('bg_*.png'), key=lambda p: p.stat().st_mtime)
            if imgs:
                return imgs[-1]
        # também aceita o output neofetch gerado
        out = Path(os.path.expanduser(getattr(self.cfg, 'neofetch_output', '') or '/tmp/neofetch_bg.png'))
        if out.exists():
            return out
        return None

    def show_cached_preview(self):
        """Mostra preview leve usando cache existente (sem gerar/converter)."""
        try:
            cached = self._pick_cached_background()
            if not cached:
                self.preview.setText("Sem preview em cache.\nClique em 'Nova prévia' ou 'Trocar fundo nesta janela'.")
                self.refresh_info()
                return
            pix = QPixmap(str(cached))
            if pix.isNull():
                self.preview.setText("Cache encontrado, mas não foi possível carregar.\nClique em 'Nova prévia'.")
                return
            scaled = pix.scaled(self.preview.size().width() - 20, max(120, self.preview.size().height() - 20), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.preview.setPixmap(scaled)
            self.status.setText(f"Prévia (cache): {cached.name}")
            self.refresh_info()
        except Exception as e:
            self.preview.setText(f"Sem preview (cache): {e}")
            self.refresh_info()

    def show_cached_neofetch_preview(self):
        """Mostra preview neofetch usando arquivo existente, sem gerar."""
        try:
            cfg = self.cfg
            out = Path(os.path.expanduser(cfg.neofetch_output or '/tmp/neofetch_bg.png'))
            if not out.exists():
                cached = self._pick_cached_background()
                if cached and cached.exists():
                    out = cached
                else:
                    self.nf_preview.setText("Sem preview gerado.\nClique em 'Nova prévia'.")
                    self.nf_info.setText("Nenhuma imagem gerada ainda (preview leve).")
                    return
            pix = QPixmap(str(out))
            if pix.isNull():
                self.nf_preview.setText("Prévia indisponível. Clique em 'Nova prévia'.")
                return
            scaled = pix.scaled(self.nf_preview.size().width() - 20, max(120, self.nf_preview.size().height() - 20), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.nf_preview.setPixmap(scaled)
            self.nf_info.setText(f"Preview (cache): {out}")
            self.status.setText(f"Prévia NeoKit (cache): {out.name}")
        except Exception as e:
            self.nf_preview.setText(f"Sem preview (cache): {e}")

    def update_preview(self):
        cfg = self.current_config()
        if not cfg.pasta or not os.path.isdir(cfg.pasta):
            self.preview.setText("Prévia: selecione uma pasta válida")
            self.refresh_info(); return
        imgs = list_images(cfg.pasta, cfg.extensoes)
        if not imgs:
            self.preview.setText("Nenhuma imagem encontrada na pasta")
            self.refresh_info(); return
        try:
            import random
            src = random.choice(imgs)
            meta = make_background(cfg, src=src)
            pix = QPixmap(meta["output"])
            if pix.isNull():
                self.preview.setText("Falha ao carregar prévia"); return
            scaled = pix.scaled(self.preview.size().width() - 20, max(120, self.preview.size().height() - 20), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.preview.setPixmap(scaled)
            self.status.setText(f"Prévia: {src.name} ({cfg.escurecer}%, {meta['method']})")
            self.refresh_info()
        except Exception as e:
            self.preview.setText(f"Erro na prévia: {e}")

    def play_animated_webp(self):
        """Abre uma animação WebP em uma janela Kitty dedicada (sem substituir o fundo)."""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Selecionar WebP animado", os.path.expanduser("~"),
            "Imagens WebP (*.webp);;Todos os arquivos (*)"
        )
        if not file_path:
            return
        try:
            from PIL import Image
            with Image.open(file_path) as im:
                if int(getattr(im, "n_frames", 1)) < 2:
                    QMessageBox.information(self, "WebP estático", "Este arquivo não contém animação.")
                    return
        except Exception as exc:
            QMessageBox.warning(self, "WebP inválido", f"Não foi possível ler o arquivo:\n{exc}")
            return
        kitty = shutil.which("kitty")
        if not kitty:
            QMessageBox.warning(self, "Kitty não encontrado", "O executável kitty não está no PATH.")
            return

        # Animated WebP decoding in icat's builtin engine was added in Kitty 0.45.
        # Force the builtin engine: the ImageMagick engine can decode the first
        # frame only on some installations, which made animated files look static.
        try:
            version_run = subprocess.run(
                [kitty, "--version"], capture_output=True, text=True, timeout=5
            )
            version_text = (version_run.stdout or version_run.stderr or "").strip()
            match = re.search(r"(?:kitty|Kitty)\s+(\d+)\.(\d+)(?:\.(\d+))?", version_text)
            if not match:
                match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", version_text)
            if match:
                version = tuple(int(x or 0) for x in match.groups())
                if version < (0, 45, 0):
                    QMessageBox.warning(
                        self, "Atualize o Kitty",
                        f"Sua versão é {version_text or 'desconhecida'}.\n\n"
                        "A reprodução nativa de WebP animado no icat exige Kitty 0.45.0 ou superior.\n"
                        "No Arch Linux, atualize com: sudo pacman -Syu kitty"
                    )
                    return
            else:
                QMessageBox.warning(
                    self, "Não foi possível verificar o Kitty",
                    "Não consegui identificar a versão do Kitty. Execute 'kitty --version' e confirme que é 0.45.0 ou superior."
                )
                return

            cmd = [
                kitty, "--title", "WebP animado - Kitty Fundo",
                "+kitten", "icat",
                "--engine", "builtin",
                "--fit", "both",
                "--scale-up",
                "--loop", "-1",
                "--hold", file_path,
            ]
            proc = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, start_new_session=True,
            )
            self.status.setText(
                f"WebP animado enviado ao Kitty {version_text}: {Path(file_path).name}"
            )
            log_event("webp_animation_started", file=file_path, kitty_version=version_text, pid=proc.pid, command=cmd)
        except subprocess.TimeoutExpired:
            QMessageBox.warning(self, "Kitty demorou para responder", "Não foi possível consultar 'kitty --version'.")
        except Exception as exc:
            QMessageBox.warning(self, "Falha ao reproduzir", f"Não foi possível iniciar a animação:\n{exc}")
            log_event("webp_animation_error", file=file_path, error=str(exc))

    def save(self):
        cfg = self.current_config()
        errs = cfg.validate()
        if errs:
            QMessageBox.warning(self, "Config inválida", "\n".join(errs)); return
        ensure_dirs(); ensure_kitty_remote_control(); save_config(cfg)
        try:
            from kitty_bg.rotation import sync_rotation
            sync_rotation(cfg)
        except Exception as e:
            log(f"aviso: nao sincronizei o timer de rotacao: {e}")
        log(f"config salva: {config_summary(cfg)}")
        self.status.setText("Config salva em ~/.config/kitty_fundo/config.json")
        self.refresh_info()

    def apply_now(self):
        self.save()
        if not inside_kitty():
            r = apply_to_selector("all")
            self.status.setText("GUI/tray não está dentro do kitty; aplicado a todas as janelas: " + json.dumps(r, ensure_ascii=False, default=str)[:400])
        else:
            r = apply_to_selector("current")
            self.status.setText(json.dumps(r, ensure_ascii=False, default=str)[:600])
        self.refresh_windows(); self.refresh_info()

    def apply_all(self):
        self.save()
        r = apply_to_selector("all")
        self.status.setText(json.dumps(r, ensure_ascii=False, default=str)[:800])
        self.refresh_windows()

    def refresh_windows(self):
        from kitty_bg.manager import _live_window_records
        rows = list_registered_windows(cleanup=True)
        known = {(str(r.get("window_id")), str(r.get("kitty_pid"))) for r in rows}
        for i, live in enumerate(_live_window_records(), start=len(rows) + 1):
            key = (str(live.get("window_id")), str(live.get("kitty_pid")))
            if key not in known:
                live["alive"] = True
                live["slot"] = i
                rows.append(live)
                known.add(key)
        self.table.setRowCount(0)
        for r in rows:
            i = self.table.rowCount(); self.table.insertRow(i)
            vals = [r.get("slot"), r.get("window_id"), r.get("kitty_pid"),
                    "vivo" if r.get("alive") else "morto",
                    Path(str(r.get("last_image") or "")).name,
                    str(int(r.get("updated_at", 0)))]
            for col, val in enumerate(vals):
                self.table.setItem(i, col, QTableWidgetItem(str(val)))
        self.status.setText(f"Janelas registradas: {len(rows)} | PIDs kitty: {list_kitty_pids()}")

    def apply_selected_slot(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Selecione", "Selecione um terminal na tabela."); return
        slot = self.table.item(row, 0).text()
        self.save()
        r = apply_to_selector(slot)
        self.status.setText(json.dumps(r, ensure_ascii=False, default=str)[:800])
        self.refresh_windows()

    def open_test_terminal(self):
        try:
            cmd = ["kitty", "--detach", "bash", "-lc", f"python3 {str(ROOT/'kitty_fundo_cli.py')} register; python3 {str(ROOT/'kitty_fundo_cli.py')} apply; echo 'janela de teste (bashrc aplicado será carregado)'; exec bash -i"]
            subprocess.Popen(cmd)
            self.status.setText("Terminal de teste aberto (carrega bashrc/interativo).")
            QTimer.singleShot(1500, self.refresh_windows)
        except Exception as e:
            QMessageBox.critical(self, "Erro", str(e))

    # ---------------- mini terminal real ----------------
    def _real_term_append(self, text: str):
        if not hasattr(self, 'real_term_out'):
            return
        # renderiza ANSI como HTML para mostrar cores/efeitos
        try:
            html = self._ansi_to_html_fragment(text)
            self.real_term_out.moveCursor(self.real_term_out.textCursor().MoveOperation.End)
            self.real_term_out.insertHtml(html)
            self.real_term_out.moveCursor(self.real_term_out.textCursor().MoveOperation.End)
        except Exception:
            self.real_term_out.moveCursor(self.real_term_out.textCursor().MoveOperation.End)
            self.real_term_out.insertPlainText(self._ansi_to_plain(text))
            self.real_term_out.moveCursor(self.real_term_out.textCursor().MoveOperation.End)

    def _real_term_start(self):
        try:
            if hasattr(self, '_real_proc') and self._real_proc is not None:
                if self._real_proc.state() != QProcess.ProcessState.NotRunning:
                    self._real_term_append("\n[bash já está rodando]\n")
                    return
            self._real_proc = QProcess(self)
            self._real_proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            self._real_proc.readyReadStandardOutput.connect(self._real_term_read)
            self._real_proc.finished.connect(lambda code, _st: self._real_term_append(f"\n[bash saiu code={code}]\n"))
            env = os.environ.copy()
            env['TERM'] = 'xterm-256color'
            env['COLORTERM'] = 'truecolor'
            env['FORCE_COLOR'] = '1'
            self._real_proc.setProcessEnvironment(self._proc_env(env))
            # carrega bashrc real para refletir config aplicada
            self._real_proc.start('bash', ['-i'])
            self._real_term_append("\n[ bash iniciado - interativo ]\n")
        except Exception as e:
            self._real_term_append(f"\n[erro ao iniciar bash: {e}]\n")

    def _proc_env(self, env: dict):
        from PyQt6.QtCore import QProcessEnvironment
        pe = QProcessEnvironment()
        for k, v in env.items():
            pe.insert(str(k), str(v))
        return pe

    def _ansi_to_plain(self, text: str) -> str:
        import re
        # remove CSI/OSC escapes comuns (cores, cursor, bracketed paste)
        text = text.replace('\x1b[?2004h', '').replace('\x1b[?2004l', '')
        text = re.sub(r'\x1b\[[0-9;?]*[ -/]*[@-~]', '', text)
        text = re.sub(r'\x1b\][^\x07]*(?:\x07|\x1b\\)', '', text)
        text = re.sub(r'\x1b[()][AB012]', '', text)
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        return text

    def _ps1_escapes_to_ansi(self, text: str) -> str:
        # converte escapes de PS1 bash (\[\e[...m\], \e, \u \h \w \t \$) para ANSI real / texto demo
        import re as _re
        import getpass, socket
        t = str(text)
        t = t.replace('\\[', '').replace('\\]', '')
        t = t.replace('\\e', '\x1b').replace('\\033', '\x1b')
        try:
            user = getpass.getuser() or 'user'
            host = socket.gethostname().split('.')[0] or 'host'
        except Exception:
            user, host = 'user', 'host'
        t = t.replace('\\u', user).replace('\\h', host).replace('\\H', host)
        t = t.replace('\\w', '~').replace('\\W', Path.cwd().name or '~')
        t = t.replace('\\t', '13:45:00').replace('\\A', '13:45').replace('\\@', '01:45 PM')
        t = t.replace('\\$', '$')
        t = t.replace('\\n', '\n')
        t = _re.sub(r'\\([abfnrtv])', '', t)
        return t

    def _ansi_to_html_fragment(self, text: str) -> str:
        # como _ansi_to_html mas retorna fragmento (sem <pre> wrapper) para streaming
        import html as _html
        text = text.replace('\x1b[?2004h', '').replace('\x1b[?2004l', '')
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        esc = _html.escape(text)
        color_map = {
            '30': '#4c566a', '31': '#bf616a', '32': '#a3be8c', '33': '#ebcb8b',
            '34': '#81a1c1', '35': '#b48ead', '36': '#88c0d0', '37': '#e5e9f0',
            '90': '#6e7681', '91': '#ff7b72', '92': '#7ee787', '93': '#ffa657',
            '94': '#79c0ff', '95': '#d2a8ff', '96': '#a5d6ff', '97': '#ffffff',
        }
        bg_map = {'40':'#2e3440','41':'#bf616a','42':'#a3be8c','43':'#ebcb8b','44':'#5e81ac','45':'#b48ead','46':'#88c0d0','47':'#d8dee9'}
        out = []
        open_span = False
        pattern = re.compile(r'\x1b\[([0-9;]*)m')
        last = 0
        for m in pattern.finditer(esc):
            out.append(esc[last:m.start()])
            codes = [c for c in m.group(1).split(';') if c != ''] or ['0']
            if '0' in codes:
                if open_span:
                    out.append('</span>'); open_span = False
            else:
                styles = []
                for c in codes:
                    if c == '1': styles.append('font-weight:700')
                    elif c == '2': styles.append('opacity:0.75')
                    elif c == '3': styles.append('font-style:italic')
                    elif c == '4': styles.append('text-decoration:underline')
                    elif c == '9': styles.append('text-decoration:line-through')
                    elif c in color_map: styles.append(f'color:{color_map[c]}')
                    elif c in bg_map: styles.append(f'background:{bg_map[c]}')
                if styles:
                    if open_span:
                        out.append('</span>')
                    out.append(f'<span style="{";".join(styles)}">')
                    open_span = True
            last = m.end()
        out.append(esc[last:])
        if open_span:
            out.append('</span>')
        html = ''.join(out).replace('\n', '<br>')
        return f'<span style="font-family:monospace; white-space:pre-wrap;">{html}</span>'

    def _real_term_read(self):
        if not hasattr(self, '_real_proc') or self._real_proc is None:
            return
        data = bytes(self._real_proc.readAllStandardOutput()).decode('utf-8', errors='ignore')
        if data:
            self._real_term_append(data)

    def _real_term_send(self):
        cmd = self.real_term_input.text()
        self.real_term_input.clear()
        self._real_term_run(cmd)

    def _real_term_run(self, cmd: str):
        if not hasattr(self, '_real_proc') or self._real_proc is None or self._real_proc.state() == QProcess.ProcessState.NotRunning:
            self._real_term_start()
        if not cmd.endswith('\n'):
            cmd = cmd + '\n'
        self._real_proc.write(cmd.encode('utf-8'))

    def _real_term_stop(self):
        try:
            if hasattr(self, '_real_proc') and self._real_proc is not None:
                self._real_proc.kill()
                self._real_proc = None
                self._real_term_append('\n[bash parado]\n')
        except Exception as e:
            self._real_term_append(f'\n[erro ao parar: {e}]\n')

    def run_debug_kit(self):
        self.term_apply_status.setText("Rodando debug completo em segundo plano...")
        self._debug_worker = _DebugKitWorker(self)
        self._debug_worker.finished_with.connect(self._on_debug_kit_done)
        self._debug_worker.start()

    def _on_debug_kit_done(self, msg: str, out: str, out2: str):
        self.term_apply_status.setText(msg)
        box = QMessageBox(self)
        box.setWindowTitle('Debug completo')
        box.setText(msg)
        tail = '\n'.join((out + "\n\n=== DEBUG VISUAL TEMAS ===\n" + out2).splitlines()[-80:])
        box.setDetailedText(tail)
        box.exec()

    def show_diagnostics(self):
        d = collect_diagnostics()
        box = QMessageBox(self)
        box.setWindowTitle("Diagnóstico")
        box.setText("Diagnóstico coletado.")
        box.setDetailedText(json.dumps(d, ensure_ascii=False, indent=2, default=str))
        box.exec()

    def install_hook(self):
        from kitty_fundo_cli import cmd_install_hook
        import argparse
        try:
            # captura stdout do cmd_install_hook para feedback
            import io, contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cmd_install_hook(argparse.Namespace(rc=None))
            out = buf.getvalue().strip()
            # lê estado final
            from kitty_bg.terminal_tweaks import detect_hook_state
            from kitty_fundo_cli import _default_rc
            st = detect_hook_state(_default_rc())
            msg = out or "Hook instalado no shell rc."
            if st.get('has_hook'):
                msg += f"\n\nEstado: hook presente (neokit={'sim' if st.get('run_neokit') else 'não'}, apply=sim)."
            QMessageBox.information(self, "Hook", msg)
        except Exception as e:
            QMessageBox.critical(self, "Erro", str(e))

    def apply_remote_control(self):
        r = ensure_kitty_remote_control()
        QMessageBox.information(self, "Kitty config", json.dumps(r, ensure_ascii=False, indent=2))

    # keybinds
    def _keybinds_to_text(self, kb: dict[str, str]) -> str:
        return "\n".join(f"{k} = {v}" for k, v in kb.items())

    def _text_to_keybinds(self, text: str) -> dict[str, str]:
        out = {}
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
        return out

    def reset_keybinds(self):
        self.keybinds_edit.setPlainText(self._keybinds_to_text(default_keybinds()))

    def save_keybinds(self):
        cfg = self.current_config()
        cfg.keybinds = self._text_to_keybinds(self.keybinds_edit.toPlainText())
        save_config(cfg)
        path = generate_keybinds_conf(cfg)
        inc = ensure_keybinds_include()
        self.status.setText(f"Keybinds salvos em {path} | include kitty.conf: {inc}")
        QMessageBox.information(self, "Keybinds", f"Gerado: {path}\nRecarregue o kitty (Ctrl+Shift+F5) ou reinicie.")


def main() -> int:
    ensure_dirs()
    app = QApplication(sys.argv)
    app.setApplicationName("Kitty Fundo")
    app.setWindowIcon(make_icon())
    app.setStyleSheet(DARK_QSS)
    w = MainWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
