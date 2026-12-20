"""HTTP session control and ffmpeg HLS encoding.
Usage: python -m asmr_as_code.server --config examples/config.json
"""
from __future__ import annotations
import argparse
from pathlib import Path
import collections
import hashlib
import math
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
HERE = os.path.dirname(os.path.abspath(__file__))
from . import engine as eng
from .tts import Usage, fish_tts, FakeTTS, KokoroTTS
SR = eng.SR
BLOCK = 4800
LEAD_S = 0.5
ASMR_DAILY_CHARS = 6000
OPENING_PAUSE_S = 1.5
LISTEN_FRESH_S = 6.0
CLOSE_TAIL_S = 3.0
CLOSE_MAX_S = 60
CLOSE_MAX_PAIR_S = 120
PREFILL_S = 3.0
START_WAIT_S = 8.0
ACTION_REMINDER_SIGMA = 0.37
PAIR_SLEEP_MIN, PAIR_SLEEP_MAX = (30.0, 50.0)
PAIR_SLEEP_CAP = 60.0
PAIR_SLEEP_FLOOR = 20.0
PAIR_LATE_EXTEND_MIN = 12.0
ASLEEP_QUIET_MIN = 12.0
ASLEEP_FOCUS_MIN = 8.0
ASLEEP_LEFT_MIN = 6.0
WINDDOWN_BEFORE_MIN = 2.0
WINDDOWN_GRACE_MIN = 5.0
DAY_LIVELY_MIN = 10.0

def session_mode(cmd, now=None):
    if cmd.get('mode') in ('sleep', 'day'):
        return cmd['mode']
    h = time.localtime(now if now is not None else time.time()).tm_hour
    return 'sleep' if h >= 21 or h < 5 else 'day'

def pair_pace(plan, el_min, quiet_min):
    if plan['mode'] == 'day':
        return 'lively' if quiet_min < DAY_LIVELY_MIN else 'easy'
    if plan.get('asleep'):
        return 'hush'
    p = el_min / plan['target_min']
    pace = 'lively' if p < 0.25 else 'easy' if p < 0.5 else 'quiet' if p < 0.8 else 'hush'
    if quiet_min < 3 and pace in ('quiet', 'hush'):
        pace = 'easy'
    return pace

def draw_minutes(median, rng=random):
    return min(2.0 * median, max(0.375 * median, rng.lognormvariate(math.log(median), ACTION_REMINDER_SIGMA)))

def chars_of(text):
    return len('<soft>' + text + '</soft>')
KAOMOJI = re.compile('[っつ٩ヽ\\\\]?[(（](?=[^()（）\\n]*[^\\x00-\\x7f])(?![^()（）\\n]*[㐀-䶿一-鿿A-Za-z0-9])[^()（）\\n]{1,16}[)）][っつ۶وﾉノ*☆♡♥✧︵╯]{0,3}')
EMOJI = re.compile('[🀀-\U0001faff☀-➿⬀-⯿\u200d︎️⃣♡✧┻┳━]')

def unspoken(text):
    out = re.sub('[ \\t]{2,}', ' ', EMOJI.sub('', KAOMOJI.sub('', text))).strip()
    return out or text

def fish_text(text, profile):
    return (profile['style'] + ' ' if profile.get('style') else '') + '<soft>' + unspoken(text) + '</soft>'

class Stream:

    def __init__(self, mode, hls):
        self.mode, self.hls = (mode, hls)
        self.enc = 'off'
        self.ff = None
        self.gen = 0
        self.started = 0.0
        self.listen_gen = None
        self.last_pull = 0.0
        self.last_listen = 0.0
        self.last_listen_mono = None
        self.seq_floor = 0
        self.seq_start = 0
        self.t0 = 0.0
        self.produced = 0
        self.ok = False
        self.run = None
        self.mix = EarMix(mode)
        self.trim_gain = 1.0

