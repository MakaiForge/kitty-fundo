#!/usr/bin/env python3
import os
import sys
import random
import subprocess
import PyQt6.QtWidgets as qtw
import PyQt6.QtCore as qtc
import PyQt6.QtGui as qtg

CONFIG_FILE = os.path.expanduser("~/.config/neofetch_fundo/config")
SCRIPT_FILE = os.path.expanduser("~/.config/neofetch_fundo/apply.sh")
CONFIG_DIR = os.path.expanduser("~/.config/neofetch_fundo")
NEOFETCH_CONF = os.path.expanduser("~/.config/neofetch/config.conf")

class NeofetchApp(qtw.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Neofetch Fundo")
        self.setMinimumSize(450, 380)
        
        self.folder_path = ""
        self.darkness = 30
        self.img_width = 250
        self.img_height = 200
        
        self.setup_ui()
        self.load_config()
    
    def setup_ui(self):
        layout = qtw.QVBoxLayout(self)
        layout.setSpacing(15)
        
        title = qtw.QLabel("Neofetch Fundo")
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
        
        darkness_layout = qtw.QHBoxLayout()
        self.darkness_slider = qtw.QSlider(qtc.Qt.Orientation.Horizontal)
        self.darkness_slider.setMinimum(0)
        self.darkness_slider.setMaximum(50)
        self.darkness_slider.setValue(30)
        self.darkness_slider.setTickPosition(qtw.QSlider.TickPosition.TicksBelow)
        self.darkness_slider.setTickInterval(10)
        self.darkness_slider.valueChanged.connect(self.on_slider_changed)
        darkness_layout.addWidget(self.darkness_slider)
        
        self.darkness_label = qtw.QLabel("30%")
        self.darkness_label.setFixedWidth(45)
        darkness_layout.addWidget(self.darkness_label)
        layout.addLayout(darkness_layout)
        
        size_label = qtw.QLabel("Tamanho da imagem (pixels):")
        layout.addWidget(size_label)
        
        size_layout = qtw.QHBoxLayout()
        
        size_layout.addWidget(qtw.QLabel("Largura:"))
        self.width_spin = qtw.QSpinBox()
        self.width_spin.setMinimum(100)
        self.width_spin.setMaximum(600)
        self.width_spin.setValue(250)
        self.width_spin.setSuffix(" px")
        size_layout.addWidget(self.width_spin)
        
        size_layout.addWidget(qtw.QLabel("Altura:"))
        self.height_spin = qtw.QSpinBox()
        self.height_spin.setMinimum(100)
        self.height_spin.setMaximum(400)
        self.height_spin.setValue(200)
        self.height_spin.setSuffix(" px")
        size_layout.addWidget(self.height_spin)
        
        layout.addLayout(size_layout)
        
        self.preview_label = qtw.QLabel("Prévia: Nenhuma imagem")
        self.preview_label.setAlignment(qtc.Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setStyleSheet("border: 1px solid #ccc; padding: 10px; background: #f0f0f0;")
        self.preview_label.setMinimumHeight(100)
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
            self.preview_label.setText("Nenhuma imagem encontrada")
            return
        
        img_name = random.choice(images)
        img_path = os.path.join(self.folder_path, img_name)
        
        try:
            preview_path = "/tmp/neofetch_preview.png"
            
            w = self.width_spin.value()
            h = self.height_spin.value()
            
            subprocess.run(
                ['magick', img_path, '-fill', 'black', '-colorize', f'{self.darkness}%',
                 '-resize', f'{w}x{h}!', preview_path],
                check=True, capture_output=True
            )
            
            pixmap = qtg.QPixmap(preview_path)
            scaled_pixmap = pixmap.scaled(350, 80, qtc.Qt.AspectRatioMode.KeepAspectRatio)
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
                    elif line.startswith('LARGURA='):
                        self.width_spin.setValue(int(line.split('=', 1)[1].strip()))
                    elif line.startswith('ALTURA='):
                        self.height_spin.setValue(int(line.split('=', 1)[1].strip()))
    
    def test_config(self):
        if not self.folder_path:
            qtw.QMessageBox.warning(self, "Aviso", "Selecione uma pasta primeiro")
            return
        
        self.save_config()
        try:
            result = subprocess.run(['bash', SCRIPT_FILE], 
                                    capture_output=True, text=True)
            if result.returncode == 0:
                self.status_label.setText("Teste OK! Verifique o terminal.")
            else:
                self.status_label.setText(f"Erro: {result.stderr}")
        except Exception as e:
            self.status_label.setText(f"Erro: {e}")
    
    def save_config(self):
        if not self.folder_path:
            qtw.QMessageBox.warning(self, "Aviso", "Selecione uma pasta primeiro")
            return
        
        if not os.path.isdir(self.folder_path):
            qtw.QMessageBox.warning(self, "Erro", "Pasta inválida")
            return
        
        largura = self.width_spin.value()
        altura = self.height_spin.value()
        
        os.makedirs(CONFIG_DIR, exist_ok=True)
        
        with open(CONFIG_FILE, 'w') as f:
            f.write(f'PASTA="{self.folder_path}"\n')
            f.write(f'ESCURECER={self.darkness}\n')
            f.write(f'LARGURA={largura}\n')
            f.write(f'ALTURA={altura}\n')
        
        script_content = f'''#!/bin/bash
source ~/.config/neofetch_fundo/config

FUNDO="/tmp/neofetch_bg.png"

IMG=$(find "$PASTA" -type f \\( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" \\) 2>/dev/null | shuf -n1)

if [ -n "$IMG" ]; then
    magick "$IMG" -fill black -colorize ${{ESCURECER}}% -resize ${{LARGURA}}x${{ALTURA}}! "$FUNDO"
fi
'''
        
        with open(SCRIPT_FILE, 'w') as f:
            f.write(script_content)
        os.chmod(SCRIPT_FILE, 0o755)
        
        self.configurar_neofetch()
        
        self.status_label.setText("Salvo!")
        
        reply = qtw.QMessageBox.question(
            self, "Ativar",
            "Deseja ativar para usar 'neofetch' diretamente com a foto?",
            qtw.QMessageBox.StandardButton.Yes | qtw.QMessageBox.StandardButton.No
        )
        
        if reply == qtw.QMessageBox.StandardButton.Yes:
            self.ativar_no_shell()
    
    def configurar_neofetch(self):
        if not os.path.exists(NEOFETCH_CONF):
            return
        
        with open(NEOFETCH_CONF, 'r') as f:
            lines = f.readlines()
        
        with open(NEOFETCH_CONF, 'w') as f:
            for line in lines:
                if line.startswith('ascii_distro='):
                    f.write('ascii_distro="off"\n')
                elif line.startswith('image_backend='):
                    f.write('image_backend="kitty"\n')
                elif line.startswith('image_source='):
                    f.write('image_source="/tmp/neofetch_bg.png"\n')
                elif line.startswith('image_size='):
                    f.write(f'image_size="{self.width_spin.value()}px"\n')
                else:
                    f.write(line)
        
        subprocess.run(['bash', SCRIPT_FILE], capture_output=True)
    
    def ativar_no_shell(self):
        script = '''#!/bin/bash
# Executa script de fundo e depois neofetch
if [ -f ~/.config/neofetch_fundo/apply.sh ]; then
    bash ~/.config/neofetch_fundo/apply.sh
fi
neofetch
'''
        
        wrapper = os.path.expanduser("~/.config/neofetch_fundo/run.sh")
        with open(wrapper, 'w') as f:
            f.write(script)
        os.chmod(wrapper, 0o755)
        
        shell_rc = os.path.expanduser("~/.zshrc")
        if os.environ.get('ZSH_VERSION'):
            shell_rc = os.path.expanduser("~/.zshrc")
        elif os.environ.get('BASH_VERSION'):
            shell_rc = os.path.expanduser("~/.bashrc")
        else:
            shell_rc = os.path.expanduser("~/.profile")
        
        marker = "# Neofetch Fundo"
        
        lines = []
        if os.path.exists(shell_rc):
            skip = False
            for line in open(shell_rc):
                if marker in line:
                    skip = True
                    continue
                if skip and line.strip() == '':
                    continue
                if skip and not line.startswith('#') and 'neofetch_fundo' not in line:
                    skip = False
                if not skip:
                    lines.append(line)
        
        lines.append(f'\n{marker}\n')
        lines.append('alias neofetch="bash ~/.config/neofetch_fundo/run.sh"\n')
        
        with open(shell_rc, 'w') as f:
            f.writelines(lines)
        
        self.status_label.setText("OK! Use 'neofetch' no terminal.")

if __name__ == "__main__":
    app = qtw.QApplication(sys.argv)
    window = NeofetchApp()
    window.show()
    sys.exit(app.exec())
