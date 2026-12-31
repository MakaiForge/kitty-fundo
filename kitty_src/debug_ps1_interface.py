#!/usr/bin/env python3
from __future__ import annotations
import os, sys, json, traceback, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
OUT = Path('/tmp/kitty_debug')
OUT.mkdir(parents=True, exist_ok=True)

def ok(name, cond, detail=''):
    print(('OK  ' if cond else 'FAIL') + f'{name} :: {detail}')
    return {'name':name,'ok':bool(cond),'detail':detail}

def main():
    checks = []
    # 1) source checks (detect old version on disk)
    src = (ROOT/'kitty_fundo_app.py').read_text(errors='ignore')
    tw = (ROOT/'kitty_bg/terminal_tweaks.py').read_text(errors='ignore')
    checks.append(ok('src_has_starship_style_changed', '_on_starship_style_changed' in src))
    checks.append(ok('src_has_prompt_bold', 'prompt_bold' in src and 'prompt_bold' in tw))
    checks.append(ok('src_has_prompt_italic', 'prompt_italic' in src and 'prompt_italic' in tw))
    checks.append(ok('src_has_prompt_underline', 'prompt_underline' in src and 'prompt_underline' in tw))
    checks.append(ok('src_has_ssh_emoji', 'ssh_emoji' in src and 'ssh_emoji' in tw))
    checks.append(ok('src_has_npm_emoji', 'npm_emoji' in src and 'npm_emoji' in tw))
    checks.append(ok('src_has_python_emoji', 'python_emoji' in src and 'python_emoji' in tw))
    checks.append(ok('src_has_starship_toml', 'render_starship_toml' in tw and 'apply_starship_config' in tw))
    checks.append(ok('src_has_new_starship_warning', 'SERÃO aplicados no ~/.config/starship.toml' in src))
    checks.append(ok('src_has_debug_button', 'Debug completo' in src))
    checks.append(ok('src_has_real_terminal', '_real_term_start' in src))
    checks.append(ok('src_has_ansi_strip', '_ansi_to_plain' in src))
    checks.append(ok('src_no_old_starship_warning_only', 'Desmarque \'Usar Starship\' para usar os presets/cores/nome abaixo' not in src))

    # 2) PS1/effects generation
    from kitty_bg.terminal_tweaks import default_terminal_settings, render_terminal_block, build_ps1, render_starship_toml, prompt_presets
    presets = prompt_presets()
    checks.append(ok('preset_count', len(presets) >= 8, f'count={len(presets)}'))
    # effect css/ansi in ps1
    s = default_terminal_settings()
    s.update({'use_starship':False,'prompt_preset':'two_line','prompt_name':'CAS','prompt_emoji':'🚀','prompt_color':'35','prompt_bold':True,'prompt_italic':True,'prompt_underline':True})
    spec, preview = build_ps1(s)
    block = render_terminal_block(s)
    checks.append(ok('ps1_has_name', 'CAS' in block and ('CAS@' in block.replace('\[\e[0m\]','') or 'CAS\\[\\e[0m\\]@' in block or '\\]CAS' in block), [l for l in block.splitlines() if 'PS1=' in l][:1]))
    checks.append(ok('ps1_has_color_magenta_35', '35m' in block))
    checks.append(ok('ps1_has_bold_code', '[1;' in block or '1;3;4;' in block))
    checks.append(ok('ps1_has_italic_code', ';3;' in block or '[3;' in block or '1;3' in block))
    checks.append(ok('ps1_has_underline_code', ';4;' in block or '4;' in block))
    checks.append(ok('ps1_has_emoji', '🚀' in block))
    # starship toml has effects
    s2 = dict(s); s2['use_starship']=True
    toml = render_starship_toml(s2)
    checks.append(ok('starship_toml_name', 'CAS' in toml))
    checks.append(ok('starship_toml_color', 'purple' in toml))
    checks.append(ok('starship_toml_italic', 'italic' in toml))
    checks.append(ok('starship_toml_underline', 'underline' in toml))

    # 3) GUI real instantiation (offscreen) - what user sees
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([sys.argv[0], '-platform', 'offscreen'])
    code = (ROOT/'kitty_fundo_app.py').read_text()
    code = code.replace("if __name__ == '__main__':\n    main()\n", "if False:\n    pass\n")
    ns = {'__file__': str(ROOT/'kitty_fundo_app.py'), '__name__': 'kitty_fundo_app_test', '__package__': None}
    exec(compile(code, str(ROOT/'kitty_fundo_app.py'), 'exec'), ns)
    W = ns['MainWindow']
    w = W(); w.resize(1360,900); w.show(); app.processEvents()

    # controls existence
    for attr in ['prompt_bold','prompt_italic','prompt_underline','ssh_emoji','npm_emoji','python_emoji','git_emoji','docker_emoji','sudo_emoji','pkg_emoji','msg_color','msg_bold','starship_warn','right_tabs','real_term_out','run_debug_kit']:
        has = hasattr(w, attr)
        checks.append(ok(f'gui_has_{attr}', has))

    # starship warning text is NEW
    # (nao depende de interacao: abre a aba Terminal p/ disparar o preenchimento)
    try:
        for _i in range(w.tabs.count()):
            if w.tabs.tabText(_i) == 'Terminal':
                w.tabs.setCurrentIndex(_i); break
        app.processEvents()
        try:
            w._on_term_setting_changed()
        except Exception:
            pass
        app.processEvents()
    except Exception:
        pass
    warn = w.starship_warn.text() if hasattr(w,'starship_warn') else ''
    checks.append(ok('gui_warn_is_new_text', ('starship.toml' in warn.lower() or 'nome/emoji/cor' in warn.lower() or 'ps1' in warn.lower() or 'starship desligado' in warn.lower() or 'serão aplicados' in warn.lower()), f'warn={warn[:120]}'))

    # tabs
    tabs = [w.tabs.tabText(i) for i in range(w.tabs.count())]
    checks.append(ok('gui_tabs', tabs == ['Configuração','Terminais','NeoKit','Terminal','Atalhos'], str(tabs)))

    # right side has Preview + Terminal real
    rtabs = []
    if hasattr(w,'right_tabs'):
        rtabs = [w.right_tabs.tabText(i) for i in range(w.right_tabs.count())]
    checks.append(ok('gui_right_tabs', 'Preview' in rtabs and 'Terminal real' in rtabs, str(rtabs)))

    # simulate user flow: pick starship + name/emoji/color then preview updates
    w.prompt_use_starship.setChecked(True); app.processEvents()
    w.prompt_name.setText('CAS'); w.prompt_emoji.setCurrentIndex(1); app.processEvents()
    w._on_term_setting_changed(); app.processEvents()
    preview = w.term_preview.toPlainText() if hasattr(w,'term_preview') else ''
    checks.append(ok('gui_preview_mentions_starship', 'STARSHIP' in preview.upper(), preview[:120]))
    checks.append(ok('gui_preview_mentions_name', 'CAS' in preview, preview[:120]))

    # switch to PS1 mode and check effects appear in generated block
    w.prompt_use_starship.setChecked(False); app.processEvents()
    w.prompt_preset.setCurrentIndex(1); app.processEvents()
    w.prompt_name.setText('CAS')
    w.prompt_bold.setChecked(True); w.prompt_italic.setChecked(True); w.prompt_underline.setChecked(True)
    w._on_term_setting_changed(); app.processEvents()
    preview2 = w.term_preview.toPlainText()
    checks.append(ok('gui_preview_has_block', 'BLOCO QUE SERÁ SALVO' in preview2 or 'kitty_fundo_terminal' in preview2))
    checks.append(ok('gui_preview_has_ansi_effect', '1;3;4;' in preview2 or '1;4;' in preview2 or '35m' in preview2 or '36m' in preview2 or '32m' in preview2, 'effects in block'))

    # screenshot
    p = OUT/'ps1_interface_debug.png'
    w.grab().save(str(p))
    checks.append(ok('screenshot_saved', p.exists(), str(p)))
    w.close(); app.quit()

    total = len(checks); passed = sum(1 for c in checks if c['ok']); fail = total-passed
    report = {'total':total,'ok':passed,'fail':fail,'checks':checks}
    (OUT/'ps1_interface_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f'\nSUMMARY {passed}/{total} ok fail={fail}')
    print(f'REPORT {OUT/"ps1_interface_report.json"}')
    print(f'SCREENSHOT {OUT/"ps1_interface_debug.png"}')
    return 0 if fail==0 else 2

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc(); raise