class Server:

    def __init__(self, args):
        self.stopping = threading.Event()
        self.args = args
        self.hls = os.path.abspath(args.hls)
        os.makedirs(args.state_dir, exist_ok=True)
        self.usage = Usage(os.path.join(args.state_dir, 'usage.json'), args.daily_chars)
        self.voices = args.voices
        cache = os.path.join(args.state_dir, 'tts-cache')
        self.tts = fish_tts(cache, self.usage, self.voices) if args.tts == 'fish' else KokoroTTS(cache, self.voices) if args.tts == 'kokoro' else FakeTTS(cache)
        self.lock = threading.RLock()
        self.engine = None
        self.state = 'off'
        self.opened_at = 0.0
        self.opening = None
        self.pending_talk = []
        self.closing_since = None
        self.close_reason = None
        self.session_id = 0
        self.live_since = None
        self.reminder_seq = None
        self.reminder_at = None
        self.reminder_talk = (0, 0)
        self.plan = None
        self.last_listener = None
        self.focus = False
        self.underruns = 0
        self.epoch = secrets.token_hex(6)
        self.streams = {m: Stream(m, os.path.join(self.hls, m)) for m in ('session',)}
        self.session_trim = 0.0
        self.events = os.path.join(args.state_dir, 'events.jsonl')
        self.ev_lock = threading.Lock()
        self.recent = self._recent_events()
        self.ev_seq = self.recent[-1]['id'] if self.recent else 0
        self._reset_hls()
        for st in self.streams.values():
            self._reset_hls(st)

    def _recent_events(self, keep=100):
        try:
            with open(self.events, 'rb') as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 65536))
                lines = [l for l in f.read().decode('utf-8', 'replace').splitlines() if l.strip()]
        except OSError:
            return []
        out = []
        for line in lines:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if isinstance(ev, dict) and isinstance(ev.get('id'), int):
                out.append(ev)
        return out[-keep:]

    def _reset_hls(self, st=None):
        d = st.hls if st is not None else self.hls
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)
        left = os.listdir(d)
        if left:
            raise OSError('segment folder not empty after clearing (%d left)' % len(left))

    def _event(self, kind, **kw):
        with self.ev_lock:
            self.ev_seq += 1
            ev = dict(kw, id=self.ev_seq, event=kind, at=time.strftime('%Y-%m-%d %H:%M:%S'), epoch=self.epoch)
            self.recent = (self.recent + [ev])[-100:]
            with open(self.events, 'a', encoding='utf-8') as f:
                f.write(json.dumps(ev, ensure_ascii=False) + '\n')
        eng.log('event ' + json.dumps(ev, ensure_ascii=False))
        if self.args.notify_url:

            def post():
                try:
                    req = urllib.request.Request(self.args.notify_url, data=json.dumps(ev, ensure_ascii=False).encode(), headers={'Content-Type': 'application/json'})
                    urllib.request.urlopen(req, timeout=10).read()
                except Exception:
                    eng.log('notify failed\n' + traceback.format_exc())
            threading.Thread(target=post, daemon=True).start()

    def open(self, cmd):
        with self.lock:
            if self.state != 'off':
                raise ValueError('已经有一场在进行（%s），先 end' % self.state)
            if (cmd.get('who') or eng.CFG['main_voice']) != eng.CFG['main_voice']:
                raise ValueError('开场只能由主声音发起（推流由主声音控制）')
            line = cmd.get('say')
            e = eng.Engine(self.args.catalog, tts=self.tts, duo=cmd.get('duo') is True)
            first = {'op': 'bed', 'tool': cmd.get('tool'), 'side': cmd.get('side')}
            if not e.offered(cmd.get('tool')):
                raise ValueError('没有这个音效：%s（用 tools 看有哪些）' % cmd.get('tool'))
            plan = None
            if cmd.get('duo') is True:
                if self.args.partner_voice not in self.voices:
                    raise ValueError('双人场次要先在 voices 里配置第二个声音（%s）' % self.args.partner_voice)
                ear = cmd['side'] if cmd.get('side') in ('L', 'R') else random.choice('LR')
                e.setup_pair(ear, self.args.partner_voice)
                if not e.pair_tool_ok(cmd.get('tool')):
                    raise ValueError(e.pair_tools_text(cmd.get('tool')))
                first['side'] = ear
                mode = session_mode(cmd)
                drawn = round(random.uniform(PAIR_SLEEP_MIN, PAIR_SLEEP_MAX), 1) if mode == 'sleep' else None
                plan = {'mode': mode, 'target_min': drawn, 'drawn_min': drawn, 'asleep': False, 'winddown': False, 'seen_listener': None}
                e.set_pace('lively' if mode == 'day' else pair_pace(plan, 0.0, 0.0))
            if not e._spans_for(first['tool'], first['side'], duo=e.duo or bool(eng.other_voice(line))):
                raise ValueError('没有这个音效或这只耳朵：%s %s（用 tools 看有哪些%s）' % (first['tool'], first['side'] or '', '' if e.duo or eng.other_voice(line) or (not e._spans_for(first['tool'], first['side'], duo=True)) else '；这个只在双人场次用，open 加 duo'))
            opening = dict(first, say=line) if line else first
            if e.stage:
                try:
                    e.reserve_opening(opening)
                except Exception:
                    e.discard()
                    raise
            elif line and line.get('text') and self.tts:
                threading.Thread(target=self._warm, args=(line['text'], eng.other_voice(line)), daemon=True).start()
            self.session_id += 1
            e.trim_db, e.trim_gain = (self.session_trim, 10 ** (self.session_trim / 20))
            self.engine = e
            self.opening = opening
            self.pending_talk = []
            self.state = 'ready'
            self.opened_at = time.time()
            self.closing_since = None
            self.close_reason = None
            self.live_since = None
            self.reminder_seq = self.reminder_at = None
            self.reminder_talk = (0, 0)
            self.plan = plan
            self.last_listener = None
            listening = self._listening(time.time())
            sid = self.session_id
        try:
            self._sync_stream('session', 'session')
        except Exception as ex:
            eng.log("stream won't start for a session\n" + traceback.format_exc())
            with self.lock:
                if self.session_id == sid and self.state == 'ready':
                    e.discard()
                    self.engine = self.opening = None
                    self.pending_talk = []
                    self.state = 'off'
            raise RuntimeError('推流起不来（%s），这一场没开成' % ex)
        extra = {}
        if plan:
            extra = {'duo': True, 'ears': dict(e.pair['ears']), 'partner_tool': first['tool'], 'mode': plan['mode'], 'target_min': plan['target_min'], 'session_id': sid, 'opening': (line or {}).get('text')}
        self._event('opened', tool=first['tool'], side=first['side'], listener_present=listening, **extra)
        return dict({'state': 'ready', 'link': self.session_link()}, **{'listening': True} if listening else {}, **{'ears': extra['ears'], 'mode': extra['mode']} if plan else {})

    def session_link(self):
        u = self.args.public_url
        return u + ('&' if '?' in u else '?') + 'mode=session'

    def _warm(self, text, voice=None):
        try:
            self.tts(text, voice=voice) if voice else self.tts(text)
        except Exception as ex:
            eng.log('opening line not ready: %s' % ex)

    def end(self, cmd, reason=None):
        with self.lock:
            if self.state in ('off', 'closing'):
                return {'state': self.state}
            if self.state == 'ready':
                self._close('ended before the listener started')
                return {'state': 'off'}
            if self.engine.pair:
                self.engine.set_pace('easy')
                self.engine.pair_close(cmd.get('say') if isinstance(cmd.get('say'), dict) else None)
            else:
                stop = {'op': 'stop', 'now': True}
                if cmd.get('say'):
                    stop['say'] = cmd['say']
                with self.engine.qlock:
                    self.engine.queue.clear()
                    self.engine.inserts.clear()
                    self.engine.pqueue.clear()
                self.engine.submit(stop)
            self.state = 'closing'
            self.closing_since = time.time()
            self.close_reason = reason
        return {'state': 'closing'}

    def _close(self, reason, sid=None):
        with self.lock:
            if self.state == 'off' or (sid is not None and sid != self.session_id):
                return
            if self.engine:
                self.engine.discard()
            self.engine = None
            self.opening = None
            self.state = 'off'
            self._tail = None
        self._event('closed', reason=reason)
        self._sync_stream()

    def _want_stream(self, st, now):
        return self.state != 'off'

    @staticmethod
    def _pulled(st, now):
        return st.enc == 'on' and st.listen_gen == st.gen and (now - st.last_listen < LISTEN_FRESH_S)

    def _listening(self, now):
        return self._pulled(self.streams['session'], now)

    def _sync_stream(self, why='session', mode=None):
        err = None
        for st in [self.streams[mode]] if mode else self.streams.values():
            with self.lock:
                want, enc = (self._want_stream(st, time.time()), st.enc)
            try:
                if want and enc == 'off':
                    self._start_stream(st, why)
                elif not want and enc == 'on':
                    self._stop_stream(st)
            except Exception as ex:
                err = ex
        if err is not None:
            raise err

    def _start_stream(self, st, why):
        with self.lock:
            if st.enc != 'off' or not self._want_stream(st, time.time()):
                return
            self._reset_hls(st)
            st.gen += 1
            self._start_ffmpeg(st)
            st.enc = 'on'
            st.started = time.time()
            st.run = {'at': time.time(), 'listen_s': 0, 'session_s': 0}
        self._event('stream_started', mode=st.mode, why=why, scene=None)

    def _stop_stream(self, st, reason=None, ff=None):
        with self.lock:
            if st.enc != 'on' or (ff is not None and st.ff is not ff):
                return
            if ff is None and self._want_stream(st, time.time()):
                return
            st.enc = 'stopping'
            ff, st.ff = (st.ff, None)
            run, st.run = (st.run, None)
            st.seq_floor = st.seq_start + int(st.produced / SR) + 2
        try:
            if ff:
                threading.Thread(target=self._quietly, args=(ff.stdin.close,), daemon=True).start()
                try:
                    ff.wait(timeout=5)
                except Exception:
                    self._quietly(ff.kill)
                    self._quietly(ff.wait, 5)
        finally:
            with self.lock:
                try:
                    self._reset_hls(st)
                except Exception:
                    eng.log('clearing the segments after a stop failed (tried again before the next start)\n' + traceback.format_exc())
                st.enc = 'off'
        if reason is None:
            reason = 'nobody listening'
        extra = {}
        if run:
            extra = {'min': round((time.time() - run['at']) / 60, 1), 'listened_min': round(run['listen_s'] / 60, 1), 'session_min': round(run['session_s'] / 60, 1)}
        self._event('stream_stopped', mode=st.mode, reason=reason, **extra)

    @staticmethod
    def _quietly(fn, *a):
        try:
            fn(*a)
        except Exception:
            pass

    def _start_ffmpeg(self, st):
        tag = secrets.token_hex(4)
        st.seq_start = max(int(time.time()), st.seq_floor)
        cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'warning', '-f', 's16le', '-ar', str(SR), '-ac', '2', '-i', 'pipe:0', '-threads', '1', '-c:a', 'aac', '-b:a', '192k', '-f', 'hls', '-hls_time', '1', '-hls_list_size', '10', '-hls_flags', 'delete_segments+independent_segments+omit_endlist+temp_file', '-start_number', str(st.seq_start), '-hls_segment_filename', os.path.join(st.hls, 'seg%s_%%d.ts' % tag), os.path.join(st.hls, 'live.m3u8')]
        st.ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        self._stream_begins(st)

    def watch(self):
        while not self.stopping.wait(1.0):
            try:
                self._sync_stream()
            except Exception:
                eng.log('stream sync failed\n' + traceback.format_exc())
            try:
                now = time.time()
                with self.lock:
                    listening = self._listening(now)
                    state, sid = (self.state, self.session_id)
                    for st in self.streams.values():
                        if st.run and self._pulled(st, now):
                            st.run['listen_s'] += 1
                            if st.mode == 'session' and state in ('opening', 'live', 'closing'):
                                st.run['session_s'] += 1
                if state == 'ready':
                    if listening:
                        with self.lock:
                            go = self.state == 'ready' and self.session_id == sid
                            if go:
                                self.state = 'opening'
                                self.open_seen = now
                        if go:
                            self._event('listening')
                    elif now - self.opened_at > self.args.ready_timeout:
                        self._close('the listener never started', sid)
                elif state == 'opening':
                    waited, pause = (now - self.open_seen, OPENING_PAUSE_S)
                    if waited >= pause:
                        with self.lock:
                            if self.state == 'opening' and self.session_id == sid and self.engine:
                                self.engine.submit(self.opening)
                                ear = self.opening.get('side') if self.opening.get('side') in ('L', 'R') else None
                                for t in self.pending_talk:
                                    side = t.get('side') or ear
                                    self.engine.submit(dict({'op': 'talk', 'text': t['text']}, **{'side': side} if side else {}, **{'voice': t['voice']} if t.get('voice') else {}, **{'who': t['who']} if t.get('who') else {}))
                                self.pending_talk = []
                                self.state = 'live'
                                self.live_since = now
                elif state == 'live':
                    if now - self.streams['session'].last_listen > self.args.idle:
                        self._close('nobody listening for %d s' % self.args.idle, sid)
                    elif now - self.live_since >= self.args.max_session_min * 60:
                        self.end({}, reason='time limit (%g min)' % self.args.max_session_min)
                    elif not self._pair_tick(now):
                        self._maybe_remind(now, listening)
                elif state == 'closing':
                    with self.lock:
                        done = self.session_id == sid and self.engine is not None and self.engine.idle() and (not any((c.stop_at is None for c in self.engine.clips)))
                    if done and now - self.closing_since > 1.0:
                        if getattr(self, '_tail', None) is None:
                            self._tail = now
                        elif now - self._tail >= CLOSE_TAIL_S:
                            self._tail = None
                            self._close(self.close_reason or 'ended', sid)
                    if now - self.closing_since > (CLOSE_MAX_PAIR_S if self.engine is not None and self.engine.pair else CLOSE_MAX_S):
                        self._tail = None
                        self._close(self.close_reason or 'ended (closing took over a minute)', sid)
            except Exception:
                eng.log('watch error\n' + traceback.format_exc())

    def _pair_tick(self, now):
        with self.lock:
            e, plan, sid = (self.engine, self.plan, self.session_id)
            if e is None or not e.pair or (not plan):
                return False
            el = (now - self.live_since) / 60
            last = max(self.last_listener or 0, self.live_since)
            quiet = (now - last) / 60
            if plan['mode'] == 'sleep':
                if self.last_listener and self.last_listener != plan['seen_listener']:
                    plan['seen_listener'] = self.last_listener
                    plan['asleep'] = False
                    if el > plan['target_min'] / 2 and plan['target_min'] < el + PAIR_LATE_EXTEND_MIN:
                        plan['target_min'] = round(min(PAIR_SLEEP_CAP, el + PAIR_LATE_EXTEND_MIN), 1)
                        eng.log('pair plan: listener active late, %.1f min now' % plan['target_min'])
                if not plan['asleep'] and quiet >= (ASLEEP_FOCUS_MIN if self.focus else ASLEEP_QUIET_MIN):
                    plan['asleep'] = True
                    t = round(min(plan['target_min'], max(el + ASLEEP_LEFT_MIN, PAIR_SLEEP_FLOOR)), 1)
                    eng.log('pair plan: listener seems asleep (%.0f min quiet), %.1f -> %.1f min' % (quiet, plan['target_min'], t))
                    plan['target_min'] = t
            e.set_pace(pair_pace(plan, el, quiet))
            winddown = plan['mode'] == 'sleep' and (not plan['winddown']) and (el >= plan['target_min'] - WINDDOWN_BEFORE_MIN)
            if winddown:
                plan['winddown'] = True
            over = plan['mode'] == 'sleep' and el >= plan['target_min'] + WINDDOWN_GRACE_MIN
        if winddown:
            self._event('winddown', session_id=sid, session_min=round(el, 1), target_min=plan['target_min'], drawn_min=plan['drawn_min'], asleep=plan['asleep'], quiet_min=round(quiet, 1))
        if over:
            self.end({}, reason='sleep plan (%g min)' % plan['target_min'])
            return True
        return False

    def _maybe_remind(self, now, listening):
        with self.lock:
            info = self.engine.action_info() if self.engine else None
            idle = self.engine.idle() if self.engine else False
            st = self.engine.state() if self.engine else {}
            tools = self.engine.tools() if self.engine else []
        if not info:
            return
        if info['seq'] != self.reminder_seq:
            self.reminder_seq = info['seq']
            m = draw_minutes(self.args.action_reminder_median)
            self.reminder_at = now + m * 60
            eng.log('next reminder in %.1f min (action %d)' % (m, info['seq']))
            return
        if now < self.reminder_at or not listening or (not idle):
            return
        m = draw_minutes(self.args.action_reminder_again_median)
        self.reminder_at = now + m * 60
        eng.log('reminder sent; next in %.1f min if nothing changes' % m)
        said, dropped = (st.get('talk_said', 0), st.get('talk_dropped', 0))
        talk = {'said': said - self.reminder_talk[0], 'dropped': dropped - self.reminder_talk[1]}
        self.reminder_talk = (said, dropped)
        had = {u['tool'] for u in info['used']}
        unused = [{'tool': t['tool'], 'zh': t['zh'], 'feel': t.get('feel')} for t in tools if t['tool'] not in had]
        extra = {}
        if st.get('pair') and self.plan:
            extra = {'pair': st['pair'], 'plan': dict(self.plan)}
        self._event('action_reminder', session_id=self.session_id, action_seq=info['seq'], tool=info['tool'], side=info['side'], action_min=round(info['for_s'] / 60, 1), session_min=round((now - self.live_since) / 60, 1), used=info['used'], unused=unused, talk=talk, voice_left=max(0, self.usage.cap - self.usage.today()), **extra)

    def pump(self):
        while not self.stopping.is_set():
            busy = False
            for st in list(self.streams.values()):
                ff = sid = None
                try:
                    with self.lock:
                        ff, sid = (st.ff, self.session_id)
                    if ff is None:
                        continue
                    busy = True
                    due = (time.monotonic() - st.t0 + LEAD_S) * SR
                    if due - st.produced > PREFILL_S * SR + 3 * SR:
                        self.underruns += 1
                        eng.log('%s stream fell behind by %.1fs, skipping' % (st.mode, (due - st.produced) / SR))
                        st.produced = int(due) - BLOCK
                    while st.produced < due:
                        with self.lock:
                            if st.ff is not ff:
                                break
                            ses = self.engine.step(BLOCK) if st.mode == 'session' and self.engine is not None else None
                            out = st.mix(ses, eng.np.zeros((BLOCK, 2)))
                        ff.stdin.write((out * 32767).astype('<i2').tobytes())
                        st.produced += BLOCK
                    if st.ff is ff:
                        ff.stdin.flush()
                except (BrokenPipeError, ValueError, AttributeError, OSError):
                    try:
                        if ff is not None and st.ff is ff:
                            eng.log('%s ffmpeg went away (state %s)' % (st.mode, self.state))
                            self._stop_stream(st, 'stream encoder stopped', ff=ff)
                            if st.mode == 'session' and self.state != 'off':
                                self._close('stream encoder stopped', sid)
                    except Exception:
                        eng.log('stopping a broken encoder failed\n' + traceback.format_exc())
                        time.sleep(0.5)
                except Exception:
                    eng.log('pump error\n' + traceback.format_exc())
                    time.sleep(0.5)
            time.sleep(0.02 if busy else 0.2)

    def state_json(self):
        with self.lock:
            s = self.engine.state() if self.engine else {'now_playing': None, 'paused': False, 'speaking': False, 'trim_db': 0.0, 'queue': [], 'history': [], 'duo': False}
        with self.lock:
            info = self.engine.action_info() if self.engine else None
            idle = self.engine.idle() if self.engine else True
        s.update(session_id=self.session_id, action_seq=info['seq'] if info else None, idle=idle)
        s.update(action_min=round(info['for_s'] / 60, 1) if info else None, session_min=round((time.time() - self.live_since) / 60, 1) if self.live_since and self.state != 'off' else None)
        if s.get('pair') and self.plan:
            s['pair']['plan'] = dict(self.plan)
        s.update(session=self.state, underruns=self.underruns, voice_today=self.usage.today(), voice_cap=self.usage.cap, listening=self._listening(time.time()), stream=self.streams['session'].enc, epoch=self.epoch, streams={m: {'stream': st.enc, 'playing': self._pulled(st, time.time())} for m, st in self.streams.items()})
        ses = {'db': self.session_trim, 'range': [eng.CFG['trim_min_db'], eng.CFG['trim_max_db']]}
        s['trims'] = {'session': ses}
        s['trim_db'], s['trim_range'] = (ses['db'], ses['range'])
        return s

    def command(self, cmd):
        if not isinstance(cmd, dict):
            raise ValueError('command must be a JSON object')
        eng.check_command(cmd)
        ses = cmd.get('session')
        if ses is None:
            return self._command(cmd)
        with self.lock:
            if not isinstance(ses, dict) or ses.get('epoch') != self.epoch or ses.get('id') != self.session_id or (self.state not in ('ready', 'opening', 'live')):
                raise ValueError('这一场已经结束了（推流现在是另一场，或者没有在进行的场次）')
            return self._command(cmd)

    def _command(self, cmd):
        op = cmd.get('op')
        if op in ('hold', 'release'):
            with self.lock:
                if op == 'hold':
                    self.last_listener = time.time()
                if self.state not in ('opening', 'live') or self.engine is None:
                    return {'done': False, 'state': self.state}
                if op == 'hold':
                    self.engine.hold(float(cmd.get('s') or 90))
                else:
                    self.engine.release()
                return {'done': True}
        if op == 'listener':
            with self.lock:
                if isinstance(cmd.get('focus'), bool):
                    self.focus = cmd['focus']
                if cmd.get('seen', True) is not False:
                    self.last_listener = time.time()
            return {'done': True}
        who = cmd.get('who')
        if who is not None and (not isinstance(who, str) or who not in self.voices):
            raise ValueError('不认识的 who：%s（有 %s）' % (json.dumps(who, ensure_ascii=False), '、'.join(self.voices)))
        if who and isinstance(cmd.get('steps'), list):
            cmd = dict(cmd, steps=[dict(st, who=who) if isinstance(st, dict) else st for st in cmd['steps']])
        if op == 'trim':
            return self.trim(float(cmd.get('db') if cmd.get('db') is not None else -3), cmd.get('mode'))
        self._check_voices(cmd)
        if op == 'open':
            return self.open(cmd)
        if op == 'end':
            return self.end(cmd)
        with self.lock:
            if self.state in ('off', 'closing'):
                raise ValueError('现在没有在进行的 ASMR（先 open）' if self.state == 'off' else '正在收尾')
            if self.state in ('ready', 'opening') and op == 'talk':
                self._check_talk(cmd, '')
                pair_who = who or eng.CFG['main_voice'] if self.engine.pair else None
                mine = [t for t in self.pending_talk if pair_who is None or (t.get('who') or eng.CFG['main_voice']) == pair_who]
                room = self.TALK_MAX_LINES - len(mine)
                if room <= 0:
                    raise ValueError('开场前最多留 %d 段，开始以后再留' % self.TALK_MAX_LINES)
                extra = dict({'voice': cmd['voice']} if cmd.get('voice') else {}, **{'side': cmd['side']} if cmd.get('side') in ('L', 'R', 'C') else {}, **{'who': who} if who else {})
                self.pending_talk += [dict({'text': t}, **extra) for t in cmd['lines']][:room]
                out = {'ids': ['later'] * min(room, len(cmd['lines'])), 'later': True}
                left = list(range(room + 1, len(cmd['lines']) + 1))
                if left:
                    out['not_queued'] = left
                    out['note'] = '第 %s 段没排上：开场前一共只能留 %d 段，已经留满了。这%s段等听众开始听以后再放。' % ('、'.join(map(str, left)), self.TALK_MAX_LINES, '几' if len(left) > 1 else '')
                return out
            if self.state in ('ready', 'opening') and op != 'trim':
                raise ValueError('听众还没开始听，开始以后再发')
            if op == 'seq':
                steps = self._check_seq(cmd.get('steps'))
                return {'ids': self.engine.submit_seq([self._stop_ear(st) for st in self._talk_lines(steps)])}
            if op == 'talk':
                self._check_talk(cmd, '')
                return {'ids': [self.engine.submit(st) for st in self._talk_lines([cmd])]}
            return {'id': self.engine.submit(self._stop_ear(cmd))}
    TALK_MAX_LINES = 4
    TALK_MAX_CHARS = 150

    def _check_talk(self, cmd, where):
        lines = cmd.get('lines')
        if not isinstance(lines, list) or not lines or (not all((isinstance(t, str) and t.strip() for t in lines))):
            raise ValueError('%stalk 后面要有话，一段放在一对引号里' % where)
        if len(lines) > self.TALK_MAX_LINES:
            raise ValueError('%s一次 talk 最多 %d 段（这次 %d 段）：说完了下次再留' % (where, self.TALK_MAX_LINES, len(lines)))
        long_ = [i + 1 for i, t in enumerate(lines) if len(t) > self.TALK_MAX_CHARS]
        if long_:
            raise ValueError('%s第 %s 段超过 %d 字，拆成两段' % (where, '、'.join(map(str, long_)), self.TALK_MAX_CHARS))

    def _talk_lines(self, steps):
        out, ear = ([], (self.engine.now_playing or self.engine._stopped or {}).get('side'))
        for st in steps:
            op = st.get('op')
            if op == 'bed':
                ear = st['side'] if st.get('side') in ('L', 'R') else ear if ear in ('L', 'R') and self.engine._spans_for(st.get('tool'), ear) else None
            elif op == 'side':
                ear = st.get('side') or {'L': 'R', 'R': 'L'}.get(ear)
            if op != 'talk':
                out.append(st)
                continue
            side = st.get('side') or (ear if ear in ('L', 'R') else None)
            out += [dict({'op': 'talk', 'text': t}, **{'side': side} if side else {}, **{'voice': st['voice']} if st.get('voice') else {}, **{'who': st['who']} if st.get('who') else {}) for t in st['lines']]
        return out

    def _check_voices(self, cmd):
        if not isinstance(cmd, dict):
            raise ValueError('指令要是一个 JSON 对象')
        lines = []
        for c in [cmd] + (cmd.get('steps') if isinstance(cmd.get('steps'), list) else []):
            if isinstance(c, dict):
                who = c.get('who')
                if who is not None and who not in self.voices:
                    raise ValueError('不认识的 who：%s（有 %s）' % (who, '、'.join(self.voices)))
                if 'voice' in c:
                    lines.append((c['voice'], c.get('side')))
                if isinstance(c.get('say'), dict) and 'voice' in c['say']:
                    lines.append((c['say']['voice'], c['say'].get('side')))
        bad = [v for v, _ in lines if not isinstance(v, str) or v not in self.voices]
        if bad:
            raise ValueError('没有配置这个声音：%s（voices 里有 %s）' % ('、'.join(sorted({json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v for v in bad})), '、'.join(self.voices)))
        pair = self.engine is not None and self.engine.pair is not None and (cmd.get('op') != 'open')
        if not pair and any((eng.other_voice({'voice': v}) and ear not in ('L', 'R', 'C') for v, ear in lines)):
            raise ValueError('%s的话要写在哪里说（L、R 或 C）' % '、'.join(sorted({v for v, ear in lines if eng.other_voice({'voice': v}) and ear not in ('L', 'R', 'C')})))
    SEQ_OPS = ('say', 'stop', 'bed', 'side', 'resume', 'talk', 'swap')
    SEQ_MAX = 4

    def tools_json(self, duo=False):
        if self.engine is not None:
            return self.engine.tools(duo=True if duo else None)
        return eng.Engine(self.args.catalog).tools(duo=True if duo else None, pair=True if duo else None)

    def _check_seq(self, steps):
        if not isinstance(steps, list) or not steps:
            raise ValueError('一串里没有步骤')
        duo = self.engine.duo_ahead()
        if len(steps) > self.SEQ_MAX:
            raise ValueError('一串最多 %d 步（这次 %d 步）：一串只写一次转场，比如这边收尾、再换' % (self.SEQ_MAX, len(steps)))
        started = None
        for i, s in enumerate(steps):
            op = s.get('op') if isinstance(s, dict) else None
            duo = duo or bool(eng.other_voice(s.get('say') if op in ('bed', 'side', 'stop', 'resume', 'swap') else s if op in ('say', 'talk') else None))
            if op not in self.SEQ_OPS:
                raise ValueError('第 %d 步不能放进一串：%s（一串里只能用 say、stop、bed、side、resume、talk）' % (i + 1, op))
            if s.get('now'):
                raise ValueError('第 %d 步：一串里的步骤都按顺序排着' % (i + 1))
            if op == 'say' and s.get('fresh') and (i > 0 or s.get('mode') != 'insert'):
                raise ValueError('第 %d 步：--fresh 只跟 --insert 一起、放在第一步（回应听众时先清掉之前留的话）' % (i + 1))
            if op == 'say' and s.get('mode') == 'insert' and (i > 0):
                raise ValueError('第 %d 步：--insert 只能放在第一步（马上说的话先说，后面的再排着）' % (i + 1))
            if op == 'talk':
                if i != len(steps) - 1:
                    raise ValueError('第 %d 步：talk 放在一串的最后（它是这个动作做着时慢慢说的）' % (i + 1))
                self._check_talk(s, '第 %d 步：' % (i + 1))
                continue
            if started and op != 'say':
                raise ValueError('第 %d 步：第 %d 步刚起了新音效（%s），后面只能再接 say。想让它先做一阵再换，过一会儿另发一条' % (i + 1, started[0], started[1]))
            if op == 'bed' and (not self.engine.offered(s.get('tool')) or not self.engine._spans_for(s.get('tool'), None if s.get('side') in (None, 'keep') else s.get('side'), duo=duo)):
                raise ValueError('第 %d 步：没有这个音效或这只耳朵：%s %s（用 tools 看有哪些）' % (i + 1, s.get('tool'), '' if s.get('side') in (None, 'keep') else s.get('side')))
            if op in ('bed', 'side', 'resume', 'swap'):
                started = (i + 1, op)
        return steps

    def _stop_ear(self, cmd):
        line = cmd.get('say')
        if cmd.get('op') == 'stop' and isinstance(line, dict) and (not line.get('side')):
            np_ = self.engine.now_playing or {}
            if np_.get('side') in ('L', 'R'):
                cmd = dict(cmd, say=dict(line, side=np_['side']))
        return cmd

    def playlist(self, path, mode='session'):
        st = self.streams[mode]
        q = dict((kv.split('=', 1) for kv in (path.split('?', 1)[1].split('&') if '?' in path else []) if '=' in kv))
        now = time.time()
        with self.lock:
            current = q.get('e') == self.epoch
            if current:
                st.ok = True
            on = st.enc == 'on'
            if on or current:
                st.last_pull = now
            idle_off = self.state == 'off'
        if not on:
            if not current or idle_off:
                return False
            self._sync_stream(mode=mode)
        deadline = now + START_WAIT_S
        m3u8 = os.path.join(st.hls, 'live.m3u8')
        while True:
            with self.lock:
                on, gen, started = (st.enc == 'on', st.gen, st.started)
            if on:
                try:
                    ready = Path(m3u8).read_text(encoding='utf-8').count('#EXTINF') >= 2
                except OSError:
                    ready = False
                if ready:
                    with self.lock:
                        if st.enc == 'on' and st.gen == gen:
                            st.last_listen, st.listen_gen = (time.time(), gen)
                            st.last_listen_mono = time.monotonic()
                            return True
                deadline = min(deadline, max(started + START_WAIT_S, now + 1.0))
            if time.time() >= deadline:
                return False
            time.sleep(0.1)

    def serve(self):
        srv = self

        class H(BaseHTTPRequestHandler):

            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype='application/json', extra=None):
                b = body if isinstance(body, bytes) else body.encode()
                self.send_response(code)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(b)))
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                p = self.path.split('?')[0]
                if p in ('/', '/index.html'):
                    return self._send(200, PAGE, 'text/html; charset=utf-8', {'Cache-Control': 'no-store'})
                if p == '/state':
                    return self._send(200, json.dumps(srv.state_json(), ensure_ascii=False), extra={'Cache-Control': 'no-store'})
                if p == '/events':
                    q = dict((kv.split('=', 1) for kv in (self.path.split('?', 1)[1].split('&') if '?' in self.path else []) if '=' in kv))
                    after = int(q['after']) if q.get('after', '').isdigit() else None
                    with srv.ev_lock:
                        evs = [] if after is None else [e for e in srv.recent if e['id'] > after]
                        nxt = srv.ev_seq
                    return self._send(200, json.dumps({'next': nxt, 'events': evs}, ensure_ascii=False), extra={'Cache-Control': 'no-store'})
                if p == '/tools':
                    duo = 'duo=1' in (self.path.split('?', 1)[1].split('&') if '?' in self.path else [])
                    return self._send(200, json.dumps(srv.tools_json(duo), ensure_ascii=False), extra={'Cache-Control': 'no-store'})
                if p.startswith('/hls/'):
                    parts = p.split('/')[2:]
                    if len(parts) == 2 and parts[0] in ('session',):
                        mode, name = parts
                    elif len(parts) == 1:
                        mode, name = ('session', parts[0])
                    else:
                        return self._send(404, '{}')
                    f = os.path.join(srv.streams[mode].hls, name)
                    if name == 'live.m3u8' and (not srv.playlist(self.path, mode)):
                        return self._send(404, '{}')
                    if not re.match('^(live\\.m3u8|seg[0-9a-f]+_\\d+\\.ts)$', name) or not os.path.exists(f):
                        return self._send(404, '{}')
                    ctype = 'application/vnd.apple.mpegurl' if name.endswith('.m3u8') else 'video/mp2t'
                    cache = 'no-cache' if name.endswith('.m3u8') else 'max-age=60'
                    return self._send(200, Path(f).read_bytes(), ctype, {'Cache-Control': cache})
                return self._send(404, '{}')

            def _body_length(self):
                n = int(self.headers.get('Content-Length', 0))
                if not 0 < n <= 65536:
                    raise ValueError('body must contain 1..65536 bytes')
                return n

            def do_POST(self):
                if self.path != '/cmd':
                    return self._send(404, '{}')
                try:
                    cmd = json.loads(self.rfile.read(self._body_length()) or b'{}')
                    out = srv.command(cmd)
                    return self._send(200, json.dumps(dict(ok=True, **out if isinstance(out, dict) else {}), ensure_ascii=False))
                except Exception as ex:
                    return self._send(400, json.dumps({'ok': False, 'error': '%s: %s' % (type(ex).__name__, ex)}, ensure_ascii=False))
        httpd = ThreadingHTTPServer((self.args.bind, self.args.port), H)
        eng.log('listening on %s:%d' % (self.args.bind, self.args.port))
        self.httpd = httpd
        httpd.serve_forever()

    def _stream_begins(self, st):
        st.t0 = time.monotonic() - PREFILL_S
        st.produced = 0
        st.mix = EarMix(st.mode)

    def trim(self, db, mode=None):
        if not math.isfinite(db):
            raise ValueError('trim must be finite')
        with self.lock:
            self.session_trim = min(eng.CFG['trim_max_db'], max(eng.CFG['trim_min_db'], self.session_trim + db))
            if self.engine is not None:
                self.engine.trim_db = self.session_trim
            return {'trim_db': self.session_trim, 'mode': 'session'}

