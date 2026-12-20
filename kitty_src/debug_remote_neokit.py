#!/usr/bin/env python3
from __future__ import annotations
import json, os, subprocess, sys, tempfile, shlex
from pathlib import Path

OUT = Path('/tmp/kitty_debug'); OUT.mkdir(parents=True, exist_ok=True)

def ssh_run(host: str, user: str, password: str, remote_cmd: str, timeout: int = 30) -> dict:
    # usa expect para ssh com senha
    exp = r'''
set timeout %d
set cmd [lindex $argv 0]
spawn ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=10 %s@%s $cmd
expect {
  "password:" { send "%s\r"; exp_continue }
  eof { }
  timeout { puts "__TIMEOUT__"; exit 2 }
}
catch {wait} result
exit [lindex $result 3]
''' % (timeout, user, host, password.replace('\\','\\\\').replace('"','\\"'))
    with tempfile.NamedTemporaryFile('w', suffix='.exp', delete=False) as f:
        f.write(exp)
        exp_path = f.name
    try:
        r = subprocess.run(['expect', exp_path, remote_cmd], capture_output=True, text=True, timeout=timeout+10)
        out = r.stdout
        # remove banner expect/spawn/password
        lines = []
        skip = True
        for line in out.splitlines():
            if line.startswith('spawn '): continue
            if "Warning: Permanently added" in line: continue
            if "password:" in line.lower(): continue
            if line.strip() == '': 
                # keep maybe
                pass
            lines.append(line)
        clean = '\n'.join(lines).strip()
        return {'ok': r.returncode == 0, 'rc': r.returncode, 'out': clean, 'raw': out[-4000:]}
    finally:
        try: os.unlink(exp_path)
        except Exception: pass


