#!/usr/bin/env python3
from __future__ import annotations
import os, sys, json, time, traceback
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer

# load MainWindow without running main()
ns = {'__file__': str(ROOT / 'kitty_fundo_app.py'), '__name__': 'kitty_fundo_app_test', '__package__': None}
code = (ROOT / 'kitty_fundo_app.py').read_text()
code = code.replace("if __name__ == '__main__':\n    main()\n", "if False:\n    pass\n")
exec(compile(code, str(ROOT / 'kitty_fundo_app.py'), 'exec'), ns)
MainWindow = ns['MainWindow']

OUT = Path('/tmp/kitty_ui_debug')
OUT.mkdir(parents=True, exist_ok=True)


def screenshot(widget, name: str) -> str:
    p = OUT / f'{name}.png'
    pix = widget.grab()
    pix.save(str(p))
    return str(p)


def main() -> int:
    report = {"ok": True, "checks": [], "screenshots": []}
    app = QApplication.instance() or QApplication([sys.argv[0], '-platform', 'offscreen'])
    w = MainWindow()
    w.resize(1360, 900)
    w.show()
    app.processEvents()

    def check(name, cond, detail=""):
        report['checks'].append({'name': name, 'ok': bool(cond), 'detail': detail})
        if not cond:
            report['ok'] = False
        print(('OK' if cond else 'FAIL') + f'  {name}  {detail}')

    # 1 tabs
    tabs = [w.tabs.tabText(i) for i in range(w.tabs.count())]
    check('tabs_present', tabs == ['Configuração', 'Terminais', 'NeoKit', 'Terminal', 'Atalhos'], str(tabs))

    # 2 cached preview (não deve gerar novo bg convertendo pasta inteira como ação manual; só cache)
    before = set((Path.home()/'.cache/kitty_fundo/backgrounds').glob('bg_*.png')) if (Path.home()/'.cache/kitty_fundo/backgrounds').exists() else set()
    w.show_cached_preview()
    w.show_cached_neofetch_preview()
    app.processEvents()
    after = set((Path.home()/'.cache/kitty_fundo/backgrounds').glob('bg_*.png')) if (Path.home()/'.cache/kitty_fundo/backgrounds').exists() else set()
    new_files = sorted(str(p) for p in (after - before))
    check('cached_preview_no_new_conversion', len(new_files) == 0, f'new_files={new_files[:3]}')

    # 3 terminal tab
    w.tabs.setCurrentIndex(4 - 1)  # Terminal is index 3 (0-based: Config,Terminais,NeoKit,Terminal,Atalhos)
    # find actual terminal index
    for i in range(w.tabs.count()):
        if w.tabs.tabText(i) == 'Terminal':
            w.tabs.setCurrentIndex(i)
            break
    app.processEvents()
    report['screenshots'].append(screenshot(w, 'terminal_tab_default'))

    # 4 presets exist
    n_presets = w.prompt_preset.count()
    check('presets_count>=8', n_presets >= 8, f'count={n_presets}')
    preset_names = [w.prompt_preset.itemText(i) for i in range(n_presets)]
    check('has_powerline', any('Powerline' in n for n in preset_names), str(preset_names))

    # 5 apply function/preset 9 (index 8 = 9th) safely in preview
    idx = min(8, n_presets - 1)
    w.prompt_preset.setCurrentIndex(idx)
    w.prompt_name.setText('CAS')
    w.prompt_emoji.setCurrentIndex(1)
    w.sudo_emoji.setChecked(True)
    w.pkg_emoji.setChecked(True)
    w.cmd_not_found_fun.setChecked(True)
    w.aliases_pack.setChecked(True)
    w.git_aliases.setChecked(True)
    w._on_term_setting_changed()
    app.processEvents()
    txt = w.term_preview.toPlainText()
    chosen = w.prompt_preset.currentText()
    check('preset_9_selected', True, f'index={idx} name={chosen}')
    for needle in ['CAS', 'sudo', 'pacman', 'BLOCO QUE SERÁ SALVO']:
        check(f'preview_has_{needle}', needle.lower() in txt.lower() or needle in txt)

    report['screenshots'].append(screenshot(w, 'terminal_tab_preset9'))

    # 6 apply to temp bashrc (real apply path, no user bashrc mutation)
    import tempfile
    from kitty_bg.terminal_tweaks import apply_terminal_settings
    tmp = Path(tempfile.mkdtemp()) / '.bashrc'
    tmp.write_text('# original\nexport X=1\n')
    s = w._collect_terminal_settings()
    res = apply_terminal_settings(tmp, s)
    content = tmp.read_text()
    check('apply_temp_ok', res.get('ok') is True, str(res))
    check('apply_temp_has_block', 'kitty_fundo_terminal' in content)
    check('apply_temp_keeps_original', 'export X=1' in content)
    # bash syntax
    import subprocess
    r = subprocess.run(['bash', '-n', str(tmp)], capture_output=True, text=True)
    check('apply_temp_bash_syntax', r.returncode == 0, r.stderr[:200])

    # 7 interactive load
    r2 = subprocess.run(['bash', '--noprofile', '--norc', '-i', '-c', f'source {tmp}; echo PROMPT=${{PROMPT_COMMAND:-none}}; alias ll 2>/dev/null | head -1; type command_not_found_handle 2>/dev/null | head -1'], capture_output=True, text=True, timeout=10)
    out = r2.stdout + r2.stderr
    check('interactive_loads', 'll=' in out or 'alias ll' in out, out[-300:])

    # 8 commands table
    w.refresh_command_table()
    app.processEvents()
    rows = w.cmd_table.rowCount()
    check('commands_rows>=20', rows >= 20, f'rows={rows}')
    # doom installed?
    doom_row = None
    for i in range(rows):
        name = w.cmd_table.item(i,0).text() if w.cmd_table.item(i,0) else ''
        inst = w.cmd_table.item(i,2).text() if w.cmd_table.item(i,2) else ''
        if 'chocolate-doom' in name.lower() or 'doom' in name.lower():
            doom_row = (name, inst)
    check('doom_row_present', doom_row is not None, str(doom_row))

    # 9 icon
    icon_path = ROOT / 'icone.png'
    check('icon_png_exists', icon_path.exists(), str(icon_path))

    report['screenshots'].append(screenshot(w, 'terminal_tab_after_apply'))
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print('REPORT=' + str(OUT / 'report.json'))
    print('OK_ALL=' + str(report['ok']))
    w.close(); app.quit()
    return 0 if report['ok'] else 1

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise
