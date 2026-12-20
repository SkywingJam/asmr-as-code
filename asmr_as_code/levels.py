"""Optional offline loudness anchors. No disk writes during playback."""
import json
import math
import os
from pathlib import Path
import numpy as np


def stamp(path):
    s = os.stat(path)
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def key(src, si):
    return json.dumps([src['id'], si], separators=(',', ':'))


def signature(src, si, cfg):
    sp = src['spans'][si]
    return [stamp(src['file']), sp['start'], sp['end'], sp['side'], cfg['far_cap_db']]


def default_path(catalog):
    return Path(catalog).with_suffix('.levels.json')


def read(path):
    if path:
        try:
            doc = json.loads(Path(path).read_text())
            if isinstance(doc, dict) and doc.get('schema') == 1 and isinstance(doc.get('rows'), dict):
                return doc['rows']
        except (OSError, ValueError, AttributeError, TypeError):
            pass
    return {}


def lookup(rows, src, si, base, cfg):
    row = rows.get(key(src, si)) if rows else None
    if row:
        try:
            if row['sig'] != signature(src, si, cfg):
                return None
            xs, ys = zip(*row['points'])
            if not (0 <= xs[0] <= base <= xs[-1] and all(-80 < y < 5 for y in ys)):
                return None
            if not all(math.isfinite(x) for x in xs):
                return None
            if any(b <= a or b - a > 4 * 48000 for a, b in zip(xs, xs[1:])):
                return None
            return float(np.interp(base, xs, ys))
        except (ValueError, TypeError, KeyError, OSError, IndexError, OverflowError):
            pass
    return None
