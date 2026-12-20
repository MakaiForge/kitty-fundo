#!/usr/bin/env python3
import os
import sys
import random
import shutil
import subprocess
import PyQt6.QtWidgets as qtw
import PyQt6.QtCore as qtc
import PyQt6.QtGui as qtg
from PIL import Image

CONFIG_FILE = os.path.expanduser("~/.config/kitty_fundo/config")
SCRIPT_FILE = os.path.expanduser("~/.config/kitty_fundo/apply.sh")
CONFIG_DIR = os.path.expanduser("~/.config/kitty_fundo")

class MainWindow(qtw.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kitty Fundo")
        self.setMinimumSize(450, 300)
        
        self.folder_path = ""
        self.darkness = 30
        
        self.setup_ui()
        self.load_config()
        self.check_dependencies()
        
    def setup_ui(self):
        layout = qtw.QVBoxLayout(self)
        layout.setSpacing(15)
        
        title = qtw.QLabel("Kitty Fundo")
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        layout.addWidget(title)
        
        folder_label = qtw.QLabel("Pasta das fotos:")
        layout.addWidget(folder_label)
        
        folder_layout = qtw.QHBoxLayout()
        self.folder_input = qtw.QLineEdit()
        self.folder_input.setPlaceholderText("Selecione uma pasta...")
        folder_layout.addWidget(self.folder_input)
        
        folder_btn = qtw.QPushButton("...")
        folder_btn.setFixedWidth(40)
        folder_btn.clicked.connect(self.select_folder)
        folder_layout.addWidget(folder_btn)
        layout.addLayout(folder_layout)
        
        darkness_label = qtw.QLabel("Escurecimento:")
        layout.addWidget(darkness_label)
        
        self.darkness_layout = qtw.QHBoxLayout()
        self.darkness_slider = qtw.QSlider(qtc.Qt.Orientation.Horizontal)
        self.darkness_slider.setMinimum(0)
        self.darkness_slider.setMaximum(90)
        self.darkness_slider.setValue(50)
        self.darkness_slider.setTickPosition(qtw.QSlider.TickPosition.TicksBelow)
        self.darkness_slider.setTickInterval(10)
        self.darkness_slider.valueChanged.connect(self.on_slider_changed)
        self.darkness_layout.addWidget(self.darkness_slider)
        
        self.darkness_label = qtw.QLabel("30%")
        self.darkness_label.setFixedWidth(45)
        self.darkness_layout.addWidget(self.darkness_label)
        layout.addLayout(self.darkness_layout)
        
        self.preview_label = qtw.QLabel("Prévia: Nenhuma imagem")
        self.preview_label.setAlignment(qtc.Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setStyleSheet("border: 1px solid #ccc; padding: 10px;")
        self.preview_label.setMinimumHeight(120)
        layout.addWidget(self.preview_label)
        
        btn_layout = qtw.QHBoxLayout()
        
        self.test_btn = qtw.QPushButton("Testar")
        self.test_btn.clicked.connect(self.test_config)
        btn_layout.addWidget(self.test_btn)
        
        save_btn = qtw.QPushButton("Salvar")
        save_btn.setDefault(True)
        save_btn.clicked.connect(self.save_config)
        btn_layout.addWidget(save_btn)
        
        layout.addLayout(btn_layout)
        
        self.status_label = qtw.QLabel("")
        self.status_label.setStyleSheet("color: #666;")
        layout.addWidget(self.status_label)
        
    def select_folder(self):
        folder = qtw.QFileDialog.getExistingDirectory(
            self, "Selecionar Pasta", os.path.expanduser("~")
        )
        if folder:
            self.folder_input.setText(folder)
            self.folder_path = folder
            self.update_preview()
    
    def on_slider_changed(self, value):
        self.darkness_label.setText(f"{value}%")
        self.darkness = value
        self.update_preview()
    
    def update_preview(self):
        if not self.folder_path:
            return
            
        extensions = ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp')
        images = [f for f in os.listdir(self.folder_path) 
                  if f.lower().endswith(extensions)]
        
        if not images:
            self.preview_label.setText("Nenhuma imagem encontrada na pasta")
            return
        
        img_name = random.choice(images)
        img_path = os.path.join(self.folder_path, img_name)
        
        try:
            # Usa magick para escurecer sem mudar cores
            preview_path = "/tmp/kitty_fundo_preview.png"
            subprocess.run(
                [self.magick_bin(), img_path, '-fill', 'black', '-colorize', f'{self.darkness}%', preview_path],
                check=True, capture_output=True
            )
            
            pixmap = qtg.QPixmap(preview_path)
            scaled_pixmap = pixmap.scaled(300, 100, qtc.Qt.AspectRatioMode.KeepAspectRatio)
            self.preview_label.setPixmap(scaled_pixmap)
            
        except Exception as e:
            self.preview_label.setText(f"Erro: {e}")
    
    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE) as f:
                for line in f:
                    if line.startswith('PASTA='):
                        self.folder_path = line.split('=', 1)[1].strip().strip('"')
                        self.folder_input.setText(self.folder_path)
                    elif line.startswith('ESCURECER='):
                        val = int(line.split('=', 1)[1].strip())
                        self.darkness_slider.setValue(val)
                        self.darkness = val
    
    def magick_bin(self):
        return shutil.which('magick') or shutil.which('convert')

    def check_dependencies(self):
        if not self.magick_bin():
            self.status_label.setText("Instale ImageMagick: sudo pacman -S imagemagick")
    
    def test_config(self):
        if not self.folder_path:
            qtw.QMessageBox.warning(self, "Aviso", "Selecione uma pasta primeiro")
            return
        
        self.save_config()
        try:
            subprocess.run(['bash', SCRIPT_FILE], check=True)
            self.status_label.setText("Teste executado! Abra o Kitty.")
        except:
            self.status_label.setText("Erro ao executar teste.")
    
    def save_config(self):
        if not self.folder_path:
            qtw.QMessageBox.warning(self, "Aviso", "Selecione uma pasta primeiro")
            return
        
        if not os.path.isdir(self.folder_path):
            qtw.QMessageBox.warning(self, "Erro", "Pasta inválida")
            return
        
        os.makedirs(CONFIG_DIR, exist_ok=True)
        
        with open(CONFIG_FILE, 'w') as f:
            f.write(f'PASTA="{self.folder_path}"\n')
            f.write(f'ESCURECER={self.darkness}\n')
        
        script_content = f'''#!/bin/bash
source ~/.config/kitty_fundo/config

CONF="$HOME/.config/kitty/kitty.conf"
BACKGROUND_CONF="$HOME/.config/kitty/background.conf"
FUNDO="$HOME/.config/kitty/kitty_fundo_bg.png"
MAGICK=$(command -v magick || command -v convert)

IMG=$(find "$PASTA" -type f \\( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" \\) 2>/dev/null | shuf -n1)

if [ -n "$IMG" ] && [ -n "$MAGICK" ]; then
    DARK={self.darkness}
    mkdir -p "$HOME/.config/kitty"
    "$MAGICK" "$IMG" -fill black -colorize ${{DARK}}% "$FUNDO"

    cat > "$BACKGROUND_CONF" << EOF
background_image $FUNDO
background_image_layout scaled
EOF

    # kitty só lê o kitty.conf: sem este include o background.conf é ignorado.
    touch "$CONF"
    if ! grep -qxF 'include background.conf' "$CONF"; then
        printf 'include background.conf\\n' >> "$CONF"
    fi

    for pid in $(pgrep -x kitty); do
        kill -SIGUSR1 "$pid" 2>/dev/null
    done
fi
'''
        
        with open(SCRIPT_FILE, 'w') as f:
            f.write(script_content)
        os.chmod(SCRIPT_FILE, 0o755)

        try:
            subprocess.run(['bash', SCRIPT_FILE], check=True, capture_output=True)
            self.status_label.setText("Salvo e aplicado! Abra o Kitty para ver.")
        except subprocess.CalledProcessError as e:
            self.status_label.setText(f"Salvo, mas falhou ao aplicar: {e}")
        
        reply = qtw.QMessageBox.question(
            self, "Ativar Auto-start",
            "Deseja ativar para executar automaticamente ao abrir o Kitty?",
            qtw.QMessageBox.StandardButton.Yes | qtw.QMessageBox.StandardButton.No
        )
        
        if reply == qtw.QMessageBox.StandardButton.Yes:
            self.activate_autostart()
    
    def activate_autostart(self):
        shell_rc = os.path.expanduser("~")
        if os.environ.get('ZSH_VERSION'):
            shell_rc = os.path.join(shell_rc, '.zshrc')
        elif os.environ.get('BASH_VERSION'):
            shell_rc = os.path.join(shell_rc, '.bashrc')
        else:
            shell_rc = os.path.join(shell_rc, '.profile')
        
        marker = "# Kitty Fundo"
        
        lines = []
        if os.path.exists(shell_rc):
            skip = False
            for line in open(shell_rc):
                if marker in line:
                    skip = True
                    continue
                if skip and line.strip() == '':
                    continue
                if skip and not line.startswith('#') and 'kitty_fundo' not in line:
                    skip = False
                if not skip:
                    lines.append(line)
        
        lines.append(f'\n{marker}\n')
        lines.append('if [ -f "$HOME/.config/kitty_fundo/apply.sh" ]; then\n')
        lines.append('    source "$HOME/.config/kitty_fundo/apply.sh"\n')
        lines.append('fi\n')
        
        with open(shell_rc, 'w') as f:
            f.writelines(lines)
        
        self.status_label.setText(f"Auto-start ativado em {os.path.basename(shell_rc)}")

if __name__ == "__main__":
    app = qtw.QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
