#!/usr/bin/env python3
from __future__ import annotations
import os, sys, json, time, traceback, subprocess, tempfile, shutil
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUT = Path('/tmp/kitty_debug')
OUT.mkdir(parents=True, exist_ok=True)
LOG = OUT / 'debug.log.jsonl'
# limpa log anterior para summary não acumular runs velhos
LOG.write_text('')

def log(event: str, **data):
    row = {'ts': datetime.now().isoformat(timespec='seconds'), 'event': event, **data}
    with LOG.open('a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')
    print(('OK  ' if data.get('ok', True) else 'FAIL') + f' [{event}] ' + (data.get('detail','') or ''))
    return row

def check(name, cond, **kw):
    return log('check', name=name, ok=bool(cond), **kw)

def section(name):
    print(f'\n== {name} ==')
    log('section', name=name)

# ---------- 1) static/module checks ----------
section('module_imports')
try:
    from kitty_bg.terminal_tweaks import (
        default_terminal_settings, render_terminal_block, apply_terminal_settings,
        remove_prompt_block, prompt_presets, build_ps1, command_statuses,
        detect_hook_state, apply_hook_block,
    )
    from kitty_bg.config import load_config, save_config
    check('imports', True, detail='terminal_tweaks+config importados')
except Exception as e:
    check('imports', False, detail=traceback.format_exc())
    sys.exit(1)

# ---------- 2) block generation matrix ----------
section('block_generation')
presets = prompt_presets()
check('presets>=8', len(presets) >= 8, detail=f'count={len(presets)} names={[p.name for p in presets]}')

# every preset renders
for p in presets:
    s = default_terminal_settings(); s['prompt_preset']=p.id; s['use_starship']=False
    b = render_terminal_block(s)
    ok = 'kitty_fundo_terminal' in b and 'PS1=' in b
    check(f'preset_render.{p.id}', ok, detail=f'len={len(b)}')

# starship mode
s = default_terminal_settings(); s['use_starship']=True
b = render_terminal_block(s)
check('starship_block_has_starship', 'starship init bash' in b, detail='starship presente')
check('starship_block_no_hard_ps1_override', "PS1=''" not in b)

# starship off should not contain starship init
s = default_terminal_settings(); s['use_starship']=False; s['prompt_preset']='default'
b = render_terminal_block(s)
check('no_starship_when_off', 'starship init bash' not in b)

# name/emoji/color applied in non-starship mode
s = default_terminal_settings(); s.update({'use_starship':False,'prompt_preset':'default','prompt_name':'CAS','prompt_emoji':'🚀','prompt_color':'36'})
b = render_terminal_block(s)
check('name_applied', 'CAS@' in b, detail='CAS@ no PS1')
check('emoji_applied', '🚀' in b)
check('color_applied', '36m' in b)

# when starship ON, PS1 custom is fallback only (documented behavior) - but this is the confusion source
s = default_terminal_settings(); s.update({'use_starship':True,'prompt_name':'CAS','prompt_emoji':'🚀'})
b = render_terminal_block(s)
check('starship_on_contains_fallback_ps1', "PS1='" in b, detail='fallback existe')
check('starship_on_still_runs_starship', 'starship init bash' in b, detail='starship domina (BUG UX se usuario nao percebe)')

# modules toggles
s = default_terminal_settings(); s.update({'sudo_emoji':True,'pkg_emoji':True,'git_emoji':True,'docker_emoji':True,'cmd_not_found_fun':True,'aliases_pack':True,'git_aliases':True,'extract_alias':True,'history_pack':True,'completion_pack':True,'safety_confirm':True})
b = render_terminal_block(s)
needles = ['sudo()', 'pacman()', 'git()', 'docker()', 'command_not_found_handle', "alias ll=", "alias gs=", 'extract()', 'HISTSIZE', 'bash_completion', "alias rm='rm -i'"]
for n in needles:
    check(f'module_contains.{n[:20]}', n in b)

