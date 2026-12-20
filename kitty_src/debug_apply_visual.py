#!/usr/bin/env python3
from __future__ import annotations
import os, sys, json, subprocess, tempfile, pty, select, time, signal
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
OUT = Path('/tmp/kitty_debug'); OUT.mkdir(parents=True, exist_ok=True)

def capture_pty_prompt(rc_path: Path) -> str:
    """Abre bash interativo em PTY, source rc, captura saída com ANSI."""
    master, slave = pty.openpty()
    env = os.environ.copy()
    env['TERM'] = 'xterm-256color'
    env['HOME'] = str(Path.home())
    env['PS1'] = 'BEFORE> '  # will be overridden by source
    # use a temp HOME? no, we want to test real rc file; but safer use bash --rcfile
    cmd = ['bash', '--noprofile', '--rcfile', str(rc_path), '-i']
    proc = subprocess.Popen(cmd, stdin=slave, stdout=slave, stderr=slave, env=env, close_fds=True)
    os.close(slave)
    out = b''
    deadline = time.time() + 4.0
    try:
        # wait a bit for prompt
        while time.time() < deadline:
            r, _, _ = select.select([master], [], [], 0.2)
            if r:
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                out += chunk
                # once we see a prompt-like output after source, give a small extra read
                if len(out) > 10:
                    # read a bit more
                    time.sleep(0.2)
                    while True:
                        r2, _, _ = select.select([master], [], [], 0.1)
                        if not r2: break
                        try:
                            chunk2 = os.read(master, 65536)
                        except OSError:
                            break
                        if not chunk2: break
                        out += chunk2
                    break
        # send exit
        try:
            os.write(master, b'exit\n')
        except OSError:
            pass
    finally:
        try: os.close(master)
        except Exception: pass
        try: proc.terminate()
        except Exception: pass
        try: proc.wait(timeout=2)
        except Exception:
            try: proc.kill()
            except Exception: pass
    return out.decode('utf-8', errors='ignore')


def has_ansi(s: str) -> bool:
    return '\x1b[' in s or '\\e[' in s


def visible_len(s: str) -> int:
    import re
    t = re.sub(r'\x1b\[[0-9;?]*[ -/]*[@-~]', '', s)
    t = re.sub(r'\x1b\][^\x07]*(?:\x07|\x1b\\)', '', t)
    return len(t.strip())


def main():
    from kitty_bg.terminal_tweaks import prompt_presets, default_terminal_settings, render_terminal_block, apply_terminal_settings, build_ps1

    presets = prompt_presets()
    results = []
    print(f'Temas: {len(presets)}')
    for i, p in enumerate(presets, start=1):
        s = default_terminal_settings()
        s.update({
            'use_starship': False,
            'prompt_preset': p.id,
            'prompt_name': 'CAS',
            'prompt_emoji': '🚀',
            'prompt_color': '32',
            'prompt_bold': True,
            'prompt_dim': False,
            'prompt_italic': False,
            'prompt_underline': False,
            'prompt_strike': False,
            'prompt_show_git': False,
            'prompt_show_exit': False,
            'prompt_show_time': False,
            'prompt_two_line': False,
        })
        block = render_terminal_block(s)
        spec, preview = build_ps1(s)
        # apply to temp rc
        with tempfile.TemporaryDirectory() as td:
            rc = Path(td)/'.bashrc'
            rc.write_text('# test base\nexport KEEP=1\n', encoding='utf-8')
            res = apply_terminal_settings(rc, s)
            content = rc.read_text(encoding='utf-8', errors='ignore')
            applied = bool(res.get('ok')) and 'kitty_fundo_terminal' in content
            # capture real PTY prompt
            pty_out = capture_pty_prompt(rc)
        # checks
        has_ansi_codes = ('\\e[' in block) or ('\x1b[' in pty_out)
        pty_has_ansi = '\x1b[' in pty_out
        pty_has_cas = ('CAS' in pty_out) or ('cas' in pty_out.lower())
        pty_has_prompt = len(pty_out.strip()) > 0
        # the prompt should appear in pty output (the visual prompt)
        # check for emoji or some distinctive part
        emoji_ok = '🚀' in pty_out or '🚀' in block
        ok = applied and has_ansi_codes and pty_has_prompt and pty_has_cas
        row = {
            'n': i, 'id': p.id, 'name': p.name,
            'applied': applied,
            'block_has_ansi': ('\\e[' in block),
            'pty_has_ansi': pty_has_ansi,
            'pty_has_cas': pty_has_cas,
            'pty_len': len(pty_out),
            'pty_visible_len': visible_len(pty_out),
            'ok': ok,
            'pty_tail': pty_out[-200:].replace('\x1b', '\\x1b'),
        }
        results.append(row)
        mark = 'OK ' if ok else 'BAD'
        print(f"{mark} {i:02d}. {p.id:20s} {p.name:35s} ansi={pty_has_ansi} cas={pty_has_cas} len={len(pty_out)}")
        if not ok:
            print('    ->', {k:v for k,v in row.items() if k not in ('name','pty_tail')})

    passed = sum(1 for r in results if r['ok'])
    report = {'total': len(results), 'ok': passed, 'fail': len(results)-passed, 'results': results}
    (OUT/'apply_visual_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\nSUMMARY {passed}/{len(results)} ok fail={len(results)-passed}')
    print(f'REPORT {OUT/"apply_visual_report.json"}')
    return 0 if passed == len(results) else 2

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc(); raise
