#!/usr/bin/env python3
from __future__ import annotations
import os, sys, json, subprocess, tempfile, traceback
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
OUT = Path('/tmp/kitty_debug'); OUT.mkdir(parents=True, exist_ok=True)

def main():
    from kitty_bg.terminal_tweaks import prompt_presets, default_terminal_settings, render_terminal_block, apply_terminal_settings, build_ps1
    presets = prompt_presets()
    results = []
    print(f'Temas encontrados: {len(presets)}')
    for i, p in enumerate(presets, start=1):
        s = default_terminal_settings()
        s.update({
            'use_starship': False,
            'prompt_preset': p.id,
            'prompt_name': 'CAS',
            'prompt_emoji': '🚀',
            'prompt_color': '32',
            'prompt_show_git': False,
            'prompt_show_exit': False,
            'prompt_show_time': False,
            'prompt_two_line': False,
        })
        # 1 render
        block = render_terminal_block(s)
        spec, preview = build_ps1(s)
        has_block = 'kitty_fundo_terminal' in block
        has_ps1_or_prompt = ('PS1=' in block) or ('PROMPT_COMMAND=' in block)
        not_starship = 'starship init bash' not in block
        # 2 syntax
        with tempfile.NamedTemporaryFile('w', delete=False, suffix='.sh') as f:
            f.write(block); tmp=f.name
        syn = subprocess.run(['bash','-n',tmp], capture_output=True,text=True)
        os.unlink(tmp)
        # 3 apply to temp bashrc and verify
        with tempfile.TemporaryDirectory() as td:
            rc = Path(td)/'.bashrc'
            rc.write_text('# base\nexport KEEP=1\n')
            res = apply_terminal_settings(rc, s)
            content = rc.read_text()
            applied = res.get('ok') and ('kitty_fundo_terminal' in content)
            single = content.count('# >>> kitty_fundo_terminal >>>') == 1
            kept = 'export KEEP=1' in content
            starship_gone = 'starship init bash' not in content
            # 4 source in interactive bash
            r2 = subprocess.run(['bash','--noprofile','--norc','-i','-c', f'source {rc}; echo __PS1__=${{PS1:+set}}; echo __PC__=${{PROMPT_COMMAND:-none}}; echo __OK__'], capture_output=True,text=True,timeout=10)
            out = r2.stdout + r2.stderr
            loaded = '__OK__' in out
            ps1_set = '__PS1__=set' in out
        row = {
            'n': i, 'id': p.id, 'name': p.name,
            'render_ok': has_block and has_ps1_or_prompt and not_starship,
            'syntax_ok': syn.returncode==0,
            'apply_ok': bool(applied and single and kept and starship_gone),
            'loads_ok': bool(loaded and ps1_set),
            'preview': preview[:60],
        }
        row['ok'] = all([row['render_ok'], row['syntax_ok'], row['apply_ok'], row['loads_ok']])
        results.append(row)
        mark = 'OK ' if row['ok'] else 'BAD'
        print(f"{mark} {i:02d}. {p.id:20s} {p.name}")
        if not row['ok']:
            print('    ', {k:v for k,v in row.items() if k not in ('name','preview')})

    passed = sum(1 for r in results if r['ok'])
    report = {'total':len(results),'ok':passed,'fail':len(results)-passed,'results':results}
    (OUT/'themes_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f'\nSUMMARY {passed}/{len(results)} ok fail={len(results)-passed}')
    print(f'REPORT {OUT/"themes_report.json"}')
    return 0 if passed==len(results) else 2

if __name__=='__main__':
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc(); raise