# off means absent
s = default_terminal_settings(); s.update({'sudo_emoji':False,'pkg_emoji':False,'git_emoji':False,'docker_emoji':False,'cmd_not_found_fun':False,'aliases_pack':False,'git_aliases':False,'extract_alias':False,'history_pack':False,'completion_pack':False,'safety_confirm':False})
b = render_terminal_block(s)
for n in ['sudo()', 'pacman()', 'git()', 'docker()', 'command_not_found_handle', "alias ll=", "alias gs=", 'extract()']:
    check(f'module_absent.{n[:20]}', n not in b)

# ---------- 3) syntax + interactive load ----------
section('bash_syntax_and_load')
cases = [
    ('default', {'use_starship':False,'prompt_preset':'default'}),
    ('powerline', {'use_starship':False,'prompt_preset':'powerline_simple','prompt_name':'CAS','prompt_emoji':'🚀'}),
    ('starship', {'use_starship':True,'prompt_preset':'default'}),
    ('git_status', {'use_starship':False,'prompt_preset':'git_status','prompt_show_git':True,'prompt_show_exit':True}),
    ('all_modules', {'use_starship':False,'prompt_preset':'two_line','prompt_name':'CAS','prompt_emoji':'🔥','sudo_emoji':True,'pkg_emoji':True,'git_emoji':True,'docker_emoji':True,'cmd_not_found_fun':True,'aliases_pack':True,'git_aliases':True,'extract_alias':True,'history_pack':True}),
]
for name, over in cases:
    s = default_terminal_settings(); s.update(over)
    b = render_terminal_block(s)
    with tempfile.NamedTemporaryFile('w', delete=False, suffix='.sh') as f:
        f.write(b); p=f.name
    r = subprocess.run(['bash','-n',p], capture_output=True, text=True)
    check(f'bash_syntax.{name}', r.returncode==0, detail=(r.stderr.strip()[:200] or 'ok'))
    # interactive load
    r2 = subprocess.run(['bash','--noprofile','--norc','-i','-c', f'source {p}; echo __PS1_SET__=${{PS1:+yes}}; echo __PC__=${{PROMPT_COMMAND:-none}}; alias ll 2>/dev/null|head -1; type command_not_found_handle 2>/dev/null|head -1'], capture_output=True, text=True, timeout=10)
    out = r2.stdout + r2.stderr
    check(f'interactive_load.{name}', '__PS1_SET__=yes' in out, detail=out[-250:])
    os.unlink(p)

# ---------- 4) apply/remove on temp rc ----------
section('apply_remove')
with tempfile.TemporaryDirectory() as td:
    rc = Path(td)/'.bashrc'
    rc.write_text('# original\nexport KEEP=1\n')
    s = default_terminal_settings(); s.update({'use_starship':False,'prompt_preset':'powerline_simple','prompt_name':'CAS','prompt_emoji':'🚀','sudo_emoji':True})
    res = apply_terminal_settings(rc, s)
    content = rc.read_text()
    check('apply_ok', res.get('ok') is True, detail=str(res))
    check('apply_keeps_original', 'export KEEP=1' in content)
    check('apply_has_block', 'kitty_fundo_terminal' in content)
    check('apply_no_old_block', 'kitty_fundo_prompt' not in content)
    res2 = remove_prompt_block(rc)
    content2 = rc.read_text()
    check('remove_ok', res2.get('action')=='removed', detail=str(res2))
    check('remove_clean', 'kitty_fundo_terminal' not in content2)
    check('remove_keeps_original', 'export KEEP=1' in content2)

# ---------- 5) real config diagnosis ----------
section('real_config_diagnosis')
cfg_path = Path.home()/'.config/kitty_fundo/config.json'
if cfg_path.exists():
    cfg = json.loads(cfg_path.read_text())
    t = cfg.get('terminal',{})
    us = t.get('use_starship')
    check('real_config_use_starship_is_false?', us == False, detail=f'use_starship={us} preset={t.get("prompt_preset")} name={t.get("prompt_name")} emoji={t.get("prompt_emoji")} (se True, PS1 custom fica escondido pelo Starship)')
    # check bashrc actual block
    bashrc = Path.home()/'.bashrc'
    if bashrc.exists():
        btxt = bashrc.read_text(errors='ignore')
        has_starship = 'eval "$(starship init bash)"' in btxt
        check('real_bashrc_has_starship_init', not has_starship, detail=f'starship_init_present={has_starship} (se presente, domina prompt)')
        has_block = 'kitty_fundo_terminal' in btxt
        check('real_bashrc_has_managed_block', has_block, detail=f'has_block={has_block}')
