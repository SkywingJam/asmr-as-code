"""Measure pitch activity, loudness and spectral centroid.
Usage: python -m tools.voicecheck INPUT.wav [...]"""
import subprocess, sys
import numpy as np
from asmr_as_code import loudness as pyln
SR = 44100

def load(p):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)

def measure(x):
    n, hop = (int(0.04 * SR), int(0.01 * SR))
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop]
    e = 10 * np.log10((frames ** 2).mean(1) + 1e-12)
    speech = e > e.max() - 35
    lo, hi = (int(0.0025 * SR), int(0.0125 * SR))
    v = 0
    cents = []
    for f in frames[speech]:
        f = (f - f.mean()) * np.hanning(n)
        ac = np.fft.irfft(np.abs(np.fft.rfft(f, 2 * n)) ** 2)[:n]
        if ac[0] > 0 and ac[lo:hi].max() / ac[0] > 0.5:
            v += 1
        s = np.abs(np.fft.rfft(f))
        fr = np.fft.rfftfreq(n, 1 / SR)
        cents.append((s * fr).sum() / (s.sum() + 1e-12))
    lufs = pyln.Meter(SR).integrated_loudness(x.astype(np.float64)) if len(x) > SR * 0.5 else float('nan')
    return dict(dur=len(x) / SR, voiced=v / max(1, speech.sum()), lufs=lufs, centroid=float(np.median(cents)))
if __name__ == '__main__':
    for p in sys.argv[1:]:
        m = measure(load(p))
        print('{0:24} dur {1:5.2f}s  voiced {2:4.0%}  {3:6.1f} LUFS  cen {4:5.0f} Hz'.format(p.split('/')[-1], m['dur'], m['voiced'], m['lufs'], m['centroid']))
