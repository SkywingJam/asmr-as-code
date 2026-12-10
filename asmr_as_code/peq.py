"""Equalizer APO subset using RBJ biquad formulas. See docs/peq-format.md."""
import re
import numpy as np
from scipy.signal import lfilter
SR = 48000
KIND = {'PK': 'peaking', 'PEQ': 'peaking', 'LSC': 'lowshelf', 'LS': 'lowshelf', 'HSC': 'highshelf', 'HS': 'highshelf'}

def parse(text):
    pre, filters = (0.0, [])
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        m = re.match('^Preamp\\s*:\\s*(-?\\d+(?:\\.\\d+)?)\\s*dB$', line, re.I)
        if m:
            pre = float(m.group(1))
            continue
        m = re.match('^Filter\\s*\\d*\\s*:\\s*(ON|OFF)\\s+([A-Z]+)\\s+Fc\\s+(\\d+(?:\\.\\d+)?)\\s*Hz\\s+Gain\\s+(-?\\d+(?:\\.\\d+)?)\\s*dB(?:\\s+Q\\s+(\\d+(?:\\.\\d+)?))?\\s*$', line, re.I)
        if not m:
            raise ValueError('unrecognised PEQ line: ' + line)
        if m.group(2).upper() not in KIND:
            raise ValueError('unsupported PEQ filter type')
        kind = KIND[m.group(2).upper()]
        q = float(m.group(5)) if m.group(5) else np.sqrt(0.5) if kind != 'peaking' else None
        if m.group(1).upper() == 'ON':
            fc, gain = float(m.group(3)), float(m.group(4))
            if q is None or not np.isfinite([fc, gain, q]).all() or not 0 < fc < SR / 2 or q <= 0:
                raise ValueError('PEQ requires a valid frequency, gain and positive Q')
            filters.append((kind, fc, gain, q))
    return (pre, filters)

def coeffs(kind, fc, g, q, sr=SR):
    if kind not in ('peaking', 'lowshelf', 'highshelf') or q is None or not np.isfinite([fc, g, q]).all() or not 0 < fc < sr / 2 or q <= 0:
        raise ValueError('invalid biquad parameters')
    A = 10 ** (g / 40)
    w = 2 * np.pi * fc / sr
    sn, cs = (np.sin(w), np.cos(w))
    al = sn / (2 * q)
    be = 2 * np.sqrt(A) * al
    if kind == 'peaking':
        b = [1 + al * A, -2 * cs, 1 - al * A]
        a = [1 + al / A, -2 * cs, 1 - al / A]
    elif kind == 'lowshelf':
        b = [A * (A + 1 - (A - 1) * cs + be), 2 * A * (A - 1 - (A + 1) * cs), A * (A + 1 - (A - 1) * cs - be)]
        a = [A + 1 + (A - 1) * cs + be, -2 * (A - 1 + (A + 1) * cs), A + 1 + (A - 1) * cs - be]
    else:
        b = [A * (A + 1 + (A - 1) * cs + be), -2 * A * (A - 1 + (A + 1) * cs), A * (A + 1 + (A - 1) * cs - be)]
        a = [A + 1 - (A - 1) * cs + be, 2 * (A - 1 - (A + 1) * cs), A + 1 - (A - 1) * cs - be]
    return (np.array(b) / a[0], np.array(a) / a[0])

def apply(x, text):
    pre, filters = parse(text)
    y = x * 10 ** (pre / 20)
    for f in filters:
        b, a = coeffs(*f)
        y = lfilter(b, a, y, axis=0)
    return y