else:
    check('real_config_exists', False, detail='sem config.json')

# ---------- 5b) idempotency / repeated apply (corruption) ----------
section('idempotency_repeated_apply')
with tempfile.TemporaryDirectory() as td:
    rc = Path(td)/'.bashrc'
    rc.write_text('# original\nexport KEEP=1\n# user line\nalias myalias="echo hi"\n')
    s = default_terminal_settings(); s.update({'use_starship':False,'prompt_preset':'two_line','prompt_name':'CAS','prompt_emoji':'🚀','prompt_color':'32','sudo_emoji':True,'pkg_emoji':True,'git_emoji':True,'aliases_pack':True})
    # apply 10 times
    for i in range(10):
        res = apply_terminal_settings(rc, s)
    content = rc.read_text()
    # only one block
    count_start = content.count('# >>> kitty_fundo_terminal >>>')
    count_end = content.count('# <<< kitty_fundo_terminal <<<')
    check('repeated_apply_single_block', count_start == 1 and count_end == 1, detail=f'start={count_start} end={count_end}')
    check('repeated_apply_no_old_block', 'kitty_fundo_prompt' not in content)
    check('repeated_apply_keeps_original', 'export KEEP=1' in content and 'alias myalias=' in content)
    # bash syntax after 10 applies
    r = subprocess.run(['bash','-n',str(rc)], capture_output=True,text=True)
    check('repeated_apply_bash_syntax', r.returncode==0, detail=r.stderr[:200])
    # switch preset repeatedly
    for preset in ['default','powerline_simple','two_line','git_status','minimal_arrow','retro_box']:
        s2 = dict(s); s2['prompt_preset']=preset
        apply_terminal_settings(rc, s2)
    content2 = rc.read_text()
    check('preset_switch_single_block', content2.count('# >>> kitty_fundo_terminal >>>')==1, detail=f"count={content2.count('# >>> kitty_fundo_terminal >>>')}")
    r = subprocess.run(['bash','-n',str(rc)], capture_output=True,text=True)
    check('preset_switch_bash_syntax', r.returncode==0, detail=r.stderr[:200])
    # toggle starship on/off repeatedly
    for i in range(6):
        s2 = dict(s); s2['use_starship'] = (i % 2 == 0)
        apply_terminal_settings(rc, s2)
    content3 = rc.read_text()
    check('starship_toggle_single_block', content3.count('# >>> kitty_fundo_terminal >>>')==1)
    r = subprocess.run(['bash','-n',str(rc)], capture_output=True,text=True)
    check('starship_toggle_bash_syntax', r.returncode==0, detail=r.stderr[:200])
    # no duplication of alias/function defs
    check('no_duplicate_sudo_func', content3.count('sudo() {') <= 1, detail=f"count={content3.count('sudo() {')}")
    check('no_duplicate_prompt_block', content3.count('PROMPT_COMMAND=__kf_prompt') <= 1, detail=f"count={content3.count('PROMPT_COMMAND=__kf_prompt')}")

# ---------- 5d) apply every preset (1..N) like user would ----------
section('apply_every_preset_real')
with tempfile.TemporaryDirectory() as td:
    rc = Path(td)/'.bashrc'
    rc.write_text('# base\nexport PATH=$PATH:/usr/bin\n')
    presets = prompt_presets()
    for i, p in enumerate(presets, start=1):
        s = default_terminal_settings()
        s.update({'use_starship':False,'prompt_preset':p.id,'prompt_name':'CAS','prompt_emoji':'🚀','prompt_color':'32','sudo_emoji':True,'pkg_emoji':True})
        res = apply_terminal_settings(rc, s)
        content = rc.read_text()
        ok = res.get('ok') and 'kitty_fundo_terminal' in content and content.count('# >>> kitty_fundo_terminal >>>')==1
        syntax = subprocess.run(['bash','-n',str(rc)], capture_output=True,text=True)
        # interactive source test
        r2 = subprocess.run(['bash','--noprofile','--norc','-i','-c', f'source {rc}; echo __OK__'], capture_output=True,text=True,timeout=10)
        loaded = '__OK__' in (r2.stdout + r2.stderr)
        check(f'preset_{i}_{p.id}_apply', ok, detail=f'name={p.name} action={res.get("action")}')
        check(f'preset_{i}_{p.id}_syntax', syntax.returncode==0, detail=syntax.stderr[:120])
        check(f'preset_{i}_{p.id}_loads', loaded, detail=(r2.stdout+r2.stderr)[-120:])

