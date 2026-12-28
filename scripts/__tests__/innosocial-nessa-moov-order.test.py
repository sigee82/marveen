#!/usr/bin/env python3
"""innosocial-nessa.py: a video with its moov box after the mdat stops before ssh (Nova 37586).

  python3 scripts/__tests__/innosocial-nessa-moov-order.test.py

Posts 1816 (2026-12-16) and 1856 (2026-12-28) stayed drafts: the server moves such a moov to the front, so the md5 read
back differed. The videos here are made by ffmpeg. main() runs whole, in both modes, with the vault key read and the
ssh call replaced by a recorder: nothing leaves the machine.
"""
import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import os
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import types

ITT = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(ITT), 'innosocial-nessa.py')
if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
    sys.exit('FAIL: ffmpeg and ffprobe are needed, nothing was tested')

spec = importlib.util.spec_from_file_location('innosocial_nessa', TOOL)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

TMP = os.path.realpath(tempfile.mkdtemp(prefix='nessa-moov-teszt-'))
PKG = os.path.join(TMP, "csomag Zoe's")   # a space and a quote: the printed command must survive the shell
os.makedirs(PKG)
m.NESSA_DIR = TMP + '/'
m.LOG = os.path.join(TMP, 'state', 'log')
m.szovegkapu = lambda *a: None
WHEN = (datetime.datetime.now() + datetime.timedelta(days=2)).strftime('%Y-%m-%d %H:%M:%S')

ok = bad = 0
real_run = subprocess.run
sent = []


def fake_run(cmd, *a, **k):
    if cmd[0] in ('ffprobe', 'ffmpeg'):
        return real_run(cmd, *a, **k)
    sent.append((cmd[0], k['stdin'].read() if cmd[0] == 'ssh' else ''))
    return types.SimpleNamespace(returncode=0, stderr='', stdout='DRY-RUN OK\nhttps://app.innoworx.hu/r/teszt\n')


m.subprocess = types.SimpleNamespace(run=fake_run)


def check(name, cond, info=''):
    global ok, bad
    ok, bad = (ok + 1, bad) if cond else (ok, bad + 1)
    print(('OK   ' if cond else 'FAIL ') + name + ('' if cond else f'  {info}'))


def path(n):
    return os.path.join(PKG, n)


def video(name, front):
    real_run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc=size=180x320:rate=10:duration=5', '-pix_fmt', 'yuv420p',
              *(['-movflags', '+faststart'] if front else []), path(name)], check=True)


def post(**k):
    return {'platform': 'instagram', 'post_type': 'reel', 'scheduled_at_local': WHEN, 'text': 'szoveg', **k}


def run(posts, *flags):
    """(what main() stopped with or None, its return code, which commands were called)"""
    sent.clear()
    with open(path('posztok.json'), 'w', encoding='utf-8') as f:
        json.dump({'client_id': m.CLIENT, 'meta_account_id': m.ACCOUNT, 'status': 'pending_review', 'posts': posts}, f)
    sys.argv = ['innosocial-nessa.py', PKG, *flags]
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            return None, m.main(), [c for c, _ in sent]
        except SystemExit as e:
            return str(e.code), None, [c for c, _ in sent]


for ext in ('mp4', 'mov'):
    video(f'hatul.{ext}', False)
    video(f'elol.{ext}', True)
    check(f'{ext} fixtures: moov last / first', (m.moov_first(path(f'hatul.{ext}')), m.moov_first(path(f'elol.{ext}'))) == (False, True))
    before = hashlib.sha256(open(path(f'hatul.{ext}'), 'rb').read()).hexdigest()
    for flags in (['--proba'], []):
        mode = flags[0] if flags else 'real run'
        err, _, calls = run([post(video=f'hatul.{ext}')], *flags)
        check(f'{ext}, moov last, {mode}: stops, no key read, no ssh', err is not None and 'moov' in err and calls == [], (err, calls))
        err, rc, calls = run([post(video=f'elol.{ext}')], *flags)
        check(f'{ext}, moov first, {mode}: runs as before', (err, rc, calls) == (None, 0, ['node', 'ssh']), (err, rc, calls))
    err, _, _ = run([post(video=f'hatul.{ext}')], '--proba')
    check(f'{ext}: the file is not touched, no new file', hashlib.sha256(open(path(f'hatul.{ext}'), 'rb').read()).hexdigest() == before
          and not os.path.exists(path(f'hatul-faststart.{ext}')))
    cmd = next(line.strip() for line in err.splitlines() if line.strip().startswith('ffmpeg '))
    real_run(shlex.split(cmd), check=True, capture_output=True, stdin=subprocess.DEVNULL)
    check(f'{ext}: the printed command makes a file that passes', run([post(video=f'hatul-faststart.{ext}')], '--proba') == (None, 0, ['node', 'ssh']))

real_run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=red:size=180x320', '-frames:v', '1', path('kep.png')], check=True)
check('a picture post is not affected', run([post(post_type='single_image', images=['kep.png'])], '--proba') == (None, 0, ['node', 'ssh']))
check('a Reel with a cover is not affected', run([post(video='elol.mp4', cover='kep.png')], '--proba') == (None, 0, ['node', 'ssh']))
err, _, calls = run([post(video='elol.mp4'), post(platform='facebook', post_type='video', video='hatul.mp4'),
                     post(platform='instagram', post_type='story', video='hatul.mov')])
check('every bad video is listed at once, with its post number', calls == [] and '2. poszt: hatul.mp4' in err and '3. poszt: hatul.mov' in err and err.count('ffmpeg ') == 2, err)

# box shapes ffmpeg does not write here
box = lambda t, n=8: struct.pack('>I4s', 8 + n, t) + b'\0' * n
big = lambda t, n=8: struct.pack('>I4sQ', 1, t, 16 + n) + b'\0' * n
to_end = lambda t, n=8: struct.pack('>I4s', 0, t) + b'\0' * n
for name, data, want in [('64-bit mdat, moov last', box(b'ftyp') + big(b'mdat') + box(b'moov'), False),
                         ('mdat to the end of the file', box(b'ftyp') + box(b'moov') + to_end(b'mdat'), True),
                         ('no moov', box(b'ftyp') + box(b'mdat'), None), ('not a box stream', b'not a video at all', None),
                         ('cut short', box(b'ftyp') + struct.pack('>I4s', 900, b'mdat'), None), ('empty', b'', None)]:
    with open(path('nyers.bin'), 'wb') as f:
        f.write(data)
    check(f'boxes: {name} -> {want}', m.moov_first(path('nyers.bin')) is want, m.moov_first(path('nyers.bin')))

shutil.rmtree(TMP)
print(f'\n{ok} ok, {bad} fail')
sys.exit(1 if bad else 0)
