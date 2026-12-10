"""Measure stereo balance and label left/right/both/quiet segments.
Usage: python -m tools.sides INPUT.wav --json segments.json"""
import argparse, json, subprocess, sys
import numpy as np
SR = 48000

def decode(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '2', '-ar', str(SR), '-f', 'f32le', '-'], check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)

def features(x, win):
    n = int(SR * win)
    k = len(x) // n
    w = x[:k * n].reshape(k, n, 2)
    rms = np.sqrt((w ** 2).mean(axis=1)) + 1e-09
    db = 20 * np.log10(rms)
    l, r = (w[:, :, 0], w[:, :, 1])
    lc, rc = (l - l.mean(1, keepdims=True), r - r.mean(1, keepdims=True))
    corr = (lc * rc).sum(1) / (np.sqrt((lc ** 2).sum(1) * (rc ** 2).sum(1)) + 1e-12)
    mono = w.mean(axis=2)
    spec = np.abs(np.fft.rfft(mono * np.hanning(n), axis=1))
    freqs = np.fft.rfftfreq(n, 1 / SR)
    centroid = (spec * freqs).sum(1) / (spec.sum(1) + 1e-12)
    return (db[:, 0], db[:, 1], corr, centroid)

def smooth(v, k):
    if k <= 1:
        return v
    pad = np.pad(v, (k // 2, k - 1 - k // 2), mode='edge')
    return np.convolve(pad, np.ones(k) / k, mode='valid')

def label(ldb, rdb, win, side_db=10.0, keep_db=6.0, smooth_s=1.5, silence_db=-50.0, silence_s=2.0):
    k = max(1, int(smooth_s / win))
    raw = 10 * np.log10((10 ** (ldb / 10) + 10 ** (rdb / 10)) / 2)
    inactive = raw < silence_db
    quiet = np.zeros_like(inactive)
    i = 0
    while i < len(inactive):
        if inactive[i]:
            j = i
            while j < len(inactive) and inactive[j]:
                j += 1
            if (j - i) * win >= silence_s:
                quiet[i:j] = True
            i = j
        else:
            i += 1
    lp, rp = (smooth(10 ** (ldb / 10), k), smooth(10 ** (rdb / 10), k))
    bal = np.clip(10 * np.log10(lp) - 10 * np.log10(rp), -40, 40)
    lab = []
    cur = 'both'
    for q, b in zip(quiet, bal):
        if q:
            lab.append('quiet')
            continue
        if cur == 'L' and b < keep_db or (cur == 'R' and b > -keep_db):
            cur = 'both'
        if b > side_db:
            cur = 'L'
        elif b < -side_db:
            cur = 'R'
        lab.append(cur)
    return (np.array(lab), bal, raw, silence_db)

def segments(lab, win, mode_s=3.0, min_s=3.0):
    k = max(1, int(mode_s / win))
    names = sorted(set(lab))
    idx = np.array([names.index(v) for v in lab])
    filt = idx.copy()
    for i in range(len(idx)):
        a, b = (max(0, i - k // 2), min(len(idx), i + k // 2 + 1))
        filt[i] = np.bincount(idx[a:b], minlength=len(names)).argmax()
    runs = []
    for i, v in enumerate(filt):
        if runs and runs[-1][0] == names[v]:
            runs[-1][2] = i + 1
        elif runs and (i - runs[-1][1]) * win < min_s and (len(runs) > 1) and (runs[-2][0] == names[v]):
            prev = runs.pop()
            runs[-1][2] = i + 1
        else:
            runs.append([names[v], i, i + 1])
    out = []
    for r in runs:
        if out and ((r[2] - r[1]) * win < min_s or out[-1][0] == r[0]):
            out[-1][2] = r[2]
        else:
            out.append(r)
    return out

def ts(s):
    return '{0}:{1:04.1f}'.format(int(s // 60), s % 60)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('--win', type=float, default=0.5)
    ap.add_argument('--json')
    a = ap.parse_args()
    x = decode(a.path)
    ldb, rdb, corr, cen = features(x, a.win)
    lab, bal, level, floor = label(ldb, rdb, a.win)
    segs = segments(lab, a.win)
    out = []
    print('{0}  {1:.1f} min'.format(a.path, len(x) / SR / 60))
    for v, i, j in segs:
        sl = slice(i, j)
        act = level[sl] > floor
        row = {'side': v, 'start': round(i * a.win, 1), 'end': round(j * a.win, 1), 'bal_db': round(float(np.median(bal[sl][act])) if act.any() else 0.0, 1), 'level_db': round(float(np.percentile(level[sl], 90)), 1), 'corr': round(float(np.median(corr[sl][act])) if act.any() else 0.0, 2), 'centroid_hz': int(np.median(cen[sl][act])) if act.any() else 0}
        out.append(row)
        print('  {0:>7} – {1:>7}  {2:5}  bal {3:+6.1f}  lvl {4:6.1f}  corr {5:+.2f}  cen {6}'.format(ts(row['start']), ts(row['end']), v, row['bal_db'], row['level_db'], row['corr'], row['centroid_hz']))
    if a.json:
        json.dump({'path': a.path, 'win': a.win, 'floor': floor, 'segments': out, 'series': {'ldb': np.round(ldb, 1).tolist(), 'rdb': np.round(rdb, 1).tolist(), 'corr': np.round(corr, 2).tolist(), 'centroid': np.round(cen).astype(int).tolist()}}, open(a.json, 'w'))
if __name__ == '__main__':
    main()