class EarMix:
    """Final stream limiter; the engine already applies the configured PEQ."""
    LIM_LOOKAHEAD = eng.Engine.LIM_LOOKAHEAD
    _limit = eng.Engine._limit

    def __init__(self, mode='session'):
        self.lim_gain = 1.0
        self.lim_buf = eng.np.zeros((self.LIM_LOOKAHEAD, 2))

    def __call__(self, session, silence):
        return self._limit(session if session is not None else silence)
PAGE = '<!doctype html><html lang="en"><meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>ASMR as code</title><h1>ASMR as code</h1>\n<button id="play">Listen</button><button id="pause">Pause</button>\n<audio id="audio" controls></audio><pre id="state"></pre>\n<script>\nconst audio = document.getElementById(\'audio\');\ndocument.getElementById(\'play\').onclick = async () => {\n const state = await (await fetch(\'/state\')).json();\n audio.src = \'/hls/session/live.m3u8?e=\' + encodeURIComponent(state.epoch);\n audio.play().catch(error => document.getElementById(\'state\').textContent = error.message);\n};\ndocument.getElementById(\'pause\').onclick = () => {audio.pause(); audio.removeAttribute(\'src\'); audio.load();};\nsetInterval(async () => { try {\n const state = await (await fetch(\'/state\')).json();\n document.getElementById(\'state\').textContent = JSON.stringify(state, null, 2);\n} catch(error) {} }, 2000);\n</script></html>'