# ---------- 5e) "função 9" explicit test (user asked) ----------
section('funcao_9_preset_9')
with tempfile.TemporaryDirectory() as td:
    rc = Path(td)/'.bashrc'
    rc.write_text('# original\n')
    presets = prompt_presets()
    idx = 8 if len(presets) >= 9 else len(presets)-1
    p = presets[idx]
    s = default_terminal_settings()
    s.update({'use_starship':False,'prompt_preset':p.id,'prompt_name':'CAS','prompt_emoji':'😎','prompt_color':'35','prompt_bold':True,'prompt_italic':False,'sudo_emoji':True,'pkg_emoji':True,'git_emoji':True,'cmd_not_found_fun':True,'aliases_pack':True,'git_aliases':True})
    res = apply_terminal_settings(rc, s)
    content = rc.read_text()
    check('funcao_9_aplicou', res.get('ok') and 'kitty_fundo_terminal' in content, detail=f'preset={p.name}')
    check('funcao_9_syntax', subprocess.run(['bash','-n',str(rc)],capture_output=True).returncode==0)
    r2 = subprocess.run(['bash','--noprofile','--norc','-i','-c', f'source {rc}; alias gs 2>/dev/null|head -1; type command_not_found_handle 2>/dev/null|head -1; echo __END__'], capture_output=True,text=True,timeout=10)
    out = r2.stdout+r2.stderr
    check('funcao_9_alias_ok', 'alias gs' in out, detail=out[-200:])
    check('funcao_9_handler_ok', 'command_not_found_handle' in out, detail=out[-200:])
    check('funcao_9_no_starship', 'starship init' not in content)

# ---------- 5c) mixed old+new block cleanup ----------
section('old_block_migration')
with tempfile.TemporaryDirectory() as td:
    rc = Path(td)/'.bashrc'
    rc.write_text('export A=1\n\n# >>> kitty_fundo_prompt >>>\nPS1="old"\n# <<< kitty_fundo_prompt <<<\n\nexport B=2\n')
    s = default_terminal_settings(); s.update({'use_starship':False,'prompt_preset':'default','prompt_name':'X'})
    res = apply_terminal_settings(rc, s)
    content = rc.read_text()
    check('migrates_old_block', '# >>> kitty_fundo_prompt >>>' not in content)
    check('has_new_block', '# >>> kitty_fundo_terminal >>>' in content)
    check('keeps_A_B', 'export A=1' in content and 'export B=2' in content)
    check('migration_bash_syntax', subprocess.run(['bash','-n',str(rc)],capture_output=True).returncode==0)

# ---------- 6) GUI layout / screenshots ----------
section('gui_layout')
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([sys.argv[0], '-platform', 'offscreen'])
# load MainWindow
ns = {'__file__': str(ROOT/'kitty_fundo_app.py'), '__name__': 'kitty_fundo_app_test', '__package__': None}
code = (ROOT/'kitty_fundo_app.py').read_text()
code = code.replace("if __name__ == '__main__':\n    main()\n", "if False:\n    pass\n")
exec(compile(code, str(ROOT/'kitty_fundo_app.py'), 'exec'), ns)
W = ns['MainWindow']
w = W()
w.show(); app.processEvents()

def grab(name):
    p = OUT / f'{name}.png'
    w.grab().save(str(p))
    log('screenshot', path=str(p), ok=True)
    return p

