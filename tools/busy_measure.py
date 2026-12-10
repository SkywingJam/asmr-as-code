"""Measure activity stretches and loudness of a layer against the bed.
Usage: python -m tools.busy_measure STEMS.npz TIMELINE.json --layer voice [--json OUT]
Timeline: {"turns": [{"who": "main", "on": 0, "off": 10}]}; no turns measures the whole file.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from asmr_as_code.loudness import Meter
SR = 48000

def lufs(x):
    if len(x) < SR // 2 or not np.any(x):
        return None
    value = Meter(SR).integrated_loudness(x)
    return round(value, 1) if np.isfinite(value) else None

def stretches(x, a, b, floor_db=-70.0, join_s=1.0):
    width = SR // 10
    audio = x[int(a * SR):int(b * SR)].astype(np.float64)
    count = len(audio) // width
    power = np.mean(audio[:count * width].reshape(count, width, 2) ** 2, axis=(1, 2))
    active = 10 * np.log10(power + 1e-12) > floor_db
    intervals = []
    for index, sounding in enumerate(active):
        if sounding:
            start = a + index * 0.1
            if intervals and start - intervals[-1][1] <= join_s:
                intervals[-1][1] = start + 0.1
            else:
                intervals.append([start, start + 0.1])
    return intervals

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stems')
    parser.add_argument('timeline')
    parser.add_argument('--layer', default='voice')
    parser.add_argument('--json')
    args = parser.parse_args()
    with np.load(args.stems) as stems:
        activity, bed = (stems[args.layer], stems['bed'])
    timeline = json.loads(Path(args.timeline).read_text())
    duration = len(activity) / SR
    turns = timeline.get('turns') or [{'who': 'all', 'on': 0, 'off': duration}]
    report = []
    for turn in turns:
        start, end = (float(turn['on']), float(turn['off']))
        if not 0 <= start < end <= duration:
            raise ValueError('turn must lie inside the stems and have positive duration')
        spans = stretches(activity, start, end)
        indices = np.concatenate([np.arange(int(a * SR), int(b * SR)) for a, b in spans]) if spans else np.array([], dtype=int)
        report.append(dict(turn, stretches=spans, heard_share=sum((b - a for a, b in spans)) / (end - start), layer_lufs=lufs(activity[indices]), bed_lufs=lufs(bed[indices])))
    text = json.dumps({'turns': report}, indent=2)
    print(text)
    if args.json:
        Path(args.json).write_text(text + '\n')
if __name__ == '__main__':
    main()
