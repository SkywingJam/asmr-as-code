"""Group repeated waveforms in a shot index using cross-correlation.
Usage: python -m tools.shot_groups SHOTS.json --root ASSET_DIR --dry"""
from pathlib import Path
import argparse
import json
import os
import shutil
import sys
import time
import numpy as np
from asmr_as_code import mix
ap = argparse.ArgumentParser()
ap.add_argument('shots', help='shot index JSON')
ap.add_argument('--root', default='.', help='base directory for clip paths')
ap.add_argument('--link', type=float, default=0.3)
ap.add_argument('--unsure', type=float, default=0.2)
ap.add_argument('--dry', action='store_true')
a = ap.parse_args()
path = a.shots
shots = json.loads(Path(path).read_text(encoding='utf-8'))
br = shots['breath']

def wave(p):
    x = mix.load(os.path.join(a.root, p['file']))[:, 'LR'.index(p['side'])]
    return x - x.mean()

def corr(u, v):
    n = 1 << int(np.ceil(np.log2(len(u) + len(v))))
    r = np.fft.irfft(np.fft.rfft(u, n) * np.conj(np.fft.rfft(v, n)), n)
    return float(np.abs(r).max() / np.sqrt((u * u).sum() * (v * v).sum()))
E = [wave(p) for p in br]
n = len(br)
C = np.eye(n)
for i in range(n):
    for j in range(i + 1, n):
        C[i, j] = C[j, i] = corr(E[i], E[j])
parent = list(range(n))

def root(i):
    while parent[i] != i:
        i = parent[i]
    return i
for i in range(n):
    for j in range(i + 1, n):
        if C[i, j] >= a.link:
            parent[root(j)] = root(i)
names = {}
for i in range(n):
    names.setdefault(root(i), 'b%d' % (len(names) + 1))
name = lambda p: os.path.basename(p['file'])[:-4]
for i, p in enumerate(br):
    p['src'] = names[root(i)]
groups = {}
for p in br:
    groups.setdefault(p['src'], []).append(p)
for g, ps in groups.items():
    links = ['%s-%s %.2f' % (name(br[i]), name(br[j]), C[i, j]) for i in range(n) for j in range(i + 1, n) if br[i]['src'] == br[j]['src'] == g]
    print('%s: %s%s' % (g, ', '.join(('%s%s' % (name(p), ' (off)' if p.get('off') else '') for p in ps)), '  [' + '; '.join(links) + ']' if links else ''))
unsure = [(name(br[i]), name(br[j]), C[i, j]) for i in range(n) for j in range(i + 1, n) if a.unsure <= C[i, j] < a.link]
print('unsure (%.2f-%.2f): %s' % (a.unsure, a.link, ', '.join(('%s-%s %.2f' % u for u in unsure)) or 'none'))
other = sorted((C[i, j] for i in range(n) for j in range(i + 1, n) if br[i]['src'] != br[j]['src']))
print('across groups: highest %.2f' % (other[-1] if other else 0.0))
print('matrix:\n' + '\n'.join(('%-14s %s' % (name(br[i]), ' '.join(('%5.2f' % C[i, j] for j in range(n)))) for i in range(n))))
if not a.dry:
    bak = path + '.bak-' + time.strftime('%Y%m%d-%H%M%S')
    shutil.copyfile(path, bak)
    json.dump(shots, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('written; the file before it: %s' % bak)
