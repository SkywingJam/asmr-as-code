"""Block mixer for queued commands, inserts and two independent ear lanes."""
from __future__ import annotations
from pathlib import Path
import collections
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
import random
import sys
import threading
import time
import traceback
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
from . import levels, mix, peq, stroke
SR = 48000
ARC_MODEL = 'ir:ku100-D-near'
ARC_U = {'L': -90.0, 'C': 0.0, 'R': 90.0}  # where each side sits on the arc table (C: straight in front)
CFG = {'bed_fade_in_ms': 120,
 'bed_fade_out_ms': 200,
 'bed_lufs': -28.0,
 'span_cache': 'off',
 'async_bed': False,
 'stage_transitions': False,
 'bed_levels': None,
 'voice_offset': -1.5,
 'duck_db': 6.0,
 'voice_fade_in_ms': 120,
 'yield_auto': False,
 'gap_before': 0.5,
 'gap_after': 0.6,
 'search_s': 4.0,
 'dynamic_stroke_end': False,
 'protect_double': False,
 'onset_search_s': 10.0,
 'line_gap_s': 0.8,
 'trim_min_db': -15.0,
 'trim_max_db': 3.0,
 'voice_model': 'ir:ku100-D-near',
 'far_cap_db': -30.0,
 'switch_move_s': 2.5,
 'peq': None,
 'peq_makeup_db': 3.0,
 'talk_gap_ratio': 2.0,
 'talk_gap_jitter': 0.3,
 'talk_min_gap_s': 12.0,
 'main_voice': 'main',
 'pair_bed_db': -3.0,
 'paces': {'lively': {'share': 0.6, 'reply': (0.6, 1.4), 'cont': (1.2, 2.5), 'lull_s': 25},
           'easy': {'share': 0.4, 'reply': (1.0, 2.2), 'cont': (2.5, 5.0), 'lull_s': 60},
           'quiet': {'share': 0.22, 'reply': (2.0, 4.0), 'cont': (6.0, 12.0), 'lull_s': 150},
           'hush': {'share': 0.1, 'reply': (3.0, 6.0), 'cont': (15.0, 30.0), 'lull_s': None}},
 'pace_window_s': 90.0,
 'pair_place_s': 0.8,
 'close_breath_gap_s': 0.6,
 'pair_apart_s': 45.0,
 'pair_stagger': {'window_s': 80.0, 'drop_db': 30.0},
 'pair_level': {'window_s': 30.0, 'smooth_s': 10.0, 'max_db': 12.0},
 'mouth_pause': {'out_ms': 250, 'in_ms': 400, 'after_s': 0.4},
 'mouth_breath': {'sound_db': 45.0,
                  'own_db': 20.0,
                  'blow_db': 20.0,
                  'peak_db': 10.0,
                  'hole_s': 1.5,
                  'max_wait_s': 8.0,
                  'gap_s': 0.3,
                  'preroll_s': 0.4,
                  'min_blow_s': 1.0},
 'pair_together': {'every': [1, 2],
                   'max_hold_s': 8.0,
                   'margin_s': 0.5,
                   'ramp_ms': 80,
                   'breath_gap_s': 2.5,
                   'drop_db': 30.0,
                   'blow_db': 20.0,
                   'peak_db': 10.0},
 'tail_lift': None}
TAIL_LIFT = {'s': 1.0, 'ratio': 0.6, 'max_db': 9.0, 'gate_db': 24.0, 'under_db': 3.0}
ENV_HOP = 0.1
_ENV = {}
_ENV_LOCK = threading.Lock()

def _decode_env(path, t0, t1, sr=8000):
    import subprocess
    n = int(sr * ENV_HOP)
    p = subprocess.Popen(['ffmpeg', '-threads', '1', '-filter_threads', '1', '-loglevel', 'error', '-ss', str(t0), '-t', str(t1 - t0), '-i', path, '-ac', '2', '-ar', str(sr), '-f', 'f32le', '-'], stdout=subprocess.PIPE)
    out, rest = ([], b'')
    chunk = n * 2 * 4 * 600
    while True:
        b = p.stdout.read(chunk)
        if not b:
            break
        b = rest + b
        m = len(b) // (n * 8)
        rest = b[m * n * 8:]
        if m:
            x = np.frombuffer(b[:m * n * 8], np.float32).reshape(m, n, 2).astype(np.float64)
            out.append(10 * np.log10((x ** 2).mean(axis=1) + 1e-12))
    if p.wait() != 0 or not out:
        raise RuntimeError('ffmpeg could not read %s' % path)
    return np.concatenate(out)

def span_envelope(path, t0, t1):
    return _memo((path, t0, t1), lambda: _decode_env(path, t0, t1))

def _exhale_at(x):
    n = SR // 100
    m = len(x) // n
    db = 10 * np.log10((x[:m * n].reshape(m, n) ** 2).mean(axis=1) + 1e-12)
    q = db < db.max() - 45
    best, i = ((0, 0), 0)
    while i < m:
        if q[i]:
            j = i
            while j < m and q[j]:
                j += 1
            if i > 0 and j < m and (j - i > best[1] - best[0]):
                best = (i, j)
            i = j
        else:
            i += 1
    j = best[1]
    if j == 0:
        raise ValueError('no pause between the inhale and the blow')
    sm = 10 * np.log10(np.convolve(10 ** (db[j:] / 10), np.ones(5) / 5, mode='same') + 1e-12)
    k = j + int(np.argmax(sm > sm.max() - 27))
    return k * n

def _memo(key, make):
    with _ENV_LOCK:
        ent = _ENV.get(key)
        mine = ent is None
        if mine:
            ent = _ENV[key] = {'done': threading.Event(), 'env': None}
    if mine:
        try:
            ent['env'] = make()
        finally:
            if ent['env'] is None:
                with _ENV_LOCK:
                    _ENV.pop(key, None)
            ent['done'].set()
    else:
        ent['done'].wait()
    if ent['env'] is None:
        raise RuntimeError('could not make %s' % (key,))
    return ent['env']

def level_curve(env, ch, window_s, smooth_s, max_db):
    from scipy.ndimage import percentile_filter, uniform_filter1d
    lp = percentile_filter(env[:, ch], 95, size=max(1, int(round(window_s / ENV_HOP))), mode='nearest')
    lp = uniform_filter1d(lp, size=max(1, int(round(smooth_s / ENV_HOP))), mode='nearest')
    return np.clip(np.median(lp) - lp, -max_db, max_db)

def other_ear(e):
    return {'L': 'R', 'R': 'L'}.get(e)

def other_voice(line):
    v = line.get('voice') if isinstance(line, dict) else None
    return v if v and v != CFG['main_voice'] else None

def check_command(cmd):
    """Validate command fields before queue mutation or voice preparation."""
    if not isinstance(cmd, dict):
        raise ValueError('指令要是一个 JSON 对象')
    op = cmd.get('op')
    if not isinstance(op, str):
        raise ValueError('op 要是字符串')
    for field in ('who', 'voice', 'tool'):
        if field in cmd and (not isinstance(cmd[field], str) or not cmd[field].strip()):
            raise ValueError('%s 要是非空字符串' % field)
    sides = (None, 'L', 'R', 'both', 'keep') if op in ('bed', 'open') else (None, 'L', 'R', 'C') if op in ('say', 'talk') else (None, 'L', 'R')
    if cmd.get('side') == 'C' and 'C' not in sides:
        raise ValueError('side C（正前方）只给说话用（say、talk，或命令里 say 的那句）：%s 的音效都是贴着耳朵录的，没有正前方的录音' % op)
    if cmd.get('side') not in sides:
        raise ValueError('side 只能是 %s' % '、'.join(s for s in sides if s is not None))
    if op == 'say' and cmd.get('mode') not in (None, 'queue', 'insert'):
        raise ValueError('say.mode 只能是 queue 或 insert')
    for field in ('text', 'clip'):
        if field in cmd and not isinstance(cmd[field], str):
            raise ValueError('%s 要是字符串' % field)
    if (op == 'say' or op == 'talk' and 'lines' not in cmd) and not (cmd.get('text', '').strip() or cmd.get('clip', '').strip()):
        raise ValueError('%s 要有非空的 text 或 clip' % op)
    for field in ('pan', 'fade_in_ms'):
        if field in cmd:
            value = cmd[field]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError('%s 要是有限数字' % field)
            if field == 'fade_in_ms' and value < 0:
                raise ValueError('fade_in_ms 不能为负数')
    if 'then' in cmd:
        then = cmd['then']
        if not isinstance(then, dict):
            raise ValueError('then 要是一个 JSON 对象')
        if then.get('side') == 'C':
            raise ValueError('then.side 不能是 C：吹气只有贴着左耳或右耳的录音，没有正前方的')
        if then.get('side', 'same') not in ('same', 'L', 'R'):
            raise ValueError('then.side 只能是 same、L 或 R')
        if then.get('side', 'same') == 'same' and cmd.get('side') == 'C':
            raise ValueError('正前方（C）的这句后面接吹气，then.side 要写 L 或 R：吹气只有贴着左耳或右耳的录音')
        if 'shot' in then and (not isinstance(then['shot'], str) or not then['shot'].strip()):
            raise ValueError('then.shot 要是非空字符串')
        for field in ('gap', 'offset_db', 'fade_in_ms', 'fade_out_ms'):
            if field in then:
                value = then[field]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise ValueError('then.%s 要是有限数字' % field)
                if field != 'offset_db' and value < 0:
                    raise ValueError('then.%s 不能为负数' % field)
    if 'say' in cmd:
        line = cmd['say']
        if not isinstance(line, dict):
            raise ValueError('say 要是一个 JSON 对象')
        check_command(dict(line, op='say'))
    if op == 'seq':
        steps = cmd.get('steps')
        if not isinstance(steps, list) or not steps:
            raise ValueError('一串里没有步骤')
        for i, step in enumerate(steps):
            try:
                check_command(step)
            except ValueError as ex:
                raise ValueError('第 %d 步：%s' % (i + 1, ex)) from ex

def dry_voice(x, sr):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    if not len(x):
        return x
    n = max(1, int(0.005 * sr))
    m = len(x) // n + 1
    xp = np.pad(x, ((0, m * n - len(x)), (0, 0)))
    d = 10 * np.log10((xp.reshape(m, n, x.shape[1]) ** 2).mean(axis=(1, 2)) + 1e-12)
    thr = np.percentile(d, 90) - 12.0
    want = -np.minimum(np.maximum(thr - d, 0) * 1.5, 24.0)
    g = np.zeros(m)
    up, down = (1 - np.exp(-1.0), 1 - np.exp(-1 / 8.0))
    for i in range(m):
        prev = g[i - 1] if i else want[0]
        g[i] = prev + (want[i] - prev) * (up if want[i] > prev else down)
    gs = np.interp(np.arange(len(x)), np.arange(m) * n + n / 2, 10 ** (g / 20))
    return x * gs[:, None]

def lift_tail(x, sr, s=1.0, ratio=0.6, max_db=9.0, gate_db=24.0, under_db=3.0):
    from scipy.ndimage import maximum_filter1d
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    h = max(1, int(0.01 * sr))
    m = len(x) // h + 1
    if len(x) < 3 * h:
        return x
    xp = np.pad(x, ((0, m * h - len(x)), (0, 0)))
    e = (xp.reshape(m, h, x.shape[1]) ** 2).mean(axis=(1, 2))
    e = np.convolve(e, np.ones(3) / 3, mode='same')
    d = 10 * np.log10(e + 1e-12)
    speech = d > d.max() - 45
    if not speech.any():
        return x
    T = np.percentile(d[speech], 90) - under_db
    dm = maximum_filter1d(d, 13)
    want = np.clip((T - dm) * ratio, 0, max_db)
    want[dm < T - gate_db] = 0
    want[:max(0, np.nonzero(speech)[0][-1] - int(s * 100))] = 0
    if not want.any():
        return x
    g = np.zeros(m)
    up, down = (1 - np.exp(-1 / 3.0), 1 - np.exp(-1 / 8.0))
    for i in range(m):
        prev = g[i - 1] if i else 0.0
        g[i] = prev + (want[i] - prev) * (up if want[i] > prev else down)
    gs = np.interp(np.arange(len(x)), np.arange(m) * h + h / 2, 10 ** (g / 20))
    return x * gs[:, None]

def log(msg):
    print(time.strftime('%H:%M:%S'), msg, flush=True)

