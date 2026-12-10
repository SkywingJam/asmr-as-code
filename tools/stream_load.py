"""Measure server/encoder CPU, RSS and successful HLS pulls on synthetic assets.
Usage: python -m tools.stream_load --phase-s 10 [--port 8001] [--json examples/out/load.json]
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

def get(url, timeout=10):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return (r.status, r.read())
    except Exception as ex:
        return (getattr(ex, 'code', 0), b'')

def post(base, cmd):
    req = urllib.request.Request(base + '/cmd', data=json.dumps(cmd).encode(), headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())

class Page:

    def __init__(self, base, mode, epoch):
        self.base, self.mode, self.epoch, self.on, self.seen, self.codes = (base, mode, epoch, True, set(), [])
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while self.on:
            code, body = get('%s/hls/%s/live.m3u8?e=%s' % (self.base, self.mode, self.epoch))
            self.codes.append(code)
            if code == 200:
                for name in re.findall('^(seg\\S+\\.ts)$', body.decode(), re.M):
                    if name not in self.seen:
                        self.seen.add(name)
                        get('%s/hls/%s/%s' % (self.base, self.mode, name))
            time.sleep(1.0)

    def stop(self):
        self.on = False

def cpu_s(pid):
    out = subprocess.run(['ps', '-o', 'time=', '-p', str(pid)], capture_output=True, text=True).stdout.strip()
    if not out:
        return None
    days = 0
    if '-' in out:
        d, out = out.split('-', 1)
        days = int(d)
    parts = [float(p) for p in out.split(':')]
    s = 0.0
    for p in parts:
        s = s * 60 + p
    return days * 86400 + s

def rss_mb(pid):
    out = subprocess.run(['ps', '-o', 'rss=', '-p', str(pid)], capture_output=True, text=True).stdout.strip()
    return round(int(out) / 1024, 1) if out else None

def children(pid):
    out = subprocess.run(['pgrep', '-P', str(pid)], capture_output=True, text=True).stdout.split()
    return [int(p) for p in out]

def measure(server_pid, seconds):
    procs = [server_pid] + children(server_pid)
    c0 = {p: cpu_s(p) for p in procs}
    t0 = time.time()
    time.sleep(seconds)
    wall = time.time() - t0
    out = {'server_cpu_pct': None, 'encoders_cpu_pct': [], 'server_rss_mb': rss_mb(server_pid), 'encoders_rss_mb': []}
    for p in procs:
        c1 = cpu_s(p)
        if c0.get(p) is None or c1 is None:
            continue
        pct = round(100 * (c1 - c0[p]) / wall, 1)
        if p == server_pid:
            out['server_cpu_pct'] = pct
        else:
            out['encoders_cpu_pct'].append(pct)
            out['encoders_rss_mb'].append(rss_mb(p))
    out['total_cpu_pct'] = round((out['server_cpu_pct'] or 0) + sum(out['encoders_cpu_pct']), 1)
    return out

def main():
    from pathlib import Path
    from .make_demo import generate
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8001)
    parser.add_argument('--phase-s', type=float, default=10)
    parser.add_argument('--json')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = root / 'examples' / 'out'
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='load-', dir=output) as folder:
        catalog = generate(Path(folder) / 'audio')
        config = Path(folder) / 'config.json'
        config.write_text(json.dumps({'server': {'catalog': str(catalog), 'state_dir': str(Path(folder) / 'state')}}))
        base = 'http://127.0.0.1:%d' % args.port
        page = None
        with open(Path(folder) / 'server.log', 'w') as log:
            process = subprocess.Popen([sys.executable, '-m', 'asmr_as_code.server', '--config', str(config), '--port', str(args.port)], cwd=root, stdout=log, stderr=subprocess.STDOUT)
            try:
                for _ in range(100):
                    status, raw = get(base + '/state', timeout=1)
                    if status == 200:
                        break
                    if process.poll() is not None:
                        raise RuntimeError('server exited before readiness')
                    time.sleep(0.1)
                else:
                    raise RuntimeError('server startup timed out')
                state = json.loads(raw)
                report = {'idle': measure(process.pid, min(args.phase_s, 3))}
                post(base, {'op': 'open', 'tool': 'keyboard', 'side': 'L'})
                page = Page(base, 'session', state['epoch'])
                deadline = time.monotonic() + 15
                while json.loads(get(base + '/state')[1])['session'] != 'live':
                    if time.monotonic() >= deadline:
                        raise RuntimeError('session did not become live')
                    time.sleep(0.2)
                report['live'] = measure(process.pid, args.phase_s)
                report['pulls'] = {'ok': page.codes.count(200), 'total': len(page.codes), 'segments': len(page.seen)}
                if not report['pulls']['ok'] or not page.seen:
                    raise RuntimeError('load check did not fetch an HLS segment')
                report['underruns'] = json.loads(get(base + '/state')[1])['underruns']
                post(base, {'op': 'end'})
            finally:
                if page:
                    page.stop()
                process.terminate()
                try:
                    process.wait(10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        text = json.dumps(report, indent=2)
        print(text)
        if args.json:
            Path(args.json).write_text(text + '\n')
if __name__ == '__main__':
    main()