def arguments(argv=None):
    from .config import read_config, apply_engine, validate_server
    preliminary = argparse.ArgumentParser(add_help=False)
    preliminary.add_argument('--config')
    known, _ = preliminary.parse_known_args(argv)
    data, defaults, base = read_config(known.config)
    parser = argparse.ArgumentParser(parents=[preliminary])
    for key in ('bind', 'catalog', 'state_dir', 'hls', 'public_url', 'partner_voice', 'notify_url'):
        parser.add_argument('--' + key.replace('_', '-'), default=defaults[key])
    parser.add_argument('--tts', choices=('fake', 'fish', 'kokoro'), default=defaults['tts'])
    parser.add_argument('--fake-tts', action='store_const', const='fake', dest='tts', help='use silent test speech')
    parser.add_argument('--port', type=int, default=defaults['port'])
    parser.add_argument('--daily-chars', type=int, default=defaults['daily_chars'])
    for key in ('idle', 'ready_timeout', 'action_reminder_median', 'action_reminder_again_median', 'max_session_min'):
        parser.add_argument('--' + key.replace('_', '-'), type=float, default=defaults[key])
    args = parser.parse_args(argv)
    args.voices = defaults['voices']
    args.catalog = os.path.abspath(args.catalog)
    args.state_dir = os.path.abspath(args.state_dir)
    args.hls = os.path.abspath(args.hls or os.path.join(args.state_dir, 'hls'))
    args.public_url = args.public_url or 'http://127.0.0.1:%d/' % args.port
    # Live playback can overlap decode with outgoing audio. Offline renderers
    # advance faster than the wall clock and keep synchronous loading.
    live = dict(async_bed=True, stage_transitions=True, yield_auto=True,
                dynamic_stroke_end=True, span_cache='pcm',
                bed_levels=str(eng.levels.default_path(args.catalog)))
    live.update(data.get('engine', {}))
    apply_engine(live, base)
    timing = data.get('timing', {})
    allowed = {k for k, v in globals().items() if k.isupper() and isinstance(v, (int, float)) and (k not in ('SR', 'BLOCK', 'ASMR_DAILY_CHARS'))}
    for key, value in timing.items():
        if key not in allowed or not isinstance(value, (int, float)) or (not math.isfinite(value)) or (value <= 0):
            raise ValueError('invalid timing setting: ' + key)
        globals()[key] = value
    validate_server(vars(args))
    return args

def main(argv=None):
    server = Server(arguments(argv))
    server.stopping = threading.Event()
    workers = [threading.Thread(target=server.pump, daemon=True), threading.Thread(target=server.watch, daemon=True)]
    for worker in workers:
        worker.start()
    import signal

    def terminate(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminate)
    try:
        server.serve()
    except KeyboardInterrupt:
        pass
    finally:
        server.stopping.set()
        with server.lock:
            server.state = 'off'
        for stream in server.streams.values():
            server._stop_stream(stream, 'service stopped')
        if hasattr(server, 'httpd'):
            server.httpd.server_close()
        for worker in workers:
            worker.join(timeout=3)
if __name__ == '__main__':
    main()