class SpanCache:
    """Per-engine LRU. Cache raw decoded windows, never a playback cursor or gain."""
    def __init__(self):
        self.entries = collections.OrderedDict()
        self.lock = threading.Lock()

    def get(self, key):
        with self.lock:
            if key in self.entries:
                self.entries.move_to_end(key)
                return self.entries[key]
        return None, None

    def put(self, key, data, lufs):
        with self.lock:
            if data is not None:
                data.flags.writeable = False
            self.entries[key] = (data, lufs)
            self.entries.move_to_end(key)
            while len(self.entries) > (4 if data is not None else 64):
                self.entries.popitem(last=False)


class Span:

    def __init__(self, source, span_i, start_s=None, ear=None, extra_db=0.0, level=False, cache=None, table=None):
        self.source, self.span_i = (source, span_i)
        sp = source['spans'][span_i]
        self.path = os.path.join(ROOT, source['file'])
        self.t0, self.t1, self.tool, self.side = (sp['start'], sp['end'], sp['tool'], sp['side'])
        self.one_ear_of_two = ear in ('L', 'R') and self.side == 'both'
        if self.one_ear_of_two:
            self.side = ear
        self.n_total = int((self.t1 - self.t0) * SR)
        self.lock = threading.Lock()
        self.dlock = threading.Lock()
        self.loading = False
        s = self.t0 if start_s is None else min(max(self.t0, start_s), max(self.t0, self.t1 - 20))
        self.base = int((s - self.t0) * SR)
        mode = CFG['span_cache']
        key = None
        data = measured = None
        if cache is not None and mode in ('lufs', 'pcm') and not level:
            st = os.stat(self.path)
            key = (mode, self.path, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns,
                   self.t0, self.t1, self.base, self.side, self.one_ear_of_two, CFG['far_cap_db'])
            data, measured = cache.get(key)
        self.data = data if data is not None else self._decode(self.base, 60)
        self.staggered = False
        self.curve = None
        l = measured
        if level and self.one_ear_of_two:
            try:
                env = span_envelope(self.path, self.t0, self.t1)
                db = level_curve(env, 'LR'.index(self.side), **CFG['pair_level'])
                self.curve = ((np.arange(len(db)) + 0.5) * ENV_HOP, 10 ** (db / 20))
                l = _memo((self.path, self.t0, self.t1, self.side, 'lufs'), self._level_lufs)
            except Exception as ex:
                log('level curve: %s' % ex)
                self.curve = None
        if l is None and table and self.n_total - self.base > 3 * SR:
            l = levels.lookup(table, source, span_i, self.base, CFG)
            if l is not None and key is not None:
                cache.put(key, self.data if mode == 'pcm' else None, l)
        if l is None:
            ref = self.data[:SR * 30].astype(np.float64)
            _, l = mix.to_lufs(ref, CFG['bed_lufs']) if len(ref) > SR * 3 else (None, CFG['bed_lufs'])
            if key is not None and np.isfinite(l):
                cache.put(key, self.data if mode == 'pcm' else None, l if len(self.data) > SR * 3 else None)
        self.gain = 10 ** ((CFG['bed_lufs'] - l + sp.get('bed_db', source.get('bed_db', 0)) + extra_db) / 20)
        self.fade_in = max(source.get('fade_in_ms', 0), CFG['bed_fade_in_ms']) / 1000.0

    def _decode(self, idx, dur):
        t = self.t0 + idx / SR
        dur = min(dur, self.t1 - t)
        if dur <= 0:
            return np.zeros((0, 2), np.float32)
        n = int(round(dur * SR))
        if self.side in ('L', 'R') and CFG.get('far_cap_db') is not None:
            pre = min(1.0, t)
            x = mix.load(self.path, t - pre, dur + pre + 1.0).astype(np.float32)
            x = mix.far_cap(x, self.side, CFG['far_cap_db'], **{'floor_margin_db': -200.0} if self.one_ear_of_two else {})
            k = int(round(pre * SR))
            return x[k:k + n]
        return mix.load(self.path, t, dur).astype(np.float32)[:n]

    def _extend(self):
        try:
            with self.dlock:
                with self.lock:
                    nxt = self.base + len(self.data)
                if nxt >= self.n_total:
                    return
                more = self._decode(nxt, 60)
                with self.lock:
                    if self.base + len(self.data) == nxt:
                        self.data = np.concatenate([self.data, more])
        except Exception:
            log('span decode failed\n' + traceback.format_exc())
        finally:
            self.loading = False

    def get(self, i, n):
        with self.lock:
            have_end = self.base + len(self.data)
        if i + n > have_end and have_end < self.n_total:
            self._extend()
        out = np.zeros((n, 2))
        with self.lock:
            a = max(i, self.base)
            b = min(i + n, self.base + len(self.data))
            if b > a:
                out[a - i:b - i] = self.data[a - self.base:b - self.base]
        if self.curve is not None:
            out *= self._curve_gain(i, n)[:, None]
        return out * self.gain

    def _level_lufs(self):
        n = min(self.n_total, 120 * SR)
        i = (self.n_total - n) // 2
        x = self._decode(i, n / SR).astype(np.float64)
        return mix.to_lufs(x * self._curve_gain(i, len(x))[:, None], CFG['bed_lufs'])[1]

    def _curve_gain(self, i, n):
        return np.interp((i + np.arange(n)) / SR, self.curve[0], self.curve[1])

    def prefetch(self, i):
        with self.lock:
            ahead = self.base + len(self.data) - i
            behind = i - self.base
            if behind > 40 * SR:
                cut = behind - 30 * SR
                self.data = self.data[cut:]
                self.base += cut
        if ahead < 20 * SR and self.base + len(self.data) < self.n_total and (not self.loading):
            self.loading = True
            threading.Thread(target=self._extend, daemon=True).start()

class BedClip:

    def __init__(self, span, mix_start, src_i, fade_in_s):
        self.span, self.mix_start, self.src_i0 = (span, mix_start, src_i)
        self.owner = None
        self.fade_in = max(1, int(fade_in_s * SR))
        self.stop_at = None
        self.fade_out = int(CFG['bed_fade_out_ms'] / 1000 * SR)
        self.lag = 0
        self.mute = []

    def src_index(self, mt):
        return self.src_i0 + (mt - self.mix_start) - self.lag

    def upcoming(self, mt, n):
        return self.span.get(self.src_index(mt), n)

    def render(self, t, n, mouth=None, jumps=None):
        out = np.zeros((n, 2))
        a, b = (max(t, self.mix_start), t + n)
        if self.stop_at is not None:
            b = min(b, self.stop_at + self.fade_out)
        if b <= a:
            return out
        if mouth is None:
            x = self.span.get(self.src_index(a), b - a)
            pos = self.src_index(a) + np.arange(b - a) if self.mute else None
        else:
            gm = mouth[a - t:b - t]
            adv = gm > 0
            pos = self.src_index(a) + np.concatenate([[0], np.cumsum(adv)[:-1]])
            for r, f in jumps or ():
                if a <= r < b:
                    d = max(0, int(f(int(pos[r - a]))) - int(pos[r - a]))
                    pos[r - a:] += d
                    self.lag -= d
            x = self.span.get(int(pos[0]), int(pos[-1] - pos[0]) + 1)[pos - pos[0]] * gm[:, None]
            self.lag += int((~adv).sum())
        k = np.arange(a, b)
        ramp_in = np.clip((k - self.mix_start) / self.fade_in, 0, 1)
        env = 0.5 - 0.5 * np.cos(np.pi * ramp_in)
        if self.stop_at is not None:
            ramp_out = np.clip((k - self.stop_at) / self.fade_out, 0, 1)
            env *= 0.5 + 0.5 * np.cos(np.pi * ramp_out)
        if self.mute:
            x = x.copy()
            for ch, until in self.mute:
                x[pos < until, ch] = 0
            self.mute = [(ch, until) for ch, until in self.mute if pos[-1] < until]
        out[a - t:b - t] = x * env[:, None]
        self.span.prefetch(self.src_index(b))
        return out

    def done(self, t):
        if self.stop_at is not None and t >= self.stop_at + self.fade_out:
            return True
        return self.src_index(t) >= self.span.n_total