def main():
    host = sys.argv[1] if len(sys.argv) > 1 else '192.168.5.20'
    user = sys.argv[2] if len(sys.argv) > 2 else 'cas'
    password = sys.argv[3] if len(sys.argv) > 3 else 'cas'
    report = {'host': host, 'user': user, 'checks': []}

    def chk(name, ok, detail=''):
        report['checks'].append({'name': name, 'ok': bool(ok), 'detail': detail})
        print(('OK  ' if ok else 'FAIL') + f'{name} :: {detail[:300]}')
        return ok

    # 1 conexão
    r = ssh_run(host, user, password, "echo CONNECTED; hostname; echo HOME=$HOME")
    chk('ssh_connect', 'CONNECTED' in r['out'], r['out'][:200])

    # 2 bashrc hooks
    r = ssh_run(host, user, password, "bash -lc 'grep -n \"Kitty Fundo\\|kitty_fundo_terminal\\|neokit\" ~/.bashrc'")
    out = r['out']
    hook_lines = [l for l in out.splitlines() if 'kitty_fundo_cli.py' in l or 'Kitty Fundo' in l or 'kitty_fundo_terminal' in l or 'neokit' in l]
    has_neokit_call = any("neokit" in l.lower() and "kitty_fundo_cli.py" in l and "register" not in l and "apply" not in l for l in out.splitlines())
    register_calls = sum(1 for l in out.splitlines() if 'kitty_fundo_cli.py" register --quiet' in l)
    hook_markers = sum(1 for l in out.splitlines() if l.strip().startswith('# Kitty Fundo (python)'))
    chk('bashrc_has_hook_block', ('kitty_fundo_terminal' in out) or ('Kitty Fundo' in out), f'hook_markers={hook_markers} register_calls={register_calls}')
    chk('bashrc_hook_calls_neokit', has_neokit_call, 'nenhum hook chama neokit' if not has_neokit_call else 'ok')
    chk('bashrc_no_duplicate_hooks', register_calls <= 1, f'register_hooks_count={register_calls} (duplicado)' if register_calls > 1 else f'register_hooks_count={register_calls}')

    # 3 binários
    r = ssh_run(host, user, password, "bash -lc 'echo NEOKIT=$(which neokit 2>/dev/null || echo NONE); echo KFUNDO=$(which kitty-fundo 2>/dev/null || echo NONE); echo LOCALBIN=$(ls ~/.local/bin/neokit ~/.local/bin/kitty-fundo 2>/dev/null || echo NONE)'")
    out = r['out']
    chk('neokit_in_path', 'NEOKIT=NONE' not in out and 'NEOKIT=' in out, out)
    chk('kitty_fundo_launcher_in_path', 'KFUNDO=NONE' not in out and 'KFUNDO=' in out, out)

    # 4 kitty env / files
    r = ssh_run(host, user, password, "bash -lc 'echo KITTY=$(which kitty 2>/dev/null || echo NONE); echo KITTEN=$(which kitten 2>/dev/null || echo NONE); python3 -c \"from PIL import Image; print(\\\"PIL=OK\\\")\" 2>/dev/null || echo PIL=NONE; echo MAGICK=$(which magick 2>/dev/null || echo NONE); echo CFG=$(test -f ~/.config/kitty_fundo/config.json && echo yes || echo no)'")
    out = r['out']
    chk('kitty_installed', 'KITTY=NONE' not in out and 'KITTY=' in out, out)
    chk('kitten_installed', 'KITTEN=NONE' not in out and 'KITTEN=' in out, out)
    chk('pil_installed', 'PIL=OK' in out, out)
    chk('config_exists', 'CFG=yes' in out, out)

    # 5 config conflicts
    r = ssh_run(host, user, password, "bash -lc 'cat ~/.config/kitty_fundo/config.json'")
    out = r['out']
    try:
        # extract json from output
        jstart = out.find('{')
        jend = out.rfind('}')
        cfg = json.loads(out[jstart:jend+1]) if jstart>=0 and jend>jstart else {}
    except Exception:
        cfg = {}
    term = cfg.get('terminal', {}) or {}
    use_starship = bool(term.get('use_starship'))
    preset = term.get('prompt_preset')
    welcome = term.get('welcome')
    size = cfg.get('neofetch_size')
    chk('config_readable', bool(cfg), f'keys={list(cfg.keys())[:8]}')
    chk('neokit_welcome_enabled', welcome == 'neokit', f'welcome={welcome}')
    chk('neofetch_size_set', bool(size), f'neofetch_size={size}')
    chk('no_starship_preset_conflict', not (use_starship and preset and preset != 'default'), f'use_starship={use_starship} preset={preset} (Starship domina e ignora preset PS1)' if (use_starship and preset and preset != 'default') else f'use_starship={use_starship} preset={preset}')

    # 6 neokit command works
    r = ssh_run(host, user, password, "bash -lc 'cd ~ && python3 ~/kitty/kitty_fundo_cli.py neokit --no-image 2>&1 | tail -2'", timeout=20)
    out = r['out']
    chk('neokit_cli_runs_no_image', r['rc'] == 0 and ('\x1b[' in out or 'CPU' in out or 'OS' in out or 'cas' in out.lower()), out[:200])

    # 7 simulate interactive shell (does neokit run?)
    r = ssh_run(host, user, password, "bash -lc \"env -i HOME=$HOME USER=$USER TERM=xterm-kitty KITTY_PID=999999 bash -ic 'type neokit 2>&1 | tail -1; echo ---; alias | grep kfundo | tail -1' 2>&1 | tail -10\"", timeout=20)
    out = r['out']
    chk('interactive_shell_has_neokit_command', 'not found' not in out.lower().split('---')[0], out[:250])
    chk('interactive_shell_has_kitty_fundo_alias', 'kitty_fundo' in out or 'kfundo' in out, out[:250])

    # 8 hook code supports neokit
    r = ssh_run(host, user, password, "bash -lc 'grep -n \"run_neokit\" ~/kitty/kitty_bg/terminal_tweaks.py | head -5'")
    out = r['out']
    chk('remote_code_supports_hook_neokit', 'run_neokit' in out, out[:200])

    # 9 actual hook content
    r = ssh_run(host, user, password, "bash -lc 'grep -n \"Kitty Fundo\\|neokit\" ~/.bashrc | tail -40'")
    out = r['out']
    calls_neokit = any('neokit' in l.lower() and 'kitty_fundo_cli.py' in l and 'register' not in l and 'apply' not in l for l in out.splitlines())
    chk('hook_block_contains_neokit_call', calls_neokit, f'hook chama neokit={calls_neokit}. snippet:\n{out[:500]}')

    # 10 kitty sessions reais na VM
    r = ssh_run(host, user, password, "bash -lc 'echo ===PIDS===; pgrep -af kitty | head -10; echo ===SOCKS===; ls -la /tmp/kitty_fundo-*.sock 2>&1 | tail -10; echo ===DISP===; echo DISPLAY=${DISPLAY:-none} WAYLAND=${WAYLAND_DISPLAY:-none} XDG=${XDG_SESSION_TYPE:-none}'")
    out = r['out']
    has_kitty_proc = 'kitty' in out.lower()
    chk('kitty_process_running', has_kitty_proc, out[:500])

    # 11 teste neokit em PTY simulando kitty (verbose) - captura fallback/place
    remote_py = r'''
import os, pty, subprocess, select, time
cmd = ['python3', os.path.expanduser('~/kitty/kitty_fundo_cli.py'), 'neokit', '--verbose']
env = os.environ.copy()
env['KITTY_PID'] = str(os.getppid())
env['KITTY_WINDOW_ID'] = '1'
env['TERM'] = 'xterm-kitty'
master, slave = pty.openpty()
p = subprocess.Popen(cmd, stdin=slave, stdout=slave, stderr=slave, env=env, cwd=os.path.expanduser('~'))
os.close(slave)
out=b''; deadline=time.time()+8
while time.time()<deadline:
    r,_,_=select.select([master],[],[],0.2)
    if r:
        try:
            chunk=os.read(master,65536)
        except OSError:
            break
        if not chunk: break
        out+=chunk
    elif p.poll() is not None:
        while True:
            r,_,_=select.select([master],[],[],0.05)
            if not r: break
            try: out+=os.read(master,65536)
            except OSError: break
        break
try: p.wait(timeout=2)
except Exception: p.kill()
try: os.close(master)
except Exception: pass
text=out.decode('utf-8',errors='ignore')
print('RC='+str(p.returncode))
print('HAS_PLACE=' + str('--place=' in text))
print('HAS_FALLBACK=' + str('fallback' in text.lower()))
print('HAS_SIDE=' + str('side image=' in text.lower()))
print('HAS_ERRO=' + str('[neokit] erro' in text.lower() or 'traceback' in text.lower()))
for line in text.splitlines():
    ll=line.lower()
    if 'neokit' in ll or 'place' in ll or 'fallback' in ll or 'side' in ll or 'erro' in ll:
        print('LINE:'+line[:300])
print('LEN='+str(len(text)))
'''
    import base64 as _b64
    b = _b64.b64encode(remote_py.encode()).decode()
    r = ssh_run(host, user, password, f"bash -lc 'echo {b} | base64 -d | python3'", timeout=35)
    out = r['out']
    chk('neokit_pty_verbose_runs', 'RC=' in out, out[:500])
    chk('neokit_uses_place_or_side', ('HAS_PLACE=True' in out) or ('HAS_SIDE=True' in out), out[:500])
    chk('neokit_no_fallback', 'HAS_FALLBACK=False' in out, out[:500])

    # 12 tamanho real da imagem renderizada/resized
    remote_py2 = r'''
from pathlib import Path
from kitty_bg.config import load_config
from kitty_bg.neokit import _resize_for_display
cfg = load_config()
p=Path(cfg.pasta)
imgs=[x for x in p.iterdir() if x.suffix.lower() in ('.jpg','.jpeg','.png','.webp')] if p.exists() else []
img = imgs[0] if imgs else None
print('IMG=', img.name if img else None)
print('SIZE_CFG=', cfg.neofetch_size)
if img:
    out=_resize_for_display(img, cfg)
    print('OUT=', out)
    try:
        from PIL import Image
        im=Image.open(out)
        print('OUT_SIZE=', im.size)
        im2=Image.open(img)
        print('ORIG_SIZE=', im2.size)
    except Exception as e:
        print('PIL_ERR=', e)
'''
    import base64 as _b64
    b2 = _b64.b64encode(remote_py2.encode()).decode()
    r = ssh_run(host, user, password, f"bash -lc 'cd ~/kitty && echo {b2} | base64 -d | python3'", timeout=35)
    out = r['out']
    import re as _re
    m = _re.search(r'OUT_SIZE=\s*\((\d+),\s*(\d+)\)', out)
    chk('neokit_resize_outputs_file', 'OUT_SIZE=' in out, out[:500])
    if m:
        w,h = int(m.group(1)), int(m.group(2))
        chk('neokit_resize_reasonable', w <= 900 and h <= 700, f'output={w}x{h} size_cfg={(out.split("SIZE_CFG=")[-1].splitlines()[0].strip() if "SIZE_CFG=" in out else "?")}')
    else:
        chk('neokit_resize_reasonable', False, f'no size parsed: {out[:200]}')

    # 13 checa se display gráfico existe (para saber se kitty gráfico está disponível)
    r = ssh_run(host, user, password, "bash -lc 'echo DISPLAY=${DISPLAY:-none}; echo WAYLAND=${WAYLAND_DISPLAY:-none}; echo XDG=${XDG_SESSION_TYPE:-none}; loginctl show-session $(loginctl list-sessions --no-legend 2>/dev/null | awk \"{print \\$1; exit}\") -p Type -p Name -p Display 2>/dev/null | head -10'")
    out = r['out']
    chk('remote_has_graphical_session', ('x11' in out.lower() or 'wayland' in out.lower() or 'DISPLAY=:' in out), out[:400])

    report['summary'] = {
        'total': len(report['checks']),
        'ok': sum(1 for c in report['checks'] if c['ok']),
        'fail': sum(1 for c in report['checks'] if not c['ok']),
    }
    report_path = OUT / f'remote_neokit_{host.replace(".","_")}.json'
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\nSUMMARY {report['summary']['ok']}/{report['summary']['total']} ok fail={report['summary']['fail']}")
    print(f"REPORT {report_path}")
    return 0 if report['summary']['fail'] == 0 else 2

if __name__ == '__main__':
    raise SystemExit(main())
