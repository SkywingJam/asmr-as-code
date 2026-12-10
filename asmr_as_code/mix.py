"""Offline layers, loudness matching, HRIR placement and moving convolution.
Usage: python -m asmr_as_code.mix SCRIPT.json OUT.wav
"""
from pathlib import Path
import argparse, json, os, subprocess, sys
import numpy as np
from . import loudness as pyln
SR = 48000
meter = pyln.Meter(SR)

def load(path, start=0.0, dur=None):
    cmd = ['ffmpeg', '-threads', '1', '-filter_threads', '1', '-v', 'error', '-ss', str(start), '-i', path]
    if dur:
        cmd += ['-t', str(dur)]
    cmd += ['-ac', '2', '-ar', str(SR), '-f', 'f32le', '-']
    return np.frombuffer(subprocess.run(cmd, check=True, capture_output=True).stdout, dtype=np.float32).reshape(-1, 2).astype(np.float64)

def to_lufs(x, target):
    m = x if len(x) >= int(0.5 * SR) else np.concatenate([x, np.zeros((int(0.5 * SR) - len(x), x.shape[1]))])
    l = meter.integrated_loudness(m)
    if not np.isfinite(l):
        return (x, l)
    return (x * 10 ** ((target - l) / 20), l)

def env_db(x, win=0.02, smooth=0.1):
    n = int(SR * win)
    k = len(x) // n
    e = (x[:k * n].reshape(k, n, -1) ** 2).mean(axis=(1, 2))
    m = max(1, int(smooth / win))
    e = np.convolve(e, np.ones(m) / m, mode='same')
    return (10 * np.log10(e + 1e-12), n)

def quietest(x, a, b):
    a, b = (max(0, a), min(len(x), b))
    db, n = env_db(x[a:b])
    return a + int(np.argmin(db)) * n + n // 2

def pan(x, p):
    th = (p + 1) * np.pi / 4
    return x.mean(axis=1, keepdims=True) * np.array([np.cos(th), np.sin(th)])

def eq(x, spec):
    if not spec:
        return x
    from scipy.signal import butter, sosfilt, sosfiltfilt, lfilter
    from scipy.ndimage import uniform_filter1d
    y = x
    if spec.get('deess_hz'):
        hi = sosfiltfilt(butter(4, spec['deess_hz'], 'hp', fs=SR, output='sos'), y, axis=0)
        lo = y - hi
        p = uniform_filter1d((hi ** 2).mean(axis=1) if hi.ndim == 2 else hi ** 2, int(0.01 * SR))
        env = 10 * np.log10(p + 1e-12)
        act = env > env.max() - 40
        thr = np.median(env[act]) + spec.get('deess_thr_db', 0)
        over = np.maximum(0, env - thr)
        gdb = -over * (1 - 1 / spec.get('deess_ratio', 4))
        g = uniform_filter1d(10 ** (gdb / 20), int(0.01 * SR))
        y = lo + hi * (g[:, None] if hi.ndim == 2 else g)
    if spec.get('shelf_db'):
        A = 10 ** (spec['shelf_db'] / 40)
        w0 = 2 * np.pi * spec['shelf_hz'] / SR
        al = np.sin(w0) / 2 * np.sqrt(2)
        c = np.cos(w0)
        sA = 2 * np.sqrt(A) * al
        b = [A * (A + 1 + (A - 1) * c + sA), -2 * A * (A - 1 + (A + 1) * c), A * (A + 1 + (A - 1) * c - sA)]
        a = [A + 1 - (A - 1) * c + sA, 2 * (A - 1 - (A + 1) * c), A + 1 - (A - 1) * c - sA]
        y = lfilter(b, a, y, axis=0)
    if spec.get('lp_hz'):
        y = sosfilt(butter(spec.get('lp_order', 2), spec['lp_hz'], 'lp', fs=SR, output='sos'), y, axis=0)
    return y

def levels(x, a, b, win=0.02):
    a, b = (max(0, a), min(len(x), b))
    db, n = env_db(x[a:b], win=win, smooth=0.06)
    return (db, n, a)

