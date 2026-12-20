"""Build optional per-position LUFS anchors for short, approved single-track beds."""
import argparse
import json
import math
import tempfile
import time
from pathlib import Path
from . import engine, levels


def build(catalog, destination=None, indices=None):
    mixer = engine.Engine(Path(catalog).resolve())
    dest = Path(destination) if destination else levels.default_path(catalog)
    if dest.resolve() == Path(catalog).resolve() or any(dest.resolve() == Path(s['file']).resolve() for s in mixer.sources):
        raise ValueError('choose a destination separate from the catalog and audio')
    rows = levels.read(dest) if indices else {}
    for i in indices or range(len(mixer.sources)):
        src = mixer.sources[i]
        for si, sp in enumerate(src['spans']):
            length = sp['end'] - sp['start']
            if sp.get('off') or not 3 < length <= 40:
                continue
            begin = time.perf_counter()
            identity = levels.signature(src, si, engine.CFG)
            radius = max(0, length - 20)
            steps = max(2, math.ceil(radius / 3.95)) if radius else 0
            points = {}
            for j in range(steps + 1):
                start = sp['start'] + radius * j / max(1, steps)
                s = engine.Span(src, si, start)
                if s.gain <= 0 or not math.isfinite(s.gain):
                    break
                db = engine.CFG['bed_lufs'] + sp.get('bed_db', src.get('bed_db', 0))
                points[s.base] = round(db - 20 * math.log10(s.gain), 4)
            else:
                if identity != levels.signature(src, si, engine.CFG):
                    raise RuntimeError('material changed during analysis')
                rows[levels.key(src, si)] = dict(sig=identity, points=sorted(points.items()))
                print(i, src['id'], round(time.perf_counter() - begin, 3), sorted(points.items()))
    data = json.dumps(dict(schema=1, rows=rows), allow_nan=False, indent=1)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data.encode('utf-8'))
            f.close()
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog')
    parser.add_argument('destination', nargs='?', help='default: <catalog stem>.levels.json')
    parser.add_argument('indices', nargs='*', type=int)
    args = parser.parse_args()
    build(args.catalog, args.destination, args.indices)