class Engine:

    def __init__(self, catalog_path, tts=None, duo=False):
        self.catalog = json.loads(Path(catalog_path).read_text(encoding='utf-8'))
        self.asset_root = os.path.dirname(os.path.abspath(catalog_path))
        for source in self.catalog['sources']:
            source['file'] = os.path.join(self.asset_root, source['file'])
        self.sources = [s for s in self.catalog['sources'] if s['status'] in ('approved', 'trial', 'duo_only')]
        self.duo = bool(duo)
        self.tts = tts
        self.t = 0
        self.clips = []
        self.voices = []
        self.duck = 1.0
        self.trim_db = 0.0
        self.trim_gain = 1.0
        self.lim_gain = 1.0
        self.lim_buf = np.zeros((self.LIM_LOOKAHEAD, 2))
        self.busy_until = 0
        self.voice_end = 0
        self.voice_at = None      # where the last line was heard: L, R or C
        self.voice_at_of = {}     # the same for each voice, so a switch line starts where its own voice last was
        self.inserts = []
        self.queue = collections.deque()
        self.talk = collections.deque()
        self.n_actions = 0
        self.talk_said = self.talk_dropped = 0
        self.talk_voices = {}
        self.talk_cut = 0
        self.held_until = 0
        self.released_at = -10 ** 12
        self.qlock = threading.Lock()
        self.span_cache = SpanCache()
        self.levels = levels.read(CFG['bed_levels'])
        self.loader = ThreadPoolExecutor(max_workers=1, thread_name_prefix='bed') if CFG['async_bed'] is True else None
        self.stage = bool(self.loader and CFG['stage_transitions'] is True)
        self.reserved = None
        self.positions = {}
        self.history = collections.deque(maxlen=40)
        self.now_playing = None
        self.paused = False
        self.stems = None
        self.actions = []
        self.lane_actions = []
        self.pair = None
        self.plane = None
        self.pqueue = collections.deque()
        self.pace = dict(CFG['paces']['easy'], name='easy')
        self.last_speaker = None
        self.spoken = collections.deque(maxlen=200)
        self.mouth_lines = []
        self.together = None
        self.mouth_waits = []
        self.together_rng = None
        self.recent_lines = collections.deque(maxlen=16)
        self.closing = None
        self.peq = None
        if CFG.get('peq'):
            pre, filters = peq.parse(Path(os.path.join(ROOT, CFG['peq'])).read_text(encoding='utf-8'))
            sos = np.array([np.r_[b, a] for b, a in (peq.coeffs(*f) for f in filters)] or [[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]])
            self.peq = (sos, np.zeros((len(sos), 2, 2)), 10 ** ((pre + CFG['peq_makeup_db']) / 20))
        sp = os.path.join(self.asset_root, self.catalog.get('shots', 'shots.json'))
        self.shots = json.loads(Path(sp).read_text(encoding='utf-8')) if os.path.exists(sp) else {}
        for entries in self.shots.values():
            for entry in entries:
                entry['file'] = os.path.join(os.path.dirname(sp), entry['file'])

    def setup_pair(self, main_ear, partner):
        main = CFG['main_voice']
        self.duo = True
        self.pair = {'main': main, 'partner': partner, 'ears': {main: main_ear, partner: other_ear(main_ear)}, 'swaps': 0}
        self.plane = {'who': partner, 'tool': None, 'clip': None, 'paused': False, 'last': None}
        threading.Thread(target=self._warm_envelopes, daemon=True).start()

    def _warm_envelopes(self):
        for src, si in self._split_spans():
            try:
                span_envelope(os.path.join(ROOT, src['file']), src['spans'][si]['start'], src['spans'][si]['end'])
                if self.catalog['tools'][src['spans'][si]['tool']].get('pair_level') == 'sounding':
                    for ear in ('L', 'R'):
                        Span(src, si, ear=ear, level=True)
            except Exception as ex:
                log('envelope: %s' % ex)

    def _split_spans(self):
        return [(s, i) for s in self.sources if self._usable(s) for i, sp in enumerate(s['spans']) if sp['side'] == 'both' and (not sp.get('off')) and (self.catalog['tools'].get(sp['tool'], {}).get('pair') == 'split')]

    def pair_tool_ok(self, tool, duo=None):
        sides = {sp['side'] for s in self.sources if self._usable(s, duo) for sp in s['spans'] if sp['tool'] == tool and (not sp.get('off'))}
        return {'L', 'R'} <= sides or ('both' in sides and self.catalog['tools'].get(tool, {}).get('pair') == 'split')

    def pair_tools_text(self, tool):
        info = self.catalog['tools'].get(tool)
        ok = '、'.join((t['zh'] for t in self.tools(duo=True, pair=True)))
        head = '%s是两只耳朵一起录的，适合一个人的场次。' % info['zh'] if info else ''
        return '%s双人场次两只耳朵用同一种工具，可以用：%s。' % (head, ok)

    def set_pace(self, name):
        if name in CFG['paces'] and name != self.pace.get('name'):
            self.pace = dict(CFG['paces'][name], name=name)
            self._note('pace %s' % name)

    def line_who(self, item_or_line):
        line = item_or_line.get('line') if isinstance(item_or_line, dict) and 'cmd' in item_or_line else item_or_line
        return other_voice(line) or CFG['main_voice']

    def ear_of(self, who):
        return self.pair['ears'].get(who) if self.pair else None

    def _pair_bed_db(self):
        return CFG['pair_bed_db'] if self.pair else 0.0

    def reserve_opening(self, cmd):
        # Keep this outside the live queue even if the stream pulls silent blocks.
        self.reserved = self._submit(cmd, reserve=True)
        self._prime(self.reserved)

    def discard(self):
        self.reserved = None
        if self.loader:
            self.loader.shutdown(wait=False, cancel_futures=True)

    def submit(self, cmd):
        if self.reserved and self.reserved['cmd'] is cmd:
            with self.qlock:
                opening, self.reserved = self.reserved, None
                self.queue.append(opening)
            return opening['id']
        r = self._submit(cmd)
        return r if isinstance(r, str) else r['id']

    def submit_seq(self, cmds):
        self.check_seq(cmds)
        first = self._submit(cmds[0], checked=True)
        after = first if cmds[0].get('op') == 'say' and cmds[0].get('mode') == 'insert' else None
        ids = [first] + [self._submit(c, after=after, checked=True) for c in cmds[1:]]
        return [r if isinstance(r, str) else r['id'] for r in ids]

    def check_seq(self, cmds):
        if not isinstance(cmds, list) or not cmds:
            raise ValueError('一串里没有步骤')
        duo = self.duo_ahead()
        for i, c in enumerate(cmds):
            try:
                check_command(c)
                duo = duo or bool(other_voice(self._line_of(c)))
                self._check(c, duo)
            except ValueError as ex:
                raise ValueError('第 %d 步：%s' % (i + 1, ex))

    @staticmethod
    def _line_of(cmd):
        op = cmd.get('op') if isinstance(cmd, dict) else None
        return cmd.get('say') if op in ('bed', 'side', 'stop', 'resume', 'swap') else cmd if op in ('say', 'talk') else None

    def duo_ahead(self):
        if self.duo:
            return True
        with self.qlock:
            items = list(self.queue) + list(self.inserts) + list(self.talk)
        return any((other_voice(it.get('line')) and (not it['error']) for it in items))

    def _check(self, cmd, duo):
        check_command(cmd)
        op = cmd.get('op')
        if op not in ('bed', 'side', 'say', 'stop', 'resume', 'trim', 'talk', 'swap'):
            raise ValueError('不认识的指令：%r' % op)
        if op == 'swap' and (not self.pair):
            raise ValueError('swap 只在双人场次用（两人一起换边）；一个人的场次用 side')
        if op == 'bed' and self.pair:
            if not self.pair_tool_ok(cmd.get('tool'), duo=duo):
                raise ValueError(self.pair_tools_text(cmd.get('tool')))
        elif op == 'bed' and (not self._spans_for(cmd.get('tool'), None if cmd.get('side') == 'keep' else cmd.get('side'), duo=duo)):
            raise ValueError('没有这个音效或这只耳朵：%s %s（用 tools 看有哪些）' % (cmd.get('tool'), '' if cmd.get('side') in (None, 'keep') else cmd.get('side')))
        if op == 'talk' and (not (str(cmd.get('text') or '').strip() or cmd.get('clip'))):
            raise ValueError('talk 没有话')

    def _waits(self, item):
        a = item.get('after')
        if a is None:
            return False
        if 'end' in a:
            return self.t < a['end']
        return any((x is a for x in self.inserts))

    def _supersede(self, cmd, partner):
        """Called with qlock held. Explicit sequences always retain their order."""
        op = cmd['op']
        if cmd.get('auto') or op not in ('bed', 'side', 'swap', 'stop'):
            return False
        stop_first = False
        for pending in list(self.queue):
            if pending['sequence']:
                continue
            old = pending['cmd']
            loading = pending.get('loading')
            # A priority stop can arrive between submit and the first mixer tick.
            if loading is None and not (self.stage and op == 'stop' and cmd.get('now')
                                        and old['op'] in ('bed', 'side', 'swap')):
                continue
            if self.pair and op == 'stop' and not old.get('auto'):
                skip = pending.setdefault('skip', set())
                skip.add('partner' if partner else 'main')
                stop_first = not partner
                if not skip.issuperset(pending.get('group', ('main', 'partner'))):
                    continue
            elif (op == 'stop' and not cmd.get('now') and not old.get('auto')
                  and not (self.stage and pending['line']) and loading.done()):
                continue  # Preserve a ready manual bed for a natural stop.
            if loading is not None:
                loading.cancel()
            self.queue.remove(pending)
        return stop_first

    def _submit(self, cmd, after=None, checked=False, reserve=False):
        if not checked:
            self._check(cmd, self.duo_ahead() or bool(other_voice(self._line_of(cmd))))
        op = cmd.get('op')
        line = self._line_of(cmd)
        who = cmd.get('who') or CFG['main_voice']
        partner = bool(self.pair) and who == self.pair['partner']
        if partner and line is not None and (not line.get('voice')):
            line = dict(line, voice=who)
        if op == 'trim':
            self.trim_db = float(np.clip(self.trim_db + float(cmd.get('db', -3)), CFG['trim_min_db'], CFG['trim_max_db']))
            self._note('bed trim %+.1f dB' % self.trim_db)
            return 'trim'
        item = {'cmd': cmd, 'line': line, 'voice': None, 'ready': threading.Event(), 'error': None, 'id': '%d' % (time.time() * 1000), 'after': after}
        lane_op = partner and (op in ('stop', 'resume') or (op == 'bed' and bool(cmd.get('auto'))))
        if self.pair and op in ('side', 'swap'):
            item['swap'] = True
        if op in ('bed', 'side', 'stop', 'resume', 'swap') and (not cmd.get('auto')) and (not lane_op):
            self.n_actions += 1
        item['n'] = self.n_actions
        item['jitter'] = random.uniform(1 - CFG['talk_gap_jitter'], 1 + CFG['talk_gap_jitter'])
        item['u'] = random.random()
        if not line:
            item['ready'].set()
        elif self.pair:
            item['id'] += '-%d' % random.randrange(10 ** 6)
            self.recent_lines.append({'id': item['id'], 'who': self.line_who(line), 'text': line.get('text') or '', 'said': False})
        if op == 'say' and cmd.get('fresh'):
            self._quiet_talk(keep_unsaid=False, who=self.line_who(line) if self.pair else None)
        item['sequence'] = checked
        with self.qlock:
            stop_first = self.loader and not checked and self._supersede(cmd, partner)
            if cmd.get('close') or reserve:
                pass
            elif lane_op:
                item['lane'] = 'partner'
                self.pqueue.append(item)
            elif op == 'say' and cmd.get('mode') == 'insert':
                self.inserts.append(item)
            elif op == 'talk':
                self.talk.append(item)
            elif stop_first or cmd.get('now'):
                self.queue.appendleft(item)
            else:
                self.queue.append(item)
        if line:
            threading.Thread(target=self._prepare_voice, args=(item, line), daemon=True).start()
        self._note('%s %s%s' % ('insert' if op == 'say' and cmd.get('mode') == 'insert' else 'talk' if op == 'talk' else 'queued', json.dumps(cmd, ensure_ascii=False), ' (after the insert)' if after else ''))
        return item

    def _prepare_voice(self, item, line):
        try:
            if line.get('clip'):
                path = os.path.join(self.asset_root, line['clip']) if not os.path.isabs(line['clip']) else line['clip']
            else:
                if not self.tts:
                    raise RuntimeError('no TTS available here; pass a clip path')
                guest = other_voice(line)
                path = self.tts(line['text'], voice=guest) if guest else self.tts(line['text'])
            x = mix.load(path)
            if CFG.get('tail_lift'):
                x = lift_tail(x, SR, **CFG['tail_lift'])
            target = CFG['bed_lufs'] + CFG['voice_offset']
            e = {'side': line.get('side'), 'pan': line.get('pan', 0), 'model': CFG['voice_model']}
            y, l = mix.to_lufs(mix.place_voice(x, e), target)
            item['voice'] = self._finish(y, line, line.get('side'), item)
            pair_line = bool(self.pair) and (item['cmd'].get('op') in ('say', 'talk', 'bed') or item.get('lane') == 'partner' or (item.get('swap') and other_voice(line)))
            centre = line.get('side') == 'C'
            if (pair_line or (item['cmd'].get('op') == 'say' and (not line.get('side')) and (not line.get('pan')))) and (not centre):
                item['ears'] = {}
                for s in ('L', 'R'):
                    ys, _ = mix.to_lufs(mix.place_voice(x, dict(e, side=s)), target)
                    item['ears'][s] = self._finish(ys, line, s, item)
            item['fixed_ear'] = bool(other_voice(line) and line.get('side') in ('L', 'R', 'C'))
            moves = CFG.get('switch_move_s') and CFG['voice_model'] == ARC_MODEL
            gain = lambda lu: 10 ** ((target - lu) / 20) if np.isfinite(lu) else 1.0
            if item['cmd'].get('op') in ('side', 'bed', 'swap') and (not item['fixed_ear']) and (not pair_line) and centre:
                # said from the front while the hands change ears: the voice comes from the old ear to 0°
                item['variants'] = {'C': item['voice']}
                if moves:
                    for frm in ('L', 'R'):
                        ym = mix.move_voice(x, ARC_U[frm], 0.0, CFG['switch_move_s']) * gain(l)
                        item['variants'][frm, 'C'] = self._finish(ym, line, 'C', item)
            elif item['cmd'].get('op') in ('side', 'bed', 'swap') and (not item['fixed_ear']) and (not pair_line):
                item['variants'] = {}
                for s in ('L', 'R'):
                    ys, ls = mix.to_lufs(mix.place_voice(x, dict(e, side=s)), target)
                    item['variants'][s] = self._finish(ys, line, s, item)
                    if moves:
                        for frm in ('R' if s == 'L' else 'L', 'C'):
                            ym = mix.move_voice(x, ARC_U[frm], ARC_U[s], CFG['switch_move_s']) * mix.arc_scale(s) * gain(ls)
                            item['variants'][frm, s] = self._finish(ym, line, s, item)
            if other_voice(line) and (not self.duo):
                self.duo = True
                self._note("duo session (a line in %s's voice is ready)" % other_voice(line))
        except Exception as ex:
            item['error'] = '%s: %s' % (type(ex).__name__, ex)
            log('voice failed\n' + traceback.format_exc())
        finally:
            item['ready'].set()

    def _finish(self, y, line, side, item):
        y = y.copy()
        fi = min(len(y), int(line.get('fade_in_ms', CFG['voice_fade_in_ms']) / 1000 * SR))
        if fi > 0:
            y[:fi] *= np.linspace(0, 1, fi)[:, None] ** 2
        fo = min(len(y), int(0.03 * SR))
        y[-fo:] *= np.linspace(1, 0, fo)[:, None]
        then = line.get('then')
        if then:
            s = then.get('side', 'same')
            if s == 'same':
                s = side if side in ('L', 'R') else random.choice('LR')
            pool = [p for p in self.shots.get(then.get('shot', 'breath'), []) if p['side'] == s and (not p.get('off'))]
            if not pool:
                raise RuntimeError('no %s shot for side %s' % (then.get('shot'), s))
            pick = random.choice(pool)
            z = mix.load(os.path.join(ROOT, pick['file']))
            z, _ = mix.to_lufs(z, CFG['bed_lufs'] + float(then.get('offset_db', 0)))
            fi_, fo_ = (int(float(then.get('fade_in_ms', 120)) / 1000 * SR), int(float(then.get('fade_out_ms', 250)) / 1000 * SR))
            z[:fi_] *= (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fi_)))[:, None]
            z[-fo_:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fo_)))[:, None]
            gap = np.zeros((int(float(then.get('gap', 0.25)) * SR), 2))
            y = np.concatenate([y, gap, z])
            item['shot'] = pick['file']
        if not np.all(np.isfinite(y)):
            raise ValueError('the line came out empty or broken (silent audio?)')
        return y

    def offered(self, tool):
        return self.catalog['tools'].get(tool, {}).get('offered') is not False

    def _usable(self, src, duo=None):
        return src['status'] != 'duo_only' or (self.duo if duo is None else duo)

    def _spans_for(self, tool, side, duo=None):
        out, both = ([], [])
        for s in self.sources:
            if not self._usable(s, duo):
                continue
            for i, sp in enumerate(s['spans']):
                if sp['tool'] == tool and (not sp.get('off')) and (side is None or sp['side'] == side):
                    out.append((s, i))
                elif self.pair and side in ('L', 'R') and (sp['tool'] == tool) and (not sp.get('off')) and (sp['side'] == 'both') and (self.catalog['tools'].get(tool, {}).get('pair') == 'split'):
                    both.append((s, i))
        return out or both

    def _current(self):
        live = [c for c in self.clips if c.stop_at is None and c.owner is None]
        return live[-1] if live else None

    def warm_tail(self, tool, side):
        """Call before playback, outside the mixer lock. No random draws or queued commands."""
        if CFG['span_cache'] in ('lufs', 'pcm') and not self.pair:
            for src, si in self._spans_for(tool, side):
                sp = src['spans'][si]
                if sp['end'] - sp['start'] <= 40:
                    Span(src, si, sp['end'], cache=self.span_cache)

    def _choose(self, tool, side, owner=None, at=None, group=False):
        cands = self._spans_for(tool, side)
        if not cands:
            return None
        src, si = random.choice(cands)
        resume_at = self.positions.get(self._pos_key(src, si, owner))
        sp = src['spans'][si]
        if resume_at is not None and resume_at > sp['end'] - 30:
            resume_at = None
        start_s = resume_at if resume_at is not None else sp['start'] + random.uniform(0, max(0, (sp['end'] - sp['start']) * 0.5))
        if group:
            return src, si, start_s, False
        start_s, staggered = self._apart(src, si, start_s, owner, self.t if at is None else at)
        return src, si, start_s, staggered

    def _pick_span(self, tool, side, ear=None, owner=None, at=None):
        selected = self._choose(tool, side, owner, at)
        if not selected:
            return None
        src, si, start_s, staggered = selected
        level = bool(self.pair) and self.catalog['tools'].get(tool, {}).get('pair_level') == 'sounding'
        span = Span(src, si, start_s, ear=ear, extra_db=self._pair_bed_db(), level=level, cache=self.span_cache)
        span.staggered = staggered
        return (src, si, span)

    @staticmethod
    def _pos_key(src, si, owner):
        return (src['id'], si) if owner is None else (src['id'], si, owner)

    def _apart(self, src, si, start_s, owner, at, peer=None):
        if not self.pair:
            return (start_s, False)
        other = peer or (self._current() if owner else self._lane_clip())
        if other is None or other.span.source['id'] != src['id'] or other.span.span_i != si:
            return (start_s, False)
        sp, gap = (src['spans'][si], CFG['pair_apart_s'])
        o = other.span.t0 + other.src_index(at) / SR
        if other.span.one_ear_of_two and other.span.side in ('L', 'R'):
            try:
                return (self._stagger(src, si, o, 'LR'.index(other.span.side)), True)
            except Exception as ex:
                self._note('stagger: %s, kept apart only' % ex)
        if abs(start_s - o) >= gap:
            return (start_s, False)
        for cand in (o + gap, o - gap):
            if sp['start'] <= cand <= sp['end'] - 30:
                return (cand, False)
        return (start_s, False)

    def _stagger(self, src, si, o, oc):
        sp = src['spans'][si]
        env = span_envelope(os.path.join(ROOT, src['file']), sp['start'], sp['end'])
        act = env > np.percentile(env, 95, axis=0) - CFG['pair_stagger']['drop_db']
        io = int(round((o - sp['start']) / ENV_HOP))
        w = min(int(round(CFG['pair_stagger']['window_s'] / ENV_HOP)), len(act) - io)
        nq = len(act) - w
        if w <= 0 or nq <= 0:
            raise ValueError("the other ear is at the span's end")
        ref = act[io:io + w, oc].astype(np.float64)
        mine = act[:, 1 - oc].astype(np.float64)
        both = np.correlate(mine, ref, mode='valid')[:nq]
        cs = np.concatenate([[0.0], np.cumsum(mine)])
        either = ref.sum() + (cs[w:w + nq] - cs[:nq]) - both
        score = either / w - both / w
        q = np.arange(nq)
        score[np.abs(q - io) < int(round(CFG['pair_apart_s'] / ENV_HOP))] = -np.inf
        best = int(np.argmax(score))
        if not np.isfinite(score[best]):
            raise ValueError("no start far enough from the other ear's")
        s = sp['start'] + best * ENV_HOP
        self._note('stagger: %s at %s from %.1fs (other ear at %.1fs): either ear %.0f%%, both %.0f%% over %.0fs' % (sp['tool'], 'LR'[1 - oc], s, o, either[best] / w * 100, both[best] / w * 100, w * ENV_HOP))
        return s

    @staticmethod
    def _onset(span):
        if span.staggered:
            return 0
        n = int(CFG['onset_search_s'] * SR)
        return mix.stroke_onset(span.get(span.base, n), 0, n - SR // 2)

    def _lane_clip(self):
        c = self.plane and self.plane.get('clip')
        return c if c is not None and c.stop_at is None else None

    def _start_lane(self, tool, ear, at, prepared=None):
        got = prepared[0] if prepared else self._pick_span(tool, ear, ear=ear, owner='partner', at=at)
        if not got:
            self._note('partner: no span for %s/%s' % (tool, ear))
            return None
        src, si, span = got
        on = prepared[1] if prepared else self._onset(span)
        clip = BedClip(span, at, span.base + on, span.fade_in)
        clip.owner = 'partner'
        self.clips.append(clip)
        self.plane.update(clip=clip, tool=tool, paused=False, last=tool)
        self._lane_action(self.plane['who'], tool, span.side, at)
        self._note('partner bed %s/%s from %s, starts +%.2fs' % (tool, span.side, src['id'], (at - self.t) / SR))
        return clip

    def _stop_lane(self, at=None):
        cur = self._lane_clip()
        if cur is None:
            pending = self.plane.get('clip')
            if pending is not None and pending.mix_start > self.t and (pending in self.clips):
                self.clips.remove(pending)
            return self.t + int(0.2 * SR)
        if cur.mix_start > self.t:
            self.clips.remove(cur)
            self.plane['clip'] = None
            return self.t + int(0.2 * SR)
        stop = at if at is not None else self._stop_point(cur)
        cur.stop_at = stop
        self.positions[self._pos_key(cur.span.source, cur.span.span_i, 'partner')] = cur.span.t0 + cur.src_index(stop) / SR
        self.plane['clip'] = None
        return stop

    def _run_partner(self, item):
        cmd, op, lane = (item['cmd'], item['cmd']['op'], self.plane)
        ear = self.ear_of(lane['who'])
        if op == 'resume' and (not lane['paused']):
            return
        tool = lane['last'] if op == 'resume' else cmd.get('tool') if op == 'bed' else None
        if op == 'resume' and (not tool):
            return
        if op == 'bed' and cmd.get('auto') and (lane['paused'] or lane['tool'] != tool):
            return
        stop = self._stop_lane()
        nxt = stop
        voice = None if item['error'] else item.get('ears', {}).get(ear, item['voice'])
        if voice is not None:
            v0 = max(stop + int(CFG['gap_before'] * SR), self.voice_end + int(CFG['line_gap_s'] * SR))
            self._put_voice(v0, voice, item)
            nxt = v0 + len(voice)
        if op == 'stop':
            lane.update(paused=True, tool=None)
            self._lane_action(lane['who'], None, None, stop)
            self._note('partner stop at +%.2fs' % ((stop - self.t) / SR))
            return
        self._start_lane(tool, ear, nxt + int(CFG['gap_after'] * SR))

    def _put_voice(self, v0, voice, item=None):
        self.voices.append((v0, voice))
        self.voice_end = max(self.voice_end, v0 + len(voice))
        self._spoke(v0, voice, item)

    def _line_voice(self, item):
        return self.line_who(item) if item is not None and item.get('line') else CFG['main_voice']

    def _spoke(self, start, voice, item):
        self.spoken.append((start, start + len(voice)))
        if item is not None and item.get('line'):
            np_ = self.now_playing or {}
            side = item['line'].get('side') or (self.ear_of(self.line_who(item)) if self.pair else None) or np_.get('side')
            self.voice_at = side if side in ('L', 'R', 'C') else None
            self.voice_at_of[self.line_who(item)] = self.voice_at
        self.mouth_lines.append([start, start + len(voice), self._line_voice(item)])
        if item is not None and item.get('line'):
            self.last_speaker = self.line_who(item)
            for r in self.recent_lines:
                if r['id'] == item['id']:
                    r['said'] = True

    def _lane_action(self, who, tool, side, at):
        a = next((x for x in reversed(self.lane_actions) if x['who'] == who), None)
        if a and (a['tool'], a['side']) == (tool, side):
            return
        self.lane_actions.append({'who': who, 'tool': tool, 'side': side, 't': at})

    def _run_swap(self, item):
        main, partner = (self.pair['main'], self.pair['partner'])
        old = self.pair['ears'][main]
        new_main, new_partner = (other_ear(old), old)
        parts, skip = item.get('parts', {}), item.get('skip', ())
        cur, stop = (None, self.t) if 'main' in skip else self._stop_main(self._planned(item, self._current()))
        lane_was = self.plane['tool'] if not self.plane['paused'] else None
        if 'partner' in skip:
            lane_was = None
        pstop = self._stop_lane(self._planned(item, self._lane_clip())) if lane_was else stop
        nxt = max(stop, pstop)
        voice, v0, moving, dest = (None if item['error'] else item['voice'], None, False, None)
        if voice is not None:
            if self.line_who(item) == main and item.get('variants'):
                dest = 'C' if item['line'].get('side') == 'C' else new_main
                start = self._move_start(self.voice_at_of.get(main), old, dest)
                moving = bool(CFG.get('switch_move_s')) and start != dest and (start, dest) in item['variants']
                voice = item['variants'][start, dest] if moving else item['variants'].get(dest, voice)
            else:
                voice = item.get('ears', {}).get(new_partner, voice)
            v0 = max(nxt + int(CFG['gap_before'] * SR), self.voice_end + int(CFG['line_gap_s'] * SR))
            self._put_voice(v0, voice, item)
            if dest:
                self.voice_at = self.voice_at_of[main] = dest
            nxt = v0 + len(voice)
        b0 = nxt + int(CFG['gap_after'] * SR)
        if moving:
            b0 = max(b0, v0 + int(CFG['switch_move_s'] * SR))
        self.pair['ears'] = {main: new_main, partner: new_partner}
        self.pair['swaps'] += 1
        self._note('swap: %s now %s, %s now %s' % (main, new_main, partner, new_partner))
        if not self.paused and self._last and 'main' not in skip:
            self._start_main(self._last[0], new_main, b0, parts.get('main'))
        elif self._stopped:
            self._stopped = dict(self._stopped, side=new_main)
        if lane_was:
            self._start_lane(lane_was, new_partner, b0 + int(0.3 * SR), parts.get('partner'))
        self.busy_until = b0

    @staticmethod
    def _move_start(heard_at, bed_was, dest):
        """Where a switch line starts. To the front (C): from where the voice was last heard, else from the bed's old ear;
        already in front, it stays. To an ear: from the front if the last line was there, else from the bed's old ear."""
        if dest == 'C':
            return heard_at if heard_at in ('L', 'R', 'C') else bed_was
        return 'C' if heard_at == 'C' else bed_was

    def _stop_main(self, at=None):
        cur = self._current()
        if cur is not None and cur.mix_start > self.t:
            self.clips.remove(cur)
            ringing = [c for c in self.clips if c.owner is None and c.stop_at is not None and (c.stop_at + c.fade_out > self.t)]
            cur = max(ringing, key=lambda c: c.stop_at) if ringing else None
            return (cur, cur.stop_at if cur else self.t + int(0.2 * SR))
        stop = at if at is not None else self._stop_point(cur) if cur else self.t + int(0.2 * SR)
        if cur:
            cur.stop_at = stop
            self.positions[self._pos_key(cur.span.source, cur.span.span_i, None)] = cur.span.t0 + cur.src_index(stop) / SR
        return (cur, stop)

    def _start_main(self, tool, ear, b0, prepared=None):
        got = prepared[0] if prepared else self._pick_span(tool, ear, ear=ear, at=b0)
        if not got:
            self._note('no span for %s/%s' % (tool, ear))
            return None
        src, si, span = got
        on = prepared[1] if prepared else self._onset(span)
        clip = BedClip(span, b0, span.base + on, span.fade_in)
        self.clips.append(clip)
        self.paused = False
        self.now_playing = {'tool': tool, 'side': span.side, 'source': src['id'], 'at': round(span.t0 + (span.base + on) / SR, 1)}
        self._last = (tool, ear)
        self._action(tool, span.side, b0)
        self._note('bed %s/%s from %s @%.1fs, starts +%.2fs' % (tool, span.side, src['id'], self.now_playing['at'], (b0 - self.t) / SR))
        return clip

    def _run_pair_bed(self, item):
        tool = item['cmd']['tool']
        parts, skip = item.get('parts', {}), item.get('skip', ())
        cur, stop = (None, self.t) if 'main' in skip else self._stop_main(self._planned(item, self._current()))
        had_lane = self._lane_clip() is not None
        nxt = stop if 'partner' in skip else max(stop, self._stop_lane(self._planned(item, self._lane_clip())))
        voice = None if item['error'] or item['voice'] is None else self._at_ear(item)
        if voice is not None:
            v0 = max(nxt + int(CFG['gap_before'] * SR), self.voice_end + int(CFG['line_gap_s'] * SR))
            self._put_voice(v0, voice, item)
            nxt = v0 + len(voice)
        b0 = nxt + int(CFG['gap_after'] * SR) if cur or had_lane or voice is not None else nxt
        if voice is None and self.voice_end > nxt:
            b0 = max(b0, self.voice_end + int(CFG['gap_after'] * SR))
        if 'main' not in skip and self._start_main(tool, self.ear_of(self.pair['main']), b0, parts.get('main')) is None:
            return
        self.busy_until = b0
        if 'partner' not in skip:
            self._start_lane(tool, self.ear_of(self.plane['who']), b0 + int(0.3 * SR), parts.get('partner'))

    def _note(self, msg):
        self.history.append('%s %s' % (time.strftime('%H:%M:%S'), msg))
        log(msg)

    def _place_line(self, voice, earliest, item=None):
        start = max(earliest, self.voice_end + int(CFG['line_gap_s'] * SR))
        cur = self._current()
        if cur and (not self.paused):
            n = int(CFG['pair_place_s'] * SR) if self.pair else 2 * SR
            start += mix.quietest(cur.upcoming(start, n), 0, n)
        start = self._mouth_wait(start, self._line_voice(item))
        self.voices.append((start, voice))
        self.voice_end = max(self.voice_end, start + len(voice))
        self._spoke(start, voice, item)
        return start

    def _load_bed(self, src, si, start_s):
        identity = levels.stamp(src['file'])
        span = Span(src, si, start_s, cache=self.span_cache, table=self.levels)
        return (src, si, span), self._onset(span), identity

    def _prime(self, item):
        cmd = item['cmd']
        op = cmd['op']
        if 'loading' in item or cmd.get('auto') or op not in ('bed', 'side', 'swap'):
            return
        if self.pair:
            ear = self.ear_of(self.pair['main'])
            if item.get('swap'):
                ear = other_ear(ear)
                main = self._last[0] if self._last and not self.paused else None
                partner = self.plane['tool'] if not self.plane['paused'] else None
            else:
                main = partner = cmd['tool']
            group = {}
            skip = item.setdefault('skip', set())
            for lane, tool, side in [('main', main, ear), ('partner', partner, other_ear(ear))]:
                if not tool or lane in skip:
                    continue
                owner = None if lane == 'main' else 'partner'
                choice = self._choose(tool, side, owner, group=True)
                if not choice:
                    raise ValueError('missing lane ' + lane)
                group[lane] = (choice[:3], side, self.catalog['tools'][tool].get('pair_level') == 'sounding')
            item['group'] = group
            item['loading'] = self.loader.submit(self._load_group, group)
            return
        # Leave the ordinary and automatic single-bed paths with the original loader.
        if not item['line'] and self.t and op == 'bed' and item is not self.reserved:
            return
        side = cmd.get('side')
        now = self.now_playing or {}
        if op == 'side':
            if not now or self.paused:
                return
            tool = now['tool']
            side = side or {'L': 'R', 'R': 'L'}.get(now['side'])
        else:
            tool = cmd['tool']
            if side == 'keep':
                here = now.get('side')
                side = here if here in ('L', 'R') and self._spans_for(tool, here) else None
        cur = self._current()
        if cur and cur.span.tool == tool and cur.span.n_total >= 30 * SR and side in (None, cur.span.side):
            return  # position for a long same-ear resume is known only at the actual stop
        choice = self._choose(tool, side)
        if choice:
            item['loading'] = self.loader.submit(self._load_bed, *choice[:3])

    def _load_group(self, group):
        parts, peer = {}, None
        for lane, ((src, si, start), ear, level) in group.items():
            stamp = levels.stamp(src['file'])
            stagger = False
            if peer:
                start, stagger = self._apart(src, si, start, 'partner', int(0.3 * SR), peer=peer)
            table = self.levels if not level and src['spans'][si]['side'] != 'both' else None
            span = Span(src, si, start, ear=ear, extra_db=self._pair_bed_db(), level=level,
                        cache=self.span_cache, table=table)
            span.staggered = stagger
            on = self._onset(span)
            parts[lane] = (src, si, span), on, stamp
            peer = BedClip(span, 0, span.base + on, span.fade_in)
        return parts

    @staticmethod
    def _planned(item, clip):
        return item.get('cuts', {}).get(clip)

    def _poll_bed(self, item):
        if self.stage:
            self._prime(item)
            if 'group' in item:
                if 'cuts' not in item:
                    item['cuts'] = {c: self._stop_point(c) for c in (self._current(), self._lane_clip())
                                    if c and c.mix_start <= self.t}
                if not item['loading'].done():
                    return False
                parts = item['loading'].result()
                for got, on, identity in parts.values():
                    if levels.stamp(got[0]['file']) != identity:
                        raise RuntimeError('lane changed during preparation')
                item['cuts'] = {c: at for c, at in item['cuts'].items() if at >= self.t}
                item['parts'] = parts
                return True
        # Called by the mixer at dispatch. Only the mixer chooses random offsets or edits clips.
        cmd = item['cmd']
        if 'loading' not in item:
            if self.pair or not self.t or cmd['op'] != 'bed' or item['line']:
                return True
            cur = self._current()
            if cmd.get('auto') and 'continuing' not in item:
                return True
            if cur and (cur.mix_start > self.t or self.catalog['tools'].get(cur.span.tool, {}).get('mouth')):
                return True
            # A long same-tool span can resume from the position saved by this very switch.
            if cur and cur.span.tool == cmd['tool'] and cur.span.n_total >= 30 * SR:
                return True
            side = cmd.get('side')
            if side == 'keep':
                old_side = (self.now_playing or {}).get('side')
                side = old_side if old_side in ('L', 'R') and self._spans_for(cmd['tool'], old_side) else None
            choice = self._choose(cmd['tool'], side)
            if not choice:
                return True
            item['loading'] = self.loader.submit(self._load_bed, *choice[:3])
        if 'release' not in item:
            cur = self._current()
            if cur and cur.mix_start <= self.t:
                # Compute a tentative boundary without fading the playing clip.
                fade = cur.fade_out
                try:
                    at = self._stop_point(cur, cmd)
                    item['release'] = (cur, at, cur.fade_out)
                finally:
                    cur.fade_out = fade
        if not item['loading'].done():
            return False
        got, onset, identity = item['loading'].result()
        if levels.stamp(got[0]['file']) != identity:
            raise RuntimeError('bed file changed while preparing')
        item['prepared'] = got, onset
        return True

    def _process(self):
        with self.qlock:
            ready, waiting = ([], [])
            for it in self.inserts:
                (ready if it['ready'].is_set() else waiting).append(it)
            self.inserts = waiting
        for it in ready:
            if it['error'] or it['voice'] is None:
                it['end'] = self.t
                self._note('insert dropped (%s)' % it['error'])
                continue
            self._quiet_talk(keep_unsaid=True)
            voice = self._at_ear(it)
            start = self._place_line(voice, self.t + int(0.3 * SR), it)
            it['end'] = start + len(voice)
            self._note('insert at +%.2fs (%.1fs)%s' % ((start - self.t) / SR, len(it['voice']) / SR, ' + ' + it['shot'] if it.get('shot') else ''))
        while True:
            with self.qlock:
                if not self.pqueue or not self.pqueue[0]['ready'].is_set():
                    break
                it = self.pqueue.popleft()
                if self._obsolete(it, self._lane_clip(), self.pqueue):
                    continue
            try:
                self._run_partner(it)
            except Exception:
                self._note('partner command failed: %s' % json.dumps(it['cmd'], ensure_ascii=False))
                log(traceback.format_exc())
        self._talk_turn()
        self._close_turn()
        while True:
            with self.qlock:
                if not self.queue:
                    return
                item = self.queue[0]
                if self._obsolete(item, self._current(), self.queue):
                    self.queue.popleft()
                    continue
                busy = self.t < self.busy_until and not item['cmd'].get('now')
                if busy and CFG['yield_auto'] and item['cmd']['op'] in ('stop', 'bed'):
                    cur = self._current()
                    if getattr(cur, 'continuation', False) and cur.mix_start == self.busy_until:
                        busy = False
                if busy or self._waits(item):
                    return
                try:
                    if not item['ready'].is_set():
                        if self.stage:
                            self._prime(item)
                        return
                    if self.loader and not self._poll_bed(item):
                        return
                except Exception as exc:
                    self.queue.popleft()
                    self._note('bed preparation dropped: %s' % exc)
                    continue
                self.queue.popleft()
            try:
                self._run(item)
            except Exception:
                self._note('command failed: %s' % json.dumps(item['cmd'], ensure_ascii=False))
                log(traceback.format_exc())

    def _at_ear(self, item):
        if self.pair and item.get('ears'):
            return item['ears'].get(self.ear_of(self.line_who(item)), item['voice'])
        np_ = self.now_playing or (self._stopped if self.paused else None) or {}
        return item.get('ears', {}).get(np_.get('side'), item['voice'])

    def _share(self, now):
        w = int(CFG['pace_window_s'] * SR)
        a = now - w
        return sum((max(0, min(e, now) - max(s, a)) for s, e in self.spoken if e > a)) / w

    def _pair_talk_turn(self):
        p = self.pace
        closing = self.closing is not None
        with self.qlock:
            if not self.talk or self.queue or (not self.talk[0]['ready'].is_set()) or self._waits(self.talk[0]):
                return
            if self.t < self.held_until and (not closing):
                return
            it = self.talk[0]
            if it['error'] or it['voice'] is None:
                self.talk.popleft()
                self._note('talk dropped (%s)' % it['error'])
                return
            who = self.line_who(it)
            lo, hi = p['reply'] if who != self.last_speaker else p['cont']
            if closing:
                lo, hi = p['reply']
            gap = int((lo + it['u'] * (hi - lo)) * SR)
            if self.t < max(self.voice_end, self.busy_until) + gap:
                return
            if not closing and self.t < self.released_at + int(2 * p['reply'][1] * SR):
                return
            if not closing and self._share(self.t) > p['share']:
                return
            self.talk.popleft()
            self.talk_said += 1
        start = self._place_line(self._at_ear(it), self.t + int(0.3 * SR), it)
        self.talk_voices[start] = it
        self._note('talk (%s) at +%.2fs (%.1fs), %d left' % (who, (start - self.t) / SR, len(it['voice']) / SR, len(self.talk)))

    def pair_close(self, line=None):
        with self.qlock:
            kept = [it for it in self.queue if it['cmd'].get('op') == 'say']
            self.queue.clear()
            self.queue.extend(kept)
            self.pqueue.clear()
        self.release()
        self.closing = {'stage': 'talk', 'item': None, 'breaths': []}
        self.submit({'op': 'stop', 'now': True})
        self.submit({'op': 'stop', 'who': self.pair['partner']})
        if isinstance(line, dict) and (str(line.get('text') or '').strip() or line.get('clip')):
            mine = {k: v for k, v in line.items() if k not in ('then', 'op', 'mode', 'who', 'voice', 'side')}
            self.closing['item'] = self._submit(dict(mine, op='say', close=True, who=self.pair['main']))
        self._note("pair close: the other voice's lines first, then %s, then a breath at each ear" % ('the main voice' if self.closing['item'] else 'no line'))

    def _close_turn(self):
        c = self.closing
        if not c or c['stage'] == 'done':
            return
        with self.qlock:
            if self.talk or self.queue or self.pqueue or self.inserts:
                return
        if self.t < max(self.voice_end, self.busy_until):
            return
        if any((b.stop_at is not None and (not b.done(self.t)) for b in self.clips)):
            return
        if c['stage'] == 'talk':
            it = c['item']
            if it is not None and (not it['ready'].is_set()):
                return
            c['stage'] = 'line'
            if it is not None and (not it['error']) and (it['voice'] is not None):
                start = self._place_line(self._at_ear(it), self.t + int(self.pace['reply'][0] * SR), it)
                self._note('pair close: main line at +%.2fs (%.1fs)' % ((start - self.t) / SR, len(it['voice']) / SR))
                return
            if it is not None:
                self._note('pair close: main line dropped (%s)' % it['error'])
        gap = int(CFG['close_breath_gap_s'] * SR)
        v0 = self.t + gap
        bs = self._closing_breaths()
        ex = max((e for _, _, _, e in bs), default=0)
        for side, y, f, e in bs:
            b0 = v0 + ex - e
            self.voices.append((b0, y))
            self.voice_end = max(self.voice_end, b0 + len(y))
            c['breaths'].append({'side': side, 'file': f, 'v0': b0, 'len': len(y), 'exhale': b0 + e})
        self._note('pair close: in and out at each ear, blowing out together at +%.2fs (%s)' % ((gap + ex) / SR, ', '.join((b['file'] for b in c['breaths']))))
        c['stage'] = 'done'

    def _closing_breaths(self):
        pool = [p for p in self.shots.get('breath', []) if not p.get('off') and p.get('pair') and (p['side'] in ('L', 'R'))]
        ls, rs = ([p for p in pool if p['side'] == 'L'], [p for p in pool if p['side'] == 'R'])
        pairs = [(a, b) for a in ls for b in rs if a.get('src', a['file']) != b.get('src', b['file'])]
        if not pairs:
            self._note('pair close: no inhale-then-blow for both ears from different breaths')
            return []
        a, b = random.choice(pairs)
        out = []
        for p in (a, b):
            z = mix.load(os.path.join(ROOT, p['file']))
            z, _ = mix.to_lufs(z, CFG['bed_lufs'])
            fi, fo = (int(0.12 * SR), int(0.25 * SR))
            z[:fi] *= (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fi)))[:, None]
            z[-fo:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fo)))[:, None]
            out.append((p['side'], z, p['file'], _exhale_at(z[:, 'LR'.index(p['side'])])))
        return out

    def talk_left_s(self):
        with self.qlock:
            items = list(self.talk)
        g = (self.pace['reply'][0] + self.pace['cont'][1]) / 2
        left = max(0, self.voice_end - self.t) / SR
        for it in items:
            n = len(it['voice']) / SR if it.get('voice') is not None else 0.2 * len(str((it.get('line') or {}).get('text') or ''))
            left += n + g
        return round(left, 1)

    def _talk_turn(self):
        if self.pair:
            return self._pair_talk_turn()
        with self.qlock:
            if not self.talk or self.queue or (not self.talk[0]['ready'].is_set()) or (self.t < self.held_until) or self._waits(self.talk[0]):
                return
            it = self.talk[0]
            if it['error'] or it['voice'] is None:
                self.talk.popleft()
                self._note('talk dropped (%s)' % it['error'])
                return
            n = len(it['voice'])
            wait = max(int(CFG['talk_min_gap_s'] * SR), int(n * CFG['talk_gap_ratio'] * it['jitter']))
            if self.t < max(self.voice_end, self.busy_until) + wait:
                return
            if self.t < self.released_at + int(CFG['talk_min_gap_s'] * SR):
                return
            self.talk.popleft()
            self.talk_said += 1
        start = self._place_line(it['voice'], self.t + int(0.3 * SR), it)
        self.talk_voices[start] = it
        self._note('talk at +%.2fs (%.1fs), %d left' % ((start - self.t) / SR, n / SR, len(self.talk)))

    def hold(self, seconds):
        self.held_until = self.t + int(max(1.0, min(float(seconds), 180.0)) * SR)
        self._quiet_talk(keep_unsaid=True)
        self._note('hold %.0fs' % float(seconds))

    def release(self):
        if self.held_until:
            self.held_until = 0
            self.released_at = self.t
            self._note('release')

    def _quiet_talk(self, keep_unsaid, who=None):
        gone = 0
        keep = []
        for v0, y in self.voices:
            it = self.talk_voices.get(v0)
            if it is None or v0 + len(y) <= self.t or (who is not None and self.line_who(it) != who):
                keep.append((v0, y))
                continue
            del self.talk_voices[v0]
            ml = next((m for m in self.mouth_lines if m[0] == v0 and m[1] == v0 + len(y)), None)
            if v0 > self.t:
                if ml is not None:
                    self.mouth_lines.remove(ml)
                if keep_unsaid:
                    with self.qlock:
                        self.talk.appendleft(it)
                    self.talk_said -= 1
                else:
                    gone += 1
                continue
            keep.append((v0, self._cut_at_pause(y, self.t - v0)))
            if ml is not None:
                ml[1] = v0 + len(keep[-1][1])
            self.talk_cut += 1
            self._note('talk faded at a pause (%s)' % ('kept the rest' if keep_unsaid else 'fresh'))
        self.voices = keep
        if not keep_unsaid:
            with self.qlock:
                stay = collections.deque((it for it in self.talk if who is not None and self.line_who(it) != who))
                gone += len(self.talk) - len(stay)
                self.talk = stay
        if gone:
            self.talk_dropped += gone
            self._note('talk: %d dropped (the reply made them stale)' % gone)
        self.voice_end = max([v0 + len(y) for v0, y in self.voices] + [self.t])

    @staticmethod
    def _cut_at_pause(y, at):
        f = int(0.02 * SR)
        a = min(len(y), max(0, at + int(0.1 * SR)))
        b = min(len(y), a + 4 * SR)
        e = np.sqrt((y[a:b] ** 2).mean(axis=1))
        nfr = len(e) // f
        cut, fade = (a + int(0.3 * SR), int(0.3 * SR))
        if nfr:
            fr = 20 * np.log10(e[:nfr * f].reshape(nfr, f).mean(axis=1) + 1e-09)
            loud = np.percentile(20 * np.log10(np.sqrt((y ** 2).mean(axis=1)) + 1e-09), 90)
            quiet = fr < loud - 30
            run = int(0.12 / 0.02)
            for i in range(0, nfr - run + 1):
                if quiet[i:i + run].all():
                    cut, fade = (a + i * f, int(0.08 * SR))
                    break
        cut = min(cut, len(y))
        out = y[:cut].copy()
        fade = min(fade, len(out))
        if fade:
            out[-fade:] *= np.linspace(1, 0, fade)[:, None]
        return out

    def _drop_talk(self, n):
        if self.pair:
            return
        with self.qlock:
            keep = collections.deque((it for it in self.talk if it['n'] >= n))
            gone = len(self.talk) - len(keep)
            self.talk = keep
            self.talk_dropped += gone
        if gone:
            self._note('talk: %d left unsaid (the action changed)' % gone)

    def _stop_point(self, clip, cmd=None):
        if (CFG['dynamic_stroke_end'] is True and cmd and not self.pair and not cmd.get('auto')
                and (cmd['op'] == 'stop' or (cmd['op'] == 'bed' and cmd['tool'] != clip.span.tool))
                and not self.catalog['tools'].get(clip.span.tool, {}).get('mouth')
                and CFG['search_s'] == 4 and CFG['bed_fade_out_ms'] == 200
                and clip.span.n_total - clip.src_index(self.t) >= 4 * SR):
            # This window includes the 200 ms lead. Only this outgoing clip changes.
            delay, clip.fade_out = stroke.dynamic_end(clip.upcoming(self.t, 4 * SR), protect_double=CFG['protect_double'])
            return self.t + delay
        start = self.t + int(0.2 * SR)
        n = int(CFG['search_s'] * SR)
        x = clip.upcoming(start, n)
        return start + mix.stroke_end(x, 0, n)

    def _run(self, item):
        cmd, voice = (item['cmd'], item['voice'])
        op = cmd['op']
        if item['error']:
            self._note('line dropped (%s)' % item['error'])
            voice = None
        if op == 'say':
            if voice is None:
                return
            voice = self._at_ear(item)
            start = self._place_line(voice, self.t + int(0.3 * SR), item)
            self.busy_until = start + len(voice)
            self._note('say at +%.2fs (%.1fs)%s' % ((start - self.t) / SR, len(voice) / SR, ' + ' + item['shot'] if item.get('shot') else ''))
            return
        if op == 'trim':
            self.trim_db = float(np.clip(self.trim_db + float(cmd.get('db', -3)), CFG['trim_min_db'], CFG['trim_max_db']))
            self._note('bed trim %+.1f dB' % self.trim_db)
            return
        if item.get('swap'):
            return self._run_swap(item)
        if op == 'bed' and self.pair and (not cmd.get('auto')):
            return self._run_pair_bed(item)
        if op == 'resume':
            if not self.paused or not self._last:
                return
            tool, side = self._last
            if self.pair:
                side = self.ear_of(self.pair['main'])
        elif op == 'side':
            np_ = self.now_playing or (self._stopped if self.paused else None)
            if not np_:
                self._note('side: nothing playing')
                return
            tool = np_['tool']
            side = cmd.get('side') or {'L': 'R', 'R': 'L'}.get(np_['side'])
        elif op == 'bed' and self.pair:
            tool, side = (cmd['tool'], self.ear_of(self.pair['main']))
        elif op == 'bed':
            tool, side = (cmd['tool'], cmd.get('side'))
            if side == 'keep':
                cur_side = (self.now_playing or {}).get('side')
                side = cur_side if cur_side in ('L', 'R') and self._spans_for(tool, cur_side) else None
        else:
            tool = side = None
        if op != 'stop' and (not self._spans_for(tool, side)):
            self._note('no span for %s/%s' % (tool, side))
            return
        self._drop_talk(item['n'])
        cur = self._current()
        if cur is not None and cur.mix_start > self.t:
            self.clips.remove(cur)
            ringing = [c for c in self.clips if c.stop_at is not None and c.stop_at + c.fade_out > self.t]
            cur = max(ringing, key=lambda c: c.stop_at) if ringing else None
            stop = cur.stop_at if cur else self.t + int(0.2 * SR)
            self._note('switch before the last one started: it is called off')
        else:
            plan = item.get('release')
            if plan and cur is plan[0] and self.t <= plan[1]:
                _, stop, cur.fade_out = plan
            else:
                # Never install an elapsed fade. The old clip kept playing until ready.
                stop = self._stop_point(cur, cmd) if cur else self.t + int(0.2 * SR)
            if cur:
                cur.stop_at = stop
                self.positions[self._pos_key(cur.span.source, cur.span.span_i, None)] = cur.span.t0 + cur.src_index(stop) / SR
        nxt = stop
        heard_at = self.voice_at_of.get(self._line_voice(item))   # where this voice's previous line was heard, before this one is placed
        if voice is not None:
            v0 = max(stop + int(CFG['gap_before'] * SR), self.voice_end + int(CFG['line_gap_s'] * SR))
            self.voices.append((v0, voice))
            self.voice_end = max(self.voice_end, v0 + len(voice))
            self._spoke(v0, voice, item)
            if item.get('shot'):
                self._note('line at +%.2fs + %s' % ((v0 - self.t) / SR, item['shot']))
            nxt = v0 + len(voice)
        if op == 'stop':
            self.paused = True
            if self.now_playing:
                self._stopped = self.now_playing
            self.now_playing = None
            self.busy_until = nxt
            self._action(None, None, stop)
            self._note('stop: bed ends at +%.2fs' % ((stop - self.t) / SR))
            return
        if op == 'side' and self.paused:
            self._last = (tool, side)
            self._stopped = dict(self._stopped, side=side)
            self.busy_until = nxt
            self._note('side: resume target %s/%s' % (tool, side))
            return
        prepared = item.get('prepared')
        got = prepared[0] if prepared else self._pick_span(tool, side, ear=side if self.pair else None, at=nxt)
        if not got:
            self._note('no span for %s/%s' % (tool, side))
            return
        src, si, span = got
        sp = src['spans'][si]
        here = span.side
        on = prepared[1] if prepared else self._onset(span)
        b0 = nxt + int(CFG['gap_after'] * SR) if cur or voice is not None else nxt
        was = cur.span.side if cur else (self._stopped or {}).get('side')
        variants = item.get('variants') or {}
        # the line goes to the new ear, or stays in front when it is written as C; it starts where the last line was heard
        dest = 'C' if (item.get('line') or {}).get('side') == 'C' else here
        start = self._move_start(heard_at, was, dest)
        moving = False
        if voice is not None and variants and (dest in ('L', 'R', 'C')):
            moving = bool(CFG.get('switch_move_s')) and start in ('L', 'R', 'C') and (start != dest) and ((start, dest) in variants)
            voice = variants[start, dest] if moving else variants.get(dest, voice)
            self.voices[-1] = (self.voices[-1][0], voice)
            self.voice_end = max(self.voice_end, self.voices[-1][0] + len(voice))
            b0 = max(b0, self.voices[-1][0] + len(voice) + int(CFG['gap_after'] * SR))
            self.voice_at = self.voice_at_of[self._line_voice(item)] = dest
        ear_change = was in ('L', 'R') and here in ('L', 'R') and here != was
        if voice is not None and (not item.get('fixed_ear')) and CFG.get('switch_move_s') and (ear_change or moving):
            b0 = max(b0, v0 + int(CFG['switch_move_s'] * SR))
            self._note('moving to %s for %.1fs from +%.2fs' % (dest, CFG['switch_move_s'], (v0 - self.t) / SR))
        self.clips.append(BedClip(span, b0, span.base + on, span.fade_in))
        self.clips[-1].continuation = bool(cmd.get('auto'))
        self.paused = False
        self.now_playing = {'tool': sp['tool'], 'side': here, 'source': src['id'], 'at': round(span.t0 + (span.base + on) / SR, 1)}
        self._last = (tool, side)
        self.busy_until = b0
        self._action(sp['tool'], here, b0)
        self._note('bed %s/%s from %s @%.1fs, starts +%.2fs' % (sp['tool'], here, src['id'], self.now_playing['at'], (b0 - self.t) / SR))
    _last = None
    _stopped = None

    def _obsolete(self, item, current, pending):
        if 'continuing' not in item:
            return False
        previous = item['continuing']
        # An uncancelled continuation may finish loading just after natural EOF.
        ended = ('loading' in item and current is None and not self.paused
                 and previous.stop_at is None and previous.done(self.t))
        return ((previous is not current and not ended) or
                any(i['cmd']['op'] in ('stop', 'bed', 'swap', 'side') and
                    not i['cmd'].get('auto') for i in pending))

    def _continue_clip(self, clip, cmd):
        if CFG['yield_auto']:
            # Leave a short clip available for user actions until its last second.
            if self.t < clip.mix_start:
                return
            if clip.span.n_total - clip.src_i0 < 8 * SR and clip.span.n_total - clip.src_index(self.t) > SR:
                return
        self._note(('partner ' if clip.owner else '') + 'span ending, moving on')
        if CFG['yield_auto']:
            self._submit(cmd)['continuing'] = clip
        else:
            self.submit(cmd)

    def _auto_continue(self):
        lane = self._lane_clip()
        if lane is not None and (not self.pqueue) and (lane.span.n_total - lane.src_index(self.t) < 8 * SR):
            self._continue_clip(lane, {'op': 'bed', 'tool': lane.span.tool, 'who': self.plane['who'], 'auto': True})
        cur = self._current()
        if not cur or self.queue:
            return
        left = cur.span.n_total - cur.src_index(self.t)
        if left < 8 * SR:
            self._continue_clip(cur, {'op': 'bed', 'tool': cur.span.tool, 'side': cur.span.side if cur.span.side != 'both' else None, 'auto': True})

    def step(self, n):
        self._process()
        self._auto_continue()
        t = self.t
        bed = np.zeros((n, 2))
        tg = self._together(t, n)
        for c in self.clips:
            g, h = (self._mouth_gain(c, t, n), tg.get(c))
            if h is not None:
                g = h if g is None else np.minimum(g, h)
            bed += c.render(t, n, g, self._mouth_jumps(c, t, n) if g is not None else None)
        self.clips = [c for c in self.clips if not c.done(t + n)]
        voice = np.zeros((n, 2))
        speaking = np.zeros(n + int(0.15 * SR))
        keep = []
        for v0, y in self.voices:
            a, b = (max(t, v0), min(t + n, v0 + len(y)))
            if b > a:
                voice[a - t:b - t] += y[a - v0:b - v0]
            la0, la1 = (max(t, v0), min(t + len(speaking), v0 + len(y)))
            if la1 > la0:
                speaking[la0 - t:la1 - t] = 1
            if v0 + len(y) > t + n:
                keep.append((v0, y))
        self.voices = keep
        if self.talk_voices:
            starts = {v0 for v0, _ in keep}
            self.talk_voices = {k: v for k, v in self.talk_voices.items() if k in starts}
        target = np.where(speaking[int(0.15 * SR):int(0.15 * SR) + n] > 0, 10 ** (-CFG['duck_db'] / 20), 1.0)
        att, rel = (np.exp(-1 / (0.15 * SR)), np.exp(-1 / (0.5 * SR)))
        g = np.empty(n)
        d = self.duck
        for i in range(n):
            c = att if target[i] < d else rel
            d = c * d + (1 - c) * target[i]
            g[i] = d
        self.duck = d
        tg = 10 ** (self.trim_db / 20)
        trim = np.linspace(self.trim_gain, tg, n)
        self.trim_gain = tg
        out = bed * (g * trim)[:, None] + voice
        if self.stems is not None:
            self.stems['bed'].append(out - voice)
            self.stems['voice'].append(voice.copy())
        if not np.all(np.isfinite(out)):
            self._note('non-finite audio replaced with silence')
            out = np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0)
        if self.peq:
            from scipy.signal import sosfilt
            sos, zi, pg = self.peq
            out, zi = sosfilt(sos, out * pg, axis=0, zi=zi)
            self.peq = (sos, zi, pg)
        out = self._limit(out)
        self.t += n
        return out

    def _clip_who(self, clip):
        if clip.owner == 'partner':
            return self.plane['who']
        return self.pair['main'] if self.pair else CFG['main_voice']

    def _mouth_gain(self, clip, t, n):
        if not self.mouth_lines:
            return None
        cfg = CFG['mouth_pause']
        fo, fi, aft = (int(cfg['out_ms'] / 1000 * SR), int(cfg['in_ms'] / 1000 * SR), int(cfg['after_s'] * SR))
        self.mouth_lines = [m for m in self.mouth_lines if m[1] + aft + fi > t - SR]
        if not self.catalog['tools'].get(clip.span.tool, {}).get('mouth'):
            return None
        who, g = (self._clip_who(clip), None)
        k = None
        for s0, s1, w in self.mouth_lines:
            if w != who or s1 + aft + fi <= t or s0 - fo >= t + n:
                continue
            if k is None:
                k = np.arange(t, t + n)
            x = np.maximum(np.clip((s0 - k) / fo, 0, 1), np.clip((k - s1 - aft) / fi, 0, 1))
            gl = 0.5 - 0.5 * np.cos(np.pi * x)
            g = gl if g is None else np.minimum(g, gl)
        return g

    @staticmethod
    def _mouth_cycles(span):
        cfg = CFG['mouth_breath']

        def make():
            env = span_envelope(span.path, span.t0, span.t1)
            hop, hole = (int(ENV_HOP * SR), int(round(cfg['hole_s'] / ENV_HOP)))
            out = []
            for ch in ['LR'.index(span.side)] if span.one_ear_of_two else [0, 1]:
                lv = env[:, ch] + level_curve(env, ch, **CFG['pair_level'])
                p = np.percentile(lv, 95)
                own = env[:, ch] > env[:, 1 - ch] - cfg['own_db']
                snd, loud = ((lv > p - cfg['sound_db']) & own, (lv > p - cfg['blow_db']) & own)
                runs, i, m = ([], 0, len(snd))
                while i < m:
                    if not snd[i]:
                        i += 1
                        continue
                    j = i
                    while j < m and snd[j]:
                        j += 1
                    if runs and i - runs[-1][1] <= hole:
                        runs[-1][1] = j
                    else:
                        runs.append([i, j])
                    i = j
                for a, b in runs:
                    if loud[a:b].any():
                        seg = lv[a:b]
                        out.append((a * hop, (a + int(np.argmax(seg >= seg.max() - cfg['peak_db']))) * hop, b * hop, ch))
            return sorted(out)
        try:
            return _memo((span.path, span.t0, span.t1, span.side, span.one_ear_of_two, 'cycles'), make)
        except Exception as ex:
            log('mouth cycles: %s' % ex)
            return []

    def _mouth_stop(self, span, pos):
        cyc = self._mouth_cycles(span)
        inside = [c for c in cyc if c[0] <= pos < c[2]]
        if not inside:
            return pos
        _, blow, end, _ = max(inside, key=lambda c: c[2])
        later = [c[0] for c in cyc if pos < c[0] < end]
        if later and min(later) >= blow + int(CFG['mouth_breath']['min_blow_s'] * SR):
            return min(later)
        return end

    def _mouth_next(self, span, pos):
        cyc = self._mouth_cycles(span)
        st = [c[0] for c in cyc if c[0] >= pos]
        if not st:
            return (pos, [])
        nx = max(pos, min(st) - int(CFG['mouth_breath']['preroll_s'] * SR))
        return (nx, [(c[3], c[2]) for c in cyc if c[0] < min(st) and c[2] > nx])

    def _mouth_jumps(self, clip, t, n):
        if not self.catalog['tools'].get(clip.span.tool, {}).get('mouth'):
            return None
        aft, who = (int(CFG['mouth_pause']['after_s'] * SR), self._clip_who(clip))
        out = [(s1 + aft, lambda pos, c=clip: self._mouth_jumped(c, pos, *self._mouth_next(c.span, pos))) for s0, s1, w in self.mouth_lines if w == who and t <= s1 + aft < t + n and (s0 >= clip.mix_start)]
        return out or None

    def _mouth_jumped(self, clip, pos, new, mute):
        clip.mute = list(mute)
        a = self.together
        if new > pos and a and a.get('lanes') and (clip in a['lanes']) and (not a.get('failed')):
            i = a['lanes'].index(clip)
            a['last'][i] += new - pos
            if a.get('targets') and a['targets'][i] < new:
                try:
                    on = self._breaths(clip.span)[1] * int(ENV_HOP * SR)
                    nx = on[on >= new]
                    if len(nx):
                        a['targets'][i] = int(nx[0])
                except Exception:
                    pass
        return new

    def _mouth_pos(self, clip, at):
        aft, who = (int(CFG['mouth_pause']['after_s'] * SR), self._clip_who(clip))
        t, pos = (max(self.t, clip.mix_start), clip.src_index(max(self.t, clip.mix_start)))
        a = self.together
        if a and a.get('mode') in ('down', 'hold') and (a.get('x') is not None) and (a['lanes'][a['x']] is clip):
            pos -= min(a['need'], max(0, at - t))
        for s0, s1, w in sorted(self.mouth_lines):
            if w != who or s1 + aft <= t or s0 < clip.mix_start:
                continue
            if s0 >= at:
                break
            pos += max(0, s0 - t)
            t = max(t, s0)
            if s1 + aft >= at:
                return pos
            pos, t = (self._mouth_next(clip.span, pos)[0], s1 + aft)
        return pos + max(0, at - t)

    def _mouth_wait(self, start, who):
        cfg, fo = (CFG['mouth_breath'], int(CFG['mouth_pause']['out_ms'] / 1000 * SR))
        for c in self.clips:
            if c.stop_at is not None or c.mix_start > start - fo or self._clip_who(c) != who or (not self.catalog['tools'].get(c.span.tool, {}).get('mouth')):
                continue
            p0 = self._mouth_pos(c, start - fo)
            need = self._mouth_stop(c.span, p0) - p0
            if need <= 0:
                continue
            if need > cfg['max_wait_s'] * SR:
                self._note("mouth: %s's ear is %.1fs from a breath's end, over %.0fs: fades mid-breath" % (who, need / SR, cfg['max_wait_s']))
                continue
            new = start - fo + need + int(cfg['gap_s'] * SR)
            self.mouth_waits.append((start, (new - start) / SR))
            self._note("mouth: %s's line waits %.1fs for the breath to end" % (who, (new - start) / SR))
            start = new
        return start

    def _together_lanes(self):
        if not self.pair:
            return None
        main, lane = (self._current(), self._lane_clip())
        if main is None or lane is None:
            return None
        tool = self.catalog['tools'].get(main.span.tool, {})
        if not (tool.get('mouth') and tool.get('pair') == 'split'):
            return None
        a, b = (main.span, lane.span)
        if (a.source['id'], a.span_i) != (b.source['id'], b.span_i) or not (a.one_ear_of_two and b.one_ear_of_two) or a.side == b.side:
            return None
        return (main, lane)

    @staticmethod
    def _breaths(span):
        cfg = CFG['pair_together']

        def make():
            env = span_envelope(span.path, span.t0, span.t1)
            ch = 'LR'.index(span.side)
            lv = env[:, ch] + level_curve(env, ch, **CFG['pair_level'])
            p = np.percentile(lv, 95)
            act, loud = (lv > p - cfg['drop_db'], lv > p - cfg['blow_db'])
            g = int(round(cfg['breath_gap_s'] / ENV_HOP))
            quiet, segs = (g, [])
            for i, x in enumerate(loud):
                if x:
                    if quiet >= g:
                        segs.append([i, i])
                    segs[-1][1] = i + 1
                    quiet = 0
                else:
                    quiet += 1
            on = [a + int(np.argmax(lv[a:b] >= lv[a:b].max() - cfg['peak_db'])) for a, b in segs]
            return (act, np.array(on, dtype=np.int64))
        return _memo((span.path, span.t0, span.t1, span.side, 'breaths'), make)

    def _next_breath(self, clip, pos):
        act, on = self._breaths(clip.span)
        hop = int(ENV_HOP * SR)
        fr = pos // hop
        k = np.searchsorted(on, fr, side='right')
        m = int(round(CFG['pair_together']['margin_s'] / ENV_HOP))
        if fr >= len(act) or act[max(0, fr - m):fr + 1].any():
            room = 0
        else:
            nz = np.flatnonzero(act[fr:])
            room = (int(nz[0]) + fr) * hop - pos if len(nz) else len(act) * hop - pos
        return (int(on[k]) * hop if k < len(on) else None, room)

    def _together(self, t, n):
        try:
            lanes = self._together_lanes()
            if lanes is None or any((c.mix_start > t for c in lanes)):
                if lanes is None:
                    self.together = None
                return {}
            if self.together is not None and self.together.get('failed') and (self.together['lanes'] == lanes):
                return {}
            return self._together_step(lanes, t, n)
        except Exception as ex:
            self._note('together: %s' % ex)
            self.together = {'lanes': lanes, 'failed': True}
            return {}

    def _together_step(self, lanes, t, n):
        cfg = CFG['pair_together']
        a = self.together
        if a is None or a.get('lanes') != lanes:
            if self.together_rng is None:
                self.together_rng = random.Random(random.random())
            a = self.together = {'lanes': lanes, 'phase': 'count', 'left': self.together_rng.randint(*cfg['every']), 'last': [c.src_index(t) for c in lanes], 'x': None, 'mode': None, 'k': 0, 'need': 0, 'held': [0, 0], 'targets': None, 'joint': 0}
        pos = [c.src_index(t) for c in lanes]
        _, on0 = self._breaths(lanes[0].span)
        _, on1 = self._breaths(lanes[1].span)
        hop = int(ENV_HOP * SR)
        passed = sum((int(((on * hop > a['last'][i]) & (on * hop <= pos[i])).sum()) for i, on in enumerate((on0, on1))))
        a['last'] = pos
        ramp = int(cfg['ramp_ms'] / 1000 * SR)
        margin = int(cfg['margin_s'] * SR)
        if a['phase'] == 'count':
            a['left'] -= passed
            if a['left'] > 0:
                return {}
            a.update(phase='align', held=[0, 0])
        if a['phase'] == 'align' and a['mode'] is None:
            cands = []
            for x in (0, 1):
                nx, room = self._next_breath(lanes[x], pos[x])
                if nx is None or room < margin + 2 * ramp:
                    continue
                oy = (on1 if x == 0 else on0) * hop
                oy = oy[oy - pos[1 - x] >= nx - pos[x]]
                if len(oy):
                    cands.append((int(oy[0]) - pos[1 - x] - (nx - pos[x]), x, nx, int(oy[0])))
            if cands:
                need, x, nx, ny = min(cands)
                tg = [nx, ny] if x == 0 else [ny, nx]
                if need < hop:
                    a.update(phase='joint', targets=tg, x=x)
                elif need <= cfg['max_hold_s'] * SR:
                    a.update(x=x, mode='down', k=0, need=need, targets=tg)
                    self._note('together: %s ear holds %.1fs so the next 口 is together' % (lanes[x].span.side, need / SR))
        elif a['phase'] == 'align' and a['mode'] in ('down', 'hold'):
            x = a['x']
            tg = a['targets']
            if pos[1 - x] >= tg[1 - x]:
                a['need'] = 0
            else:
                a['need'] = max(0, tg[1 - x] - pos[1 - x] - (tg[x] - pos[x]))
        if a['phase'] == 'joint':
            tg = a['targets']
            if all((pos[i] >= tg[i] for i in (0, 1))):
                a['joint'] += 1
                a.setdefault('at', []).append(t)
                d = a['held'][0] - a['held'][1]
                a.update(phase='restore', x=1 if d > 0 else 0, mode=None, need=abs(d), k=0)
            elif not any((pos[i] >= tg[i] for i in (0, 1))) and abs(tg[0] - pos[0] - (tg[1] - pos[1])) >= hop:
                a.update(phase='align', mode=None)
                return self._together_step(lanes, t, n)
        if a['phase'] == 'restore' and a['mode'] is None:
            if a['need'] <= 0:
                a.update(phase='count', left=self.together_rng.randint(*cfg['every']))
                return {}
            x = a['x']
            _, room = self._next_breath(lanes[x], pos[x])
            if room >= margin + 2 * ramp:
                a.update(mode='down', k=0)
                self._note('together: %s ear holds %.1fs, staggered again' % (lanes[x].span.side, a['need'] / SR))
        if a['mode'] is None:
            return {}
        g = self._hold_gain(a, n, ramp)
        if a['mode'] is None:
            if a['phase'] == 'align':
                a['phase'] = 'joint'
            else:
                a.update(phase='count', left=self.together_rng.randint(*cfg['every']))
        return {a['lanes'][a['x']]: g}

    @staticmethod
    def _hold_gain(a, n, ramp):
        g = np.ones(n)
        i = 0
        while i < n and a['mode'] is not None:
            if a['mode'] == 'down':
                m = min(ramp - a['k'], n - i)
                k = np.arange(a['k'] + 1, a['k'] + m + 1)
                g[i:i + m] = 0.5 + 0.5 * np.cos(np.pi * k / (ramp + 1))
                a['k'] += m
                i += m
                if a['k'] >= ramp:
                    a.update(mode='hold', k=0)
            elif a['mode'] == 'hold':
                m = min(a['need'], n - i)
                g[i:i + m] = 0
                a['need'] -= m
                if a['phase'] == 'align':
                    a['held'][a['x']] += m
                i += m
                if a['need'] <= 0:
                    a.update(mode='up', k=0)
            else:
                m = min(ramp - a['k'], n - i)
                k = np.arange(a['k'] + 1, a['k'] + m + 1)
                g[i:i + m] = 0.5 - 0.5 * np.cos(np.pi * k / (ramp + 1))
                a['k'] += m
                i += m
                if a['k'] >= ramp:
                    a.update(mode=None, k=0)
        return g
    LIM_LOOKAHEAD = int(0.005 * SR)

    def _limit(self, x):
        from scipy.ndimage import minimum_filter1d
        d, n = (self.LIM_LOOKAHEAD, len(x))
        buf = np.concatenate([self.lim_buf, x])
        lim = 10 ** (-1 / 20)
        need = np.minimum(1.0, lim / np.maximum(np.abs(buf).max(axis=1), 1e-09))
        tgt = minimum_filter1d(need, size=d + 1, origin=-(d // 2), mode='nearest')
        g, att, rel = (self.lim_gain, 1 - np.exp(-6.0 / d), 1 - np.exp(-1.0 / (0.08 * SR)))
        gains = np.empty(n)
        if tgt[:n].min() >= 1.0 and g >= 0.9999:
            gains.fill(1.0)
            g = 1.0
        else:
            for i in range(n):
                g += (tgt[i] - g) * (att if tgt[i] < g else rel)
                gains[i] = g
        self.lim_gain = g
        self.lim_buf = buf[n:]
        return np.clip(buf[:n] * gains[:, None], -1, 1)

    def tools(self, duo=None, pair=None):
        out = {}
        pair = self.pair is not None if pair is None else pair
        for src in self.sources:
            if not self._usable(src, duo):
                continue
            for sp in src['spans']:
                if sp['tool'] == 'blow' or (pair and (not self.pair_tool_ok(sp['tool'], duo=duo))):
                    continue
                info = self.catalog['tools'].get(sp['tool'], {})
                if info.get('offered') is False:
                    continue
                t = out.setdefault(sp['tool'], {'tool': sp['tool'], 'zh': info.get('zh', sp['tool']), 'feel': info.get('feel'), 'calm': info.get('calm', 99), 'sides': set(), 'trial': False})
                t['sides'].add(sp['side'])
                t['trial'] = t['trial'] or src['status'] == 'trial' or bool(sp.get('trial'))
                t['duo'] = t.get('duo', True) and src['status'] == 'duo_only'
        return sorted((dict(v, sides=sorted(v['sides'])) for v in out.values()), key=lambda t: t['calm'])

    def _action(self, tool, side, at):
        a = self.actions[-1] if self.actions else None
        if a and (a['tool'], a['side']) == (tool, side):
            return
        self.actions.append({'tool': tool, 'side': side, 't': at})
        self._lane_action(CFG['main_voice'], tool, side, at)

    def action_info(self):
        if not self.actions:
            return None
        used = collections.OrderedDict()
        for a, b in zip(self.actions, self.actions[1:] + [None]):
            end = b['t'] if b else self.t
            if a['tool']:
                k = (a['tool'], a['side'])
                used[k] = used.get(k, 0.0) + max(0, end - a['t']) / SR
        cur = self.actions[-1]
        return {'seq': len(self.actions), 'tool': cur['tool'], 'side': cur['side'], 'for_s': max(0.0, (self.t - cur['t']) / SR), 'used': [{'tool': k[0], 'side': k[1], 'min': round(v / 60, 1)} for k, v in used.items()]}

    def idle(self):
        with self.qlock:
            q = bool(self.queue) or bool(self.inserts) or bool(self.talk) or bool(self.pqueue)
        closing = self.closing is not None and self.closing['stage'] != 'done'
        return not q and (not closing) and (self.t >= self.voice_end) and (self.t >= self.busy_until)

    def pair_state(self):
        if not self.pair:
            return None
        main, partner = (self.pair['main'], self.pair['partner'])
        np_ = self.now_playing
        lane = self.plane
        last_p = next((a for a in reversed(self.lane_actions) if a['who'] == partner), None)
        return {'ears': dict(self.pair['ears']), 'swaps': self.pair['swaps'], 'pace': self.pace['name'], 'lull_s': self.pace.get('lull_s'), 'lanes': {main: {'tool': None if self.paused or not np_ else np_['tool'], 'min': round((self.action_info() or {}).get('for_s', 0) / 60, 1)}, partner: {'tool': None if lane['paused'] else lane['tool'], 'min': round(max(0, self.t - last_p['t']) / SR / 60, 1) if last_p else 0.0}}, 'recent': [dict(r) for r in self.recent_lines], 'talk_left_s': self.talk_left_s(), 'pending_lane': len(self.pqueue)}

    def state(self):
        with self.qlock:
            q = [it['cmd'] for it in self.queue]
            talk = len(self.talk)
            heads = [str(it['cmd'].get('text') or '')[:14] for it in self.talk]
        return {'t': round(self.t / SR, 2), 'duo': self.duo, 'talk': talk, 'talk_said': self.talk_said, 'talk_dropped': self.talk_dropped, 'talk_heads': heads, 'talk_cut': self.talk_cut, 'held': self.t < self.held_until, 'now_playing': self.now_playing, 'paused': self.paused, 'speaking': any((v0 <= self.t < v0 + len(y) for v0, y in self.voices)), 'trim_db': self.trim_db, 'trim_range': [CFG['trim_min_db'], CFG['trim_max_db']], 'queue': q, 'history': list(self.history)[-12:], 'pair': self.pair_state()}