def stroke_end(x, a, b, hold=0.25):
    db, n, a = levels(x, a, b)
    thr = max(np.percentile(db, 20) + 1.0, np.median(db) - 15)
    k = max(1, int(hold / 0.02))
    q = db < thr
    for i in range(len(q) - k):
        if q[i:i + k].mean() >= 0.85:
            return a + i * n
    return quietest(x, a, b)

def stroke_onset(x, a, b, hold=0.25, rise=6.0, pre=0.12):
    db, n, a = levels(x, a, b)
    thr = max(np.percentile(db, 20) + 1.0, np.median(db) - 15)
    k = max(1, int(hold / 0.02))
    for i in range(k, len(db)):
        if (db[i - k:i] < thr).mean() >= 0.85 and db[i] >= thr and (db[i:i + 10].max() > thr + rise):
            return max(a, a + i * n - int(pre * SR))
    print('  (no stroke onset found, starting at the window start)', file=sys.stderr)
    return a

def micro_fade(x, n_ms=40, out=False):
    n = int(n_ms / 1000 * SR)
    r = np.linspace(0, 1, n)[:, None]
    if out:
        x[-n:] *= r[::-1]
    else:
        x[:n] *= r
    return x

def spread(x, layout):
    if not layout:
        return x
    c = int(np.argmax((x ** 2).mean(axis=0)))
    m = x[:, c] / np.sqrt(2)
    other = m if layout == 'mono' else m[::-1]
    return np.stack([m, other], axis=1)

