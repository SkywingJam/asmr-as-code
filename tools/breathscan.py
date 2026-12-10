"""Detect low-frequency breath candidates and report clean stretches.
Usage: python -m tools.breathscan INPUT.wav --min 10 [--segments sides.json]"""
from pathlib import Path
import argparse, json, os, subprocess
import numpy as np
SR = 48000

def load(p):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).astype(float)

def events(x):
    n = int(0.05 * SR)
    k = len(x) // n
    f = x[:k * n].reshape(k, n)
    S = np.abs(np.fft.rfft(f * np.hanning(n), axis=1)) + 1e-09
    fr = np.fft.rfftfreq(n, 1 / SR)
    cen = (S * fr).sum(1) / S.sum(1)
    db = 20 * np.log10(np.sqrt((f ** 2).mean(1)) + 1e-12)
    live = db > -70
    cand = (cen < 600) & live & (db > (np.percentile(db[live], 50) if live.any() else 0.0))
    ev, i = ([], 0)
    while i < k:
        if cand[i]:
            j = i
            while j < k and (cand[j] or (j + 1 < k and cand[j + 1])):
                j += 1
            if (j - i) * 0.05 >= 0.4:
                ev.append((i * 0.05, j * 0.05))
            i = j
        else:
            i += 1
    return (ev, len(x) / SR)

def side_at(segs, t):
    for s in segs:
        if s['start'] <= t < s['end']:
            return s['side']
    return '?'
if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('--segments', help='optional sides.py JSON')
    ap.add_argument('--min', type=float, default=40)
    a = ap.parse_args()
    ev, dur = events(load(a.path))
    vid = os.path.basename(a.path).split('.')[0]
    segs = json.loads(Path(a.segments).read_text(encoding='utf-8'))['segments'] if a.segments else []
    edges = [0.0] + [e for ev_ in ev for e in ev_] + [dur]
    clean = [(edges[i], edges[i + 1]) for i in range(0, len(edges), 2) if edges[i + 1] - edges[i] >= a.min]
    print('{0}: {1} events, {2:.1f}/min'.format(vid, len(ev), len(ev) / (dur / 60)))
    for s, e in clean:
        sides = sorted({side_at(segs, t) for t in np.arange(s, e, 2.0)} - {'quiet'})
        print('   clean {0}:{1:04.1f}–{2}:{3:04.1f} ({4:.0f}s) sides {5}'.format(int(s // 60), s % 60, int(e // 60), e % 60, e - s, sides))