sizes = [('normal',1360,900), ('small',900,620), ('narrow',760,560)]
for name, Wd, Ht in sizes:
    w.resize(Wd,Ht); app.processEvents(); time.sleep(0.1); app.processEvents()
    grab(f'config_{name}')
    # check overlap on config tab
    try:
        w.tabs.setCurrentIndex(0); app.processEvents()
        # find preview label and folder input
        preview = getattr(w, 'preview', None)
        folder = getattr(w, 'folder_input', None)
        if preview and folder:
            pr = preview.geometry()
            fr = folder.geometry()
            # map to window
            pr_top = preview.mapTo(w, preview.rect().topLeft()).y()
            fr_bottom = folder.mapTo(w, folder.rect().bottomLeft()).y()
            overlap = pr_top < fr_bottom - 10
            check(f'config_layout_no_overlap_{name}', not overlap, detail=f'folder_bottom={fr_bottom} preview_top={pr_top} overlap={overlap} size={Wd}x{Ht}')
            # preview visible size
            check(f'config_preview_has_height_{name}', pr.height() >= 80, detail=f'preview_h={pr.height()}')
    except Exception as e:
        check(f'config_layout_check_{name}', False, detail=traceback.format_exc()[:300])

# terminal tab
for i in range(w.tabs.count()):
    if w.tabs.tabText(i)=='Terminal': w.tabs.setCurrentIndex(i)
app.processEvents(); grab('terminal_normal')
w.resize(900,620); app.processEvents(); grab('terminal_small')

# minimize/maximize stress
for name, Wd, Ht in [('minimized_like', 640, 420), ('maximized_like', 1600, 1000), ('tiny', 520, 360)]:
    w.resize(Wd,Ht); app.processEvents(); time.sleep(0.05); app.processEvents()
    grab(f'size_{name}')
    w.tabs.setCurrentIndex(0); app.processEvents()
    preview = getattr(w,'preview',None)
    if preview:
        check(f'preview_visible_{name}', preview.height() >= 80, detail=f'h={preview.height()} size={Wd}x{Ht}')
        check(f'preview_not_too_tall_{name}', preview.height() <= 400, detail=f'h={preview.height()}')
    # no negative geometry
    check(f'window_renders_{name}', w.width() > 100 and w.height() > 100, detail=f'{w.width()}x{w.height()}')

# check starship warning visibility / prompt controls present
try:
    check('gui_has_prompt_name', hasattr(w,'prompt_name'))
    check('gui_has_prompt_emoji', hasattr(w,'prompt_emoji'))
    check('gui_has_prompt_preset', hasattr(w,'prompt_preset'))
    check('gui_has_starship_toggle', hasattr(w,'prompt_use_starship'))
    check('gui_has_color', hasattr(w,'prompt_color'))
    # check state loaded
    # deve refletir config real (agora false após correção)
    from kitty_bg.config import load_config as _lc
    _cfg = _lc()
    _expected = bool((_cfg.terminal or {}).get('use_starship', False))
    check('gui_starship_checked_matches_config', w.prompt_use_starship.isChecked() == _expected, detail=f'checked={w.prompt_use_starship.isChecked()} expected={_expected} (reflete config real)')
except Exception as e:
    check('gui_controls', False, detail=str(e))

# simulate: user selects preset but starship is on -> should warn/auto-disable
try:
    w.prompt_use_starship.setChecked(True); app.processEvents()
    w.prompt_preset.setCurrentIndex(1); app.processEvents()  # change preset
    starship_still_on = w.prompt_use_starship.isChecked()
    check('changing_preset_disables_starship?', not starship_still_on, detail=f'starship_still_on={starship_still_on} (BUG UX: usuário muda preset mas starship continua dominando)')
except Exception as e:
    check('preset_starship_interaction', False, detail=str(e))

w.close(); app.quit()

# ---------- summary ----------
checks = []
# read back
for line in LOG.read_text(errors='ignore').splitlines():
    try:
        row = json.loads(line)
        if row.get('event')=='check': checks.append(row)
    except Exception:
        pass
fails = [c for c in checks if not c.get('ok')]
summary = {'total': len(checks), 'ok': len(checks)-len(fails), 'fail': len(fails), 'fails': fails[:40]}
(OUT/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
print(f"\n== SUMMARY ==\n{summary['ok']}/{summary['total']} ok  fail={summary['fail']}")
for f in fails[:20]:
    print(' -', f['name'], ':', f.get('detail','')[:180])
print('REPORT=', OUT/'summary.json')
sys.exit(0 if summary['fail']==0 else 2)
