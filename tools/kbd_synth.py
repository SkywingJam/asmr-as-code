"""Synthesize laptop keyboard sounds with a deterministic random seed.
Usage: python -m tools.kbd_synth --seconds 40 --out examples/out/keyboard.wav"""
import argparse
import os
import wave
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve
SR = 48000
DRIVE = 4.0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def resonator(x, f, q):
    bw = f / q
    sos = butter(1, [max(20, f - bw / 2), min(SR / 2 - 100, f + bw / 2)], btype='band', fs=SR, output='sos')
    return sosfilt(sos, x)

class Keys:

    def __init__(self, rng):
        self.rng = rng
        self.modes = [(1150, 5, 0.9), (1900, 6, 1.0), (2850, 7, 0.75), (4100, 7, 0.4), (5600, 6, 0.18)]
        self.lp = butter(2, 6500, btype='low', fs=SR, output='sos')
        self.hp = butter(2, 500, btype='high', fs=SR, output='sos')

    def click(self, level, spread=0.04, down=1.0, dur=0.035, burst_ms=1.4):
        r = self.rng
        n = int(dur * SR)
        b = int(burst_ms / 1000 * SR)
        exc = np.zeros(n)
        exc[:b] = r.standard_normal(b) * np.exp(-np.arange(b) / (b / 3))
        y = np.zeros(n)
        for f, q, g in self.modes:
            f2 = f * down * (1 + r.uniform(-spread, spread))
            y += resonator(exc, f2, q) * g * (1 + r.uniform(-0.15, 0.15))
        y += exc * 0.25
        env = np.exp(-np.arange(n) / (0.006 * SR))
        y = y * env
        pk = np.abs(y).max() + 1e-12
        y = np.tanh(y / pk * DRIVE) / np.tanh(DRIVE) * pk
        return sosfilt(self.lp, sosfilt(self.hp, y)) * level

    def thump(self, level, f=200, dur=0.04):
        r = self.rng
        n = int(dur * SR)
        t = np.arange(n) / SR
        f2 = f * (1 + r.uniform(-0.08, 0.08))
        y = np.sin(2 * np.pi * f2 * t) * np.exp(-t / 0.007) * (1 - np.exp(-t / 0.0008))
        return y * level

    def stroke(self, kind='key'):
        r = self.rng
        lv = 10 ** (r.uniform(-1.5, 1.5) / 20)
        if kind == 'space':
            press = self.click(1.15 * lv, down=0.62, dur=0.05)
            rattle = self.click(0.45 * lv, down=0.7, dur=0.04)
            k = int(0.003 * SR)
            m = min(len(press) - k, len(rattle))
            press[k:k + m] += rattle[:m]
            press[:int(0.04 * SR)] += self.thump(0.16 * lv, f=150)[:int(0.04 * SR)]
            rel = self.click(0.22 * lv, down=0.75, dur=0.03)
        else:
            heavy = kind == 'enter'
            press = self.click((1.25 if heavy else 1.0) * lv, down=0.9 if heavy else 1.0)
            press[:int(0.035 * SR)] += self.thump((0.12 if heavy else 0.07) * lv, f=230 if heavy else 260)[:int(0.035 * SR)]
            rel = self.click(0.2 * lv, down=1.1, dur=0.025, burst_ms=0.8)
        return (press, rel, r.uniform(0.06, 0.12) * (1.2 if kind == 'space' else 1.0))

def typing(seconds, rng):
    out, t = ([], 0.3)
    words = 0
    while t < seconds - 1.5:
        for _ in range(int(rng.integers(2, 10))):
            out.append((t, 'key'))
            t += float(np.clip(rng.lognormal(np.log(0.16), 0.3), 0.08, 0.45))
        if rng.random() < 0.08:
            for _ in range(int(rng.integers(2, 5))):
                out.append((t, 'key'))
                t += float(rng.uniform(0.1, 0.16))
            t += float(rng.uniform(0.15, 0.4))
            continue
        out.append((t, 'space'))
        t += float(np.clip(rng.lognormal(np.log(0.17), 0.3), 0.09, 0.5))
        words += 1
        if rng.random() < 0.18:
            t += float(rng.uniform(0.3, 1.2))
        if words >= rng.integers(8, 18):
            out.append((t, 'enter'))
            t += float(rng.uniform(0.6, 1.4))
            words = 0
    return out

def room(y, rng):
    ir = np.zeros(int(0.15 * SR))
    ir[0] = 1.0
    for ms, db in ((3.1, -16), (5.7, -19), (8.9, -21), (12.4, -23), (16.8, -25)):
        ir[int(ms / 1000 * SR)] += 10 ** (db / 20) * rng.choice([-1, 1])
    k = np.arange(int(0.004 * SR), len(ir))
    u = (k - k[0]) / SR
    tail = rng.standard_normal(len(k)) * np.exp(-u / 0.025) * (1 - np.exp(-u / 0.006))
    tail = sosfilt(butter(2, 4000, btype='low', fs=SR, output='sos'), tail)
    ir[k] += tail * np.sqrt(10 ** (-20 / 10) / np.sum(tail ** 2))
    return fftconvolve(y, ir)[:len(y)]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seed', type=int, default=7)
    ap.add_argument('--seconds', type=float, default=40)
    ap.add_argument('--out', default=os.path.join(ROOT, 'examples', 'out', 'keyboard.wav'))
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    keys = Keys(rng)
    y = np.zeros(int(a.seconds * SR) + SR)
    for t, kind in typing(a.seconds, rng):
        press, rel, gap = keys.stroke(kind)
        i = int(t * SR)
        y[i:i + len(press)] += press
        j = int((t + gap) * SR)
        y[j:j + len(rel)] += rel
    y = room(y, rng)[:int(a.seconds * SR)]
    y = sosfilt(butter(2, 90, btype='high', fs=SR, output='sos'), y)
    y *= 0.5 / max(1e-12, np.abs(y).max())
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with wave.open(a.out, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((y * 32767).astype('<i2').tobytes())
    print('%s: %.0f s, seed %d' % (a.out, len(y) / SR, a.seed))
if __name__ == '__main__':
    main()
