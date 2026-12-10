"""Synthesize drawer and chair sounds without recorded material.
Usage: python -m tools.thud_synth --out-dir examples/out"""
import argparse
import os
import wave
import numpy as np
from scipy.signal import butter, sosfilt
SR = 48000
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def band(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], btype='band', fs=SR, output='sos'), x)

def thud(f, dur, tau, rng):
    t = np.arange(int(dur * SR)) / SR
    f2 = f * (1 + rng.uniform(-0.05, 0.05))
    return np.sin(2 * np.pi * f2 * t) * np.exp(-t / tau) * (1 - np.exp(-t / 0.002))

def drawer(rng):
    slide_n = int(0.3 * SR)
    u = np.linspace(0, 1, slide_n)
    slide = band(rng.standard_normal(slide_n), 120, 700) * (0.15 + 0.85 * u ** 2) * 0.25
    hit = thud(95, 0.25, 0.045, rng)
    hit[:int(0.15 * SR)] += thud(170, 0.15, 0.025, rng) * 0.5
    knock = band(rng.standard_normal(int(0.03 * SR)), 300, 1200) * np.exp(-np.arange(int(0.03 * SR)) / (0.006 * SR)) * 0.6
    y = np.zeros(slide_n + len(hit))
    y[:slide_n] += slide
    y[slide_n:] += hit
    y[slide_n:slide_n + len(knock)] += knock
    return y

def chair(rng):
    n = int(0.5 * SR)
    t = np.arange(n) / SR
    judder = 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * np.cumsum(rng.uniform(18, 32, n)) / SR))
    env = np.sin(np.pi * np.clip(t / 0.5, 0, 1)) ** 0.7
    scrape = band(rng.standard_normal(n), 90, 500) * judder * env * 0.5
    y = np.zeros(n + int(0.3 * SR))
    y[:n] += scrape
    k = n - int(0.05 * SR)
    hit = thud(110, 0.3, 0.05, rng) * 0.7
    y[k:k + len(hit)] += hit[:len(y) - k]
    return y

def write(path, y):
    y = sosfilt(butter(2, 40, btype='high', fs=SR, output='sos'), y)
    y = y * (0.5 / np.abs(y).max())
    pad = np.zeros(int(0.05 * SR))
    y = np.concatenate([pad, y, pad, pad])
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((y * 32767).astype('<i2').tobytes())
    print('%s: %.2f s' % (path, len(y) / SR))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seed', type=int, default=3)
    ap.add_argument('--out-dir', default=os.path.join(ROOT, 'examples', 'out'))
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    os.makedirs(a.out_dir, exist_ok=True)
    write(os.path.join(a.out_dir, 'nextdoor-drawer.wav'), drawer(rng))
    write(os.path.join(a.out_dir, 'nextdoor-chair.wav'), chair(rng))
if __name__ == '__main__':
    main()
