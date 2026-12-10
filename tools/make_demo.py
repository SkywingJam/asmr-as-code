"""Generate deterministic demo audio and a generic catalog without recordings.
Usage: python -m tools.make_demo [--output-dir examples/out]
"""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy.signal import fftconvolve, butter, sosfilt
from asmr_as_code.tts import write_wav
from .kbd_synth import Keys, typing, SR
from .thud_synth import drawer, chair

def generate(output_dir):
    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    keys = Keys(rng)
    keyboard = np.zeros(SR * 45)
    for at, kind in typing(43, rng):
        press, release, gap = keys.stroke(kind)
        for t, chunk in ((at, press), (at + gap, release)):
            start = int(t * SR)
            keyboard[start:start + len(chunk)] += chunk
    impulse = np.zeros(SR // 20)
    impulse[0], impulse[SR // 200] = (1.0, 0.08)
    keyboard = fftconvolve(keyboard, impulse)[:len(keyboard)]
    taps = np.zeros_like(keyboard)
    for second in range(1, 43, 3):
        hit = drawer(rng) if second % 2 else chair(rng)
        start = second * SR
        taps[start:start + len(hit)] += hit
    for tool, mono in [('keyboard', keyboard), ('taps', taps)]:
        mono *= 0.35 / max(1e-09, np.abs(mono).max())
        for side in 'LR':
            x = np.stack([mono, mono * 0.005], axis=1)
            write_wav(output / ('%s-%s.wav' % (tool, side)), SR, x if side == 'L' else x[:, ::-1])
    shots = {'breath': []}
    for index, side in enumerate('LR'):
        n = int(3 * SR)
        t = np.arange(n) / SR
        envelope = np.where(t < 0.7, 0.04 * np.sin(np.pi * np.clip(t / 0.7, 0, 1)) ** 2, 0.2 * np.sin(np.pi * np.clip((t - 1.2) / 1.8, 0, 1)) ** 2)
        noise = sosfilt(butter(2, 1200, fs=SR, output='sos'), rng.standard_normal(n)) * envelope
        x = np.stack([noise, noise * 0.005], axis=1)
        name = 'breath-%s.wav' % side
        write_wav(output / name, SR, x if side == 'L' else x[:, ::-1])
        shots['breath'].append({'file': name, 'side': side, 'pair': True, 'src': 'generated-%d' % index})
    (output / 'shots.json').write_text(json.dumps(shots, indent=2), encoding='utf-8')
    catalog = {'shots': 'shots.json', 'tools': {'keyboard': {'zh': '合成键盘', 'calm': 1}, 'taps': {'zh': '合成轻敲', 'calm': 2}}, 'sources': []}
    for tool in ('keyboard', 'taps'):
        for side in 'LR':
            catalog['sources'].append({'id': '%s-%s' % (tool, side), 'status': 'approved', 'file': '%s-%s.wav' % (tool, side), 'spans': [{'tool': tool, 'side': side, 'start': 0, 'end': 45}]})
    (output / 'catalog.json').write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding='utf-8')
    return output / 'catalog.json'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', default='examples/out')
    args = parser.parse_args()
    print(generate(args.output_dir))
if __name__ == '__main__':
    main()