def room_tone(src, around, length, gain_db, span=30.0, synth=True, layout=None):
    st = max(0.0, around - span)
    x = load(src, st, 2 * span)
    db, n = env_db(x, win=0.02, smooth=0.06)
    thr = np.percentile(db, 15)
    q = db < thr
    pieces, i, trim = ([], 0, int(0.04 * SR))
    while i < len(q):
        if q[i]:
            j = i
            while j < len(q) and q[j]:
                j += 1
            if (j - i) * 0.02 >= 0.2:
                seg = x[i * n + trim:j * n - trim]
                if len(seg) > 2 * int(0.03 * SR):
                    pieces.append(seg)
            i = j
        else:
            i += 1
    if pieces:
        allsteps = np.concatenate([np.abs(np.diff(p, axis=0)).max(1) for p in pieces])
        spike = 4 * np.percentile(allsteps, 99.9)
        lv = [env_db(p, win=0.02, smooth=0.02)[0] for p in pieces]
        med = np.median(np.concatenate(lv))
        pieces = [p for p, l in zip(pieces, lv) if l.max() < med + 4 and np.abs(np.diff(p, axis=0)).max() < spike]
    if not pieces:
        return (np.zeros((length, 2)), float('nan'))
    if synth:
        from scipy.ndimage import median_filter
        nf = 4096
        frames = [p[i:i + nf] for p in pieces for i in range(0, len(p) - nf, nf // 2)]
        if not frames:
            frames = [np.pad(p, ((0, nf - len(p)), (0, 0))) for p in pieces if len(p) < nf]
        F = np.stack(frames) * np.hanning(nf)[None, :, None]
        P = (np.abs(np.fft.rfft(F, axis=1)) ** 2).mean(0)
        P = median_filter(P, size=(31, 1))
        rms = np.sqrt(np.mean(np.concatenate(pieces) ** 2, axis=0))
        rng = np.random.default_rng(7)
        L = length + nf
        W = np.fft.rfft(rng.standard_normal((L, 2)), axis=0)
        f_in = np.fft.rfftfreq(nf, 1 / SR)
        f_out = np.fft.rfftfreq(L, 1 / SR)
        shape = np.stack([np.sqrt(np.interp(f_out, f_in, P[:, c])) for c in (0, 1)], axis=1)
        out = np.fft.irfft(W * shape, n=L, axis=0)[:length]
        out = out / (np.sqrt(np.mean(out ** 2, axis=0)) + 1e-12) * rms
        out = spread(out, layout)
        floor = 10 * np.log10((out ** 2).mean() + 1e-12)
        return (out * 10 ** (gain_db / 20), floor)
    xf = int(0.03 * SR)
    r = np.linspace(0, np.pi / 2, xf)[:, None]
    out = pieces[0].copy()
    k = 1
    while len(out) < length + xf:
        p = pieces[k % len(pieces)]
        k += 1
        out = np.concatenate([out[:-xf], out[-xf:] * np.cos(r) + p[:xf] * np.sin(r), p[xf:]])
    floor = 10 * np.log10((out ** 2).mean() + 1e-12)
    return (out[:length] * 10 ** (gain_db / 20), floor)

def lowshelf(x, hz, db):
    from scipy.signal import lfilter
    A = 10 ** (db / 40)
    w0 = 2 * np.pi * hz / SR
    al = np.sin(w0) / 2 * np.sqrt(2)
    c = np.cos(w0)
    sA = 2 * np.sqrt(A) * al
    b = [A * (A + 1 - (A - 1) * c + sA), 2 * A * (A - 1 - (A + 1) * c), A * (A + 1 - (A - 1) * c - sA)]
    a = [A + 1 + (A - 1) * c + sA, -2 * (A - 1 + (A + 1) * c), A + 1 + (A - 1) * c - sA]
    return lfilter(b, a, x)
NEAR = {'pan': 0.9, 'itd_ms': 0.6, 'far_lp_hz': 1500, 'prox_db': 3.0, 'prox_hz': 200}

def far_cap(x, side, cap_db=-30.0, max_cut_db=40.0, frame_ms=5, floor_margin_db=10.0):
    from scipy.ndimage import minimum_filter1d, percentile_filter, uniform_filter1d
    near, far = (1, 0) if side == 'R' else (0, 1)
    n = int(SR * frame_ms / 1000)
    k = len(x) // n
    if k < 3:
        return x
    p = (x[:k * n].reshape(k, n, 2).astype(np.float64) ** 2).mean(axis=1) + 1e-20
    nd, fd = (10 * np.log10(p[:, near]), 10 * np.log10(p[:, far]))
    floor = percentile_filter(fd, 20, size=int(2000 / frame_ms) | 1, mode='nearest')
    allowed = np.maximum(nd + cap_db, floor + floor_margin_db)
    g = np.clip(allowed - fd, -max_cut_db, 0)
    g = uniform_filter1d(minimum_filter1d(g, 5), 4)
    gs = np.interp(np.arange(len(x)), np.arange(k) * n + n / 2, 10 ** (g / 20))
    y = x.copy()
    y[:, far] = (y[:, far] * gs).astype(x.dtype)
    return y
IR_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'ir')
_IR = {}

def ir_voice(x, side, name='ku100-near'):
    from scipy.signal import fftconvolve
    if (name, side) not in _IR:
        _IR[name, side] = np.load(os.path.join(IR_DIR, '%s-%s.npy' % (name, side))).astype(np.float64)
    h = _IR[name, side]
    m = x.mean(axis=1)
    return np.stack([fftconvolve(m, h[:, c]) for c in range(2)], axis=1)
_ARC = {}

def move_voice(x, u0, u1, move_s, name='ku100-D-arc', hop_ms=10):
    from scipy.signal import fftconvolve
    if name not in _ARC:
        d = np.load(os.path.join(IR_DIR, name + '.npz'))
        _ARC[name] = (d['u'].astype(np.float64), d['ir'].astype(np.float64))
    us, H = _ARC[name]
    m = x.mean(axis=1)
    hop = int(SR * hop_ms / 1000)
    win = np.hanning(2 * hop + 1)[:-1]
    n = len(m)
    y = np.zeros((n + 4 * hop + H.shape[1], 2))
    mp = np.concatenate([np.zeros(hop), m, np.zeros(2 * hop)])

    def ir_at(u):
        i = np.interp(u, us, np.arange(len(us)))
        a = int(np.floor(i))
        b = min(a + 1, len(us) - 1)
        f = i - a
        return (1 - f) * H[a] + f * H[b]
    k = 0
    while k * hop < n + hop:
        tc = k * hop / SR
        u = u0 + (u1 - u0) * min(1.0, tc / move_s) if move_s > 0 else u1
        seg = mp[k * hop:k * hop + 2 * hop] * win
        if np.any(seg):
            h = ir_at(u)
            out = np.stack([fftconvolve(seg, h[:, c]) for c in range(2)], axis=1)
            y[k * hop:k * hop + len(out)] += out
        k += 1
    return y[hop:hop + n + H.shape[1]]

def arc_scale(side, name='ku100-D-arc', ear='ku100-D-near'):
    key = ('scale', name, ear, side)
    if key not in _ARC:
        if name not in _ARC:
            move_voice(np.zeros((1, 2)), 0, 0, 0, name)
        us, H = _ARC[name]
        a = H[int(np.argmin(np.abs(us - (90 if side == 'R' else -90))))]
        b = np.load(os.path.join(IR_DIR, '%s-%s.npy' % (ear, side))).astype(np.float64)
        n = min(len(a), len(b))
        _ARC[key] = float((a[:n] * b[:n]).sum() / (a[:n] * a[:n]).sum())
    return _ARC[key]

def ir_centre(x, name='ku100-D-arc'):
    """A voice straight in front: the arc table's 0° response (the only frontal one we have)."""
    from scipy.signal import fftconvolve
    if name not in _ARC:
        move_voice(np.zeros((1, 2)), 0, 0, 0, name)
    us, H = _ARC[name]
    h = H[int(np.argmin(np.abs(us)))]
    m = x.mean(axis=1)
    return np.stack([fftconvolve(m, h[:, c]) for c in range(2)], axis=1)

def place_voice(x, e):
    if e.get('as_is'):
        return x
    side = e.get('side')
    if side == 'C':
        if e.get('model') == 'raw':
            m = x.mean(axis=1)
            return np.stack([m, m], axis=1)
        if e.get('model') == 'ku100' or str(e.get('model', '')).startswith('ir:'):
            return ir_centre(x)
        return pan(x, 0)
    if side not in ('L', 'R'):
        return pan(x, e.get('pan', 0))
    if e.get('model') == 'raw':
        m = x.mean(axis=1)
        return np.stack([m, m], axis=1)
    if e.get('model') == 'ku100':
        return ir_voice(x, side)
    if str(e.get('model', '')).startswith('ir:'):
        return ir_voice(x, side, e['model'][3:])
    from scipy.signal import butter, sosfilt
    y = pan(x, NEAR['pan'] if side == 'R' else -NEAR['pan'])
    near, far = (1, 0) if side == 'R' else (0, 1)
    y[:, far] = sosfilt(butter(2, NEAR['far_lp_hz'], 'lp', fs=SR, output='sos'), y[:, far])
    y[:, near] = lowshelf(y[:, near], NEAR['prox_hz'], NEAR['prox_db'])
    d = int(NEAR['itd_ms'] / 1000 * SR)
    y[:, far] = np.r_[np.zeros(d), y[:-d, far]]
    return y

def near_far(x):
    from scipy.signal import butter, sosfilt
    near = int(np.argmax((x ** 2).mean(axis=0)))
    far = 1 - near
    th = (NEAR['pan'] + 1) * np.pi / 4
    f = sosfilt(butter(2, NEAR['far_lp_hz'], 'lp', fs=SR, output='sos'), x[:, near]) * (np.cos(th) / np.sin(th))
    d = int(NEAR['itd_ms'] / 1000 * SR)
    y = x.copy()
    y[:, far] = np.r_[np.zeros(d), f[:-d]]
    return y

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('script')
    ap.add_argument('out')
    ap.add_argument('--voice-offset', type=float)
    ap.add_argument('--duck', type=float)
    ap.add_argument('--peq', help='Equalizer APO text file, applied to the finished mix before the limiter')
    a = ap.parse_args()
    sc = json.loads(Path(a.script).read_text(encoding='utf-8'))
    voff = a.voice_offset if a.voice_offset is not None else sc.get('voice_offset', 6)
    duck = a.duck if a.duck is not None else sc.get('duck_db', 6)
    T = int(sc['duration'] * SR)
    bed = np.zeros((T, 2))
    shots = np.zeros((T, 2))
    voice = np.zeros((T, 2))
    speaking = np.zeros(T)
    log = []
    cur = None

    def place_bed(src, frm, at, length, fade_in=0.0, near_model=False):
        x = eq(load(src, frm, length / SR + 0.5)[:length], sc.get('bed_eq'))
        if near_model:
            x = near_far(x)
        x, l = to_lufs(x, sc['bed_lufs'])
        if fade_in:
            n = int(fade_in * SR)
            x[:n] *= np.linspace(0, 1, n)[:, None]
        return (x, l)
    events = sorted(sc['events'], key=lambda e: e['t'])
    beds = [e for e in events if e['type'] in ('bed', 'switch', 'pause_switch', 'stop')]
    for i, e in enumerate(beds):
        t = int(e['t'] * SR)
        if e['type'] == 'bed':
            frm = e['from']
            if e.get('onset'):
                w = load(e['src'], frm, e.get('search', 4) + 1)
                frm += stroke_onset(w, 0, len(w) - SR // 2) / SR
            x, l = place_bed(e['src'], frm, t, T - t, e.get('fade', 0), e.get('near_model', False))
            x *= 10 ** (e.get('bed_db', 0) / 20)
            if e.get('onset'):
                micro_fade(x, 10)
            bed[t:] = x
            cur = {'src': e['src'], 'src0': frm - t / SR, 'gain': sc['bed_lufs'] - l}
            log.append('{0:6.2f}s bed {1} @{2:.1f}s ({3:.1f} LUFS -> {4})'.format(t / SR, e['src'].split('/')[-1], frm, l, sc['bed_lufs']))
            continue
        if e['type'] == 'stop':
            st = stroke_end(bed, t, t + int(e.get('search', 4) * SR))
            n = int(0.04 * SR)
            bed[st:st + n] *= np.linspace(1, 0, n)[:, None]
            bed[st + n:] = 0
            log.append('{0:6.2f}s stop -> bed ends {1:.2f}s at a stroke end'.format(t / SR, st / SR))
            continue
        if e['type'] == 'pause_switch':
            st = stroke_end(bed, t, t + int(e.get('search', 4) * SR))
            n = int(0.04 * SR)
            bed[st:st + n] *= np.linspace(1, 0, n)[:, None]
            bed[st + n:] = 0
            v0 = st + int(e.get('gap_before', 0.5) * SR)
            y, lv = to_lufs(place_voice(eq(load(e['clip']), sc.get('voice_eq')), e), sc['bed_lufs'] + voff)
            fi = int(e.get('fade_in_ms', sc.get('voice_fade_in_ms', 0)) / 1000 * SR)
            if fi:
                y[:fi] *= np.linspace(0, 1, fi)[:, None] ** 2
            fo_ = int(0.03 * SR)
            y[-fo_:] *= np.linspace(1, 0, fo_)[:, None]
            v1 = min(T, v0 + len(y))
            voice[v0:v1] += y[:v1 - v0]
            speaking[v0:v1] = 1
            b0 = v1 + int(e.get('gap_after', 0.6) * SR)
            w = load(e['src'], e['from'], e.get('search', 4) + 1)
            off = stroke_onset(w, 0, len(w) - SR // 2)
            x, l = place_bed(e['src'], e['from'] + off / SR, b0, T - b0, near_model=e.get('near_model', False))
            x *= 10 ** (e.get('bed_db', 0) / 20)
            micro_fade(x, int(e.get('fade_in_ms', 10)))
            bed[b0:] = x[:T - b0]
            if e.get('room') is not None and cur:
                rl = b0 - st
                rt, floor = room_tone(cur['src'], cur['src0'] + st / SR, rl + int(0.1 * SR), cur['gain'] + e['room'], layout=e.get('room_layout'))
                nf, nr = (int(0.04 * SR), int(0.1 * SR))
                rt[:nf] *= np.linspace(0, 1, nf)[:, None]
                rt[rl:rl + nr] *= np.linspace(1, 0, nr)[:, None]
                bed[st:st + rl + nr] += rt[:rl + nr]
                log.append('         room tone {0} floor {1:.1f} dB, +{2:.1f} dB -> {3:.1f} dB'.format(cur['src'].split('/')[-1], floor, cur['gain'] + e['room'], floor + cur['gain'] + e['room']))
            cur = {'src': e['src'], 'src0': e['from'] + off / SR - b0 / SR, 'gain': sc['bed_lufs'] - l}
            log.append('{0:6.2f}s pause_switch: bed stops {1:.2f}s, voice {2:.2f}–{3:.2f}s {4}, new bed {5:.2f}s {6} @{7:.1f}s ({8:.1f} LUFS)'.format(t / SR, st / SR, v0 / SR, v1 / SR, e['clip'].split('/')[-1], b0 / SR, e['src'].split('/')[-1], e['from'] + off / SR, l))
            continue
        search = int(e.get('search', 3) * SR)
        cut = quietest(bed, t, t + search)
        newx = load(e['src'], e['from'], e.get('search', 3) + 1)
        off = quietest(newx, 0, len(newx) - SR // 2)
        n = int(e.get('xfade', 0.25) * SR)
        h = n // 2
        s0 = max(0, cut - h)
        x, l = place_bed(e['src'], e['from'] + off / SR, s0, T - s0)
        ramp = np.linspace(0, np.pi / 2, n)
        tail = bed[s0:s0 + n].copy()
        bed[s0:] = 0
        bed[s0:s0 + n] = tail * np.cos(ramp)[:, None]
        head = x[:T - s0]
        bed[s0:s0 + n] += head[:n] * np.sin(ramp)[:, None]
        bed[s0 + n:] = head[n:T - s0]
        log.append('{0:6.2f}s switch asked -> cut {1:6.2f}s to {2} @{3:.1f}s ({4:.1f} LUFS), xfade {5:.2f}s'.format(t / SR, cut / SR, e['src'].split('/')[-1], e['from'] + off / SR, l, n / SR))
        if e.get('trigger'):
            tr = e['trigger']
            y = eq(load(tr['src'], tr['from'], tr['dur']), sc.get('bed_eq'))
            y, ly = to_lufs(y, sc['bed_lufs'] + tr.get('offset', 0))
            nf = int(0.03 * SR)
            y[:nf] *= np.linspace(0, 1, nf)[:, None]
            y[-nf:] *= np.linspace(1, 0, nf)[:, None]
            st = max(0, cut - int(tr.get('lead', len(y) / SR / 2) * SR))
            shots[st:st + len(y)] += y[:T - st]
            log.append('         trigger {0} @{1}s {2:.1f}s from {3:.2f}s'.format(tr['src'].split('/')[-1], tr['from'], len(y) / SR, st / SR))
    for e in events:
        t = int(e['t'] * SR)
        if e['type'] == 'shot':
            cut = quietest(bed, t, t + int(e.get('search', 2) * SR))
            y = load(e['src'], e['from'], e['dur'])
            y, _ = to_lufs(y, sc['bed_lufs'] + e.get('offset', 0))
            shots[cut:cut + len(y)] += y[:T - cut]
            log.append('{0:6.2f}s shot -> {1:.2f}s {2} @{3}s'.format(t / SR, cut / SR, e['src'].split('/')[-1], e['from']))
        elif e['type'] == 'voice':
            cut = quietest(bed, t, t + int(e.get('search', 2) * SR))
            y, lv = to_lufs(place_voice(eq(load(e['clip']), sc.get('voice_eq')), e), sc['bed_lufs'] + voff)
            fi = int(e.get('fade_in_ms', sc.get('voice_fade_in_ms', 0)) / 1000 * SR)
            if fi:
                y[:fi] *= np.linspace(0, 1, fi)[:, None] ** 2
            fo_ = int(0.03 * SR)
            y[-fo_:] *= np.linspace(1, 0, fo_)[:, None]
            end = min(T, cut + len(y))
            voice[cut:end] += y[:end - cut]
            speaking[cut:end] = 1
            log.append('{0:6.2f}s voice -> {1:6.2f}s–{2:6.2f}s {3} ({4:.1f} LUFS -> {5:.1f}) {6}'.format(t / SR, cut / SR, end / SR, e['clip'].split('/')[-1], lv, sc['bed_lufs'] + voff, 'at ' + e['side'] if e.get('side') else 'pan ' + str(e.get('pan', 0))))
    bg_s, bg_db = (sc.get('breath_guard_s', 0), sc.get('breath_guard_db', 10))
    if bg_s:
        n = int(0.05 * SR)
        k = T // n
        f = bed[:k * n].mean(axis=1).reshape(k, n)
        Sx = np.abs(np.fft.rfft(f * np.hanning(n), axis=1)) + 1e-09
        fr = np.fft.rfftfreq(n, 1 / SR)
        cen = (Sx * fr).sum(1) / Sx.sum(1)
        dbf = 20 * np.log10(np.sqrt((f ** 2).mean(1)) + 1e-12)
        live = dbf > -90
        cand = (cen < 600) & live & (dbf > np.percentile(dbf[live], 50))
        starts = np.flatnonzero(np.diff(np.r_[0, speaking]) == 1)
        bgain = np.ones(T)
        i = 0
        while i < k:
            if cand[i]:
                j = i
                while j < k and (cand[j] or (j + 1 < k and cand[j + 1])):
                    j += 1
                a0, a1 = (i * n, j * n)
                if (j - i) * 0.05 >= 0.4 and any((0 <= s0 - a1 <= bg_s * SR or a0 <= s0 <= a1 for s0 in starts)):
                    bgain[a0:a1] = 10 ** (-bg_db / 20)
                    log.append('breath guard: {0:.2f}–{1:.2f}s lowered {2} dB'.format(a0 / SR, a1 / SR, bg_db))
                i = j
            else:
                i += 1
        from scipy.ndimage import uniform_filter1d
        bed *= uniform_filter1d(bgain, int(0.03 * SR))[:, None]
    g = np.ones(T)
    if duck:
        target = np.where(speaking > 0, 10 ** (-duck / 20), 1.0)
        att, rel = (np.exp(-1 / (0.15 * SR)), np.exp(-1 / (0.5 * SR)))
        la = int(0.15 * SR)
        target = np.concatenate([target[la:], np.ones(la)])
        prev = 1.0
        for i in range(T):
            c = att if target[i] < prev else rel
            prev = c * prev + (1 - c) * target[i]
            g[i] = prev
    for e0, e1 in zip(*[np.flatnonzero(np.diff(np.r_[0, speaking, 0]) == d) for d in (1, -1)]):
        b = bed[e0:e1] * g[e0:e1, None] + shots[e0:e1]
        log.append('  voice {0:6.2f}s: voice {1:.1f} vs bed {2:.1f} LUFS'.format(e0 / SR, meter.integrated_loudness(voice[e0:e1]), meter.integrated_loudness(b)))
    fo = int(sc.get('fade_out', 4) * SR)
    mix = bed * g[:, None] + shots + voice
    if fo:
        mix[-fo:] *= np.linspace(1, 0, fo)[:, None]
    if a.peq:
        from . import peq
        mix = peq.apply(mix, Path(a.peq).read_text(encoding='utf-8'))
        log.append('PEQ {0} applied to the mix'.format(a.peq.split('/')[-1]))
    from scipy.ndimage import maximum_filter1d, minimum_filter1d, uniform_filter1d
    lim = 10 ** (-1 / 20)
    env = maximum_filter1d(np.abs(mix).max(axis=1), size=int(0.005 * SR))
    tg = np.minimum(1.0, lim / np.maximum(env, 1e-09))
    tg = minimum_filter1d(tg, size=int(0.01 * SR))
    tg = uniform_filter1d(tg, size=int(0.01 * SR))
    tg = np.minimum(tg, minimum_filter1d(np.minimum(1.0, lim / np.maximum(env, 1e-09)), size=int(0.002 * SR)))
    reduced = (tg < 0.999).mean()
    mix *= tg[:, None]
    log.append('limiter: {0:.2%} of samples reduced, max {1:.1f} dB; peak now {2:.1f} dBFS'.format(reduced, -20 * np.log10(tg.min()), 20 * np.log10(np.abs(mix).max())))
    log.append('mix {0:.1f} LUFS, voice offset +{1} LU, duck {2} dB'.format(meter.integrated_loudness(mix), voff, duck))
    import wave
    pcm = (np.clip(mix, -1, 1) * 32767).astype('<i2')
    with wave.open(a.out, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print('\n'.join(log))
if __name__ == '__main__':
    main()
