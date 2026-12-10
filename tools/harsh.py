"""Measure power in PEQ cut bands; heuristic thresholds require listening.
Usage: python -m tools.harsh INPUT.wav --peq examples/peq.txt"""
from pathlib import Path
import argparse, json, math, os, subprocess
import numpy as np
from scipy.signal import welch
A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SR = 48000
SHARP_DB, WATCH_DB = (-20.0, -25.0)
VERDICT_BAND = 8000

def load(path, start=None, dur=None):
    cmd = ['ffmpeg', '-v', 'error'] + (['-ss', str(start)] if start is not None else []) + (['-t', str(dur)] if dur else [])
    raw = subprocess.run(cmd + ['-i', path, '-ac', '2', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).astype(float)

def peq_cuts(path):
    out = []
    for line in open(path, encoding='utf-8'):
        p = line.split()
        if len(p) > 11 and p[0] == 'Filter' and (p[2] == 'ON') and (p[3] == 'PK') and (float(p[8]) < 0):
            fc, g, q = (float(p[5]), float(p[8]), float(p[11]))
            bw = 2 / math.log(2) * math.asinh(1 / (2 * q))
            out.append((fc, g, q, fc / 2 ** (bw / 2), fc * 2 ** (bw / 2)))
    return out

def shares(x, cuts):
    n = int(0.05 * SR)
    m = len(x) // n
    if m == 0:
        raise ValueError('shorter than 50 ms')
    fr = x[:m * n].reshape(m, n, 2)
    rms = 10 * np.log10((fr ** 2).mean(axis=(1, 2)) + 1e-20)
    keep = fr[rms > rms.max() - 30].reshape(-1, 2)
    f, p = welch(keep, fs=SR, nperseg=min(4096, len(keep)), axis=0)
    p = p.sum(axis=1)
    tot = p[(f >= 50) & (f <= 20000)].sum()
    return [10 * math.log10(max(p[(f >= lo) & (f <= hi)].sum(), 1e-30) / max(tot, 1e-30)) for *_, lo, hi in cuts]

def verdict(share8k):
    return '可能刺' if share8k > SHARP_DB else '留意' if share8k > WATCH_DB else '正常'

def audio_for(arg, start, dur, catalog):
    if os.path.exists(arg):
        return (arg, load(arg, start, dur))
    cat = json.loads(Path(catalog).read_text(encoding='utf-8'))
    src = next((s for s in cat['sources'] if s['id'] == arg), None)
    if not src:
        raise SystemExit('not a file or a catalog id: {0}'.format(arg))
    sp = src['spans'][0]
    L = sp['end'] - sp['start']
    path = os.path.join(os.path.dirname(os.path.abspath(catalog)), src['file'])
    return ('{0} ({1})'.format(arg, sp['tool']), np.concatenate([load(path, sp['start'] + L * k / 7, 20) for k in range(1, 7)]))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('clips', nargs='+')
    ap.add_argument('--peq', required=True)
    ap.add_argument('--catalog', default='examples/catalog.json')
    ap.add_argument('--start', type=float)
    ap.add_argument('--dur', type=float)
    a = ap.parse_args()
    cuts = peq_cuts(a.peq)
    vi = next((i for i, c in enumerate(cuts) if c[0] == VERDICT_BAND), None)
    print("band share of power, dB, by the PEQ's cuts: " + ' | '.join(('{0:g}k {1:+g}'.format(fc / 1000, g) for fc, g, *_ in cuts)))
    for arg in a.clips:
        name, x = audio_for(arg, a.start, a.dur, a.catalog)
        s = shares(x, cuts)
        print('{0:4}  {1}: '.format(verdict(s[vi]) if vi is not None else 'n/a', name) + ' | '.join(('{0:.1f}'.format(v) for v in s)))
if __name__ == '__main__':
    main()
