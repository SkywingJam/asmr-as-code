/* Sound for this page. Short clips load on demand through <script>, so they also work from file://; names with a slash (the 90 s demo) use fetch.
   Mixing follows the Python engine: finish the stroke before switching, insert lines at a quiet spot, lower the bed by 6 dB under speech, place the voice with KU100 near-field responses. */
(function () {
  'use strict';
  const D = window.ASMR_DATA,
    A = (window.ASMR = {});
  const BASE = document.currentScript.src.replace(/engine\.js.*$/, '');
  const db = v => Math.pow(10, v / 20);
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  A.data = D;
  A.db = db;
  A.clamp = clamp;

  /* ---------- Events ---------- */
  const subs = {};
  A.on = (n, f) => {
    (subs[n] = subs[n] || []).push(f);
    return () => {
      subs[n] = subs[n].filter(x => x !== f);
    };
  };
  const emit = (n, d) => (subs[n] || []).slice().forEach(f => f(d));

  /* ---------- Clips ---------- */
  const raw = {},
    wait = {},
    decoded = new Map();
  window.ASMR_ASSET = (name, b64) => {
    const s = atob(b64),
      u = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i);
    raw[name] = u.buffer;
  };
  function fetchRaw(name) {
    if (raw[name]) return Promise.resolve(raw[name]);
    if (wait[name]) return wait[name];
    if (name.includes('/'))
      return (wait[name] = fetch(BASE + name)
        .then(r => {
          if (!r.ok) throw new Error(name);
          return r.arrayBuffer();
        })
        .then(b => (raw[name] = b))
        .finally(() => delete wait[name]));
    return (wait[name] = new Promise((ok, no) => {
      const s = document.createElement('script');
      s.src = BASE + (name === 'hrir' ? '' : 'audio/') + name + '.js';
      s.onload = () => {
        s.remove();
        delete wait[name];
        raw[name] ? ok(raw[name]) : no(new Error(name));
      };
      s.onerror = () => {
        s.remove();
        delete wait[name];
        no(new Error('cannot load ' + name));
      };
      document.head.appendChild(s);
    }));
  }
  let dctx = null;
  function buffer(name) {
    if (decoded.has(name)) {
      const p = decoded.get(name);
      decoded.delete(name);
      decoded.set(name, p);
      return p;
    }
    const p = fetchRaw(name).then(b => {
      dctx = dctx || new (window.OfflineAudioContext || window.webkitOfflineAudioContext)(2, 1, 48000);
      return new Promise((ok, no) => dctx.decodeAudioData(b.slice(0), ok, no));
    });
    decoded.set(name, p);
    p.catch(() => decoded.delete(name));
    if (decoded.size > 34) decoded.delete(decoded.keys().next().value);
    return p;
  }
  A.preload = names => Promise.all(names.map(buffer));

  /* ---------- Buses ---------- */
  const IOS = /iP(ad|hone|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  /* Play a short silent <audio> to wake the system output: it often still works when Web Audio has gone mute (bugs.webkit.org 291892) */
  let kick = null;
  const nudge = () => {
    if (!IOS) return;
    if (!kick) {
      const n = 2400,
        b = new Uint8Array(44 + n),
        v = new DataView(b.buffer),
        w = (o, t) =>
          [...t].forEach((c, i) => {
            b[o + i] = c.charCodeAt(0);
          });
      w(0, 'RIFF');
      v.setUint32(4, 36 + n, true);
      w(8, 'WAVEfmt ');
      v.setUint32(16, 16, true);
      v.setUint16(20, 1, true);
      v.setUint16(22, 1, true);
      v.setUint32(24, 8000, true);
      v.setUint32(28, 8000, true);
      v.setUint16(32, 1, true);
      v.setUint16(34, 8, true);
      w(36, 'data');
      v.setUint32(40, n, true);
      b.fill(128, 44);
      kick = new Audio(URL.createObjectURL(new Blob([b], { type: 'audio/wav' })));
    }
    try {
      kick.currentTime = 0;
      const p = kick.play();
      if (p) p.catch(() => {});
    } catch (e) {}
  };
  let ctx = null,
    N = null,
    want = false,
    volume = 0.5;
  try {
    const v = parseFloat(sessionStorage.getItem('asmr-vol'));
    if (v >= 0 && v <= 1) volume = v;
  } catch (e) {}
  const volGain = v => (v <= 0 ? 0 : db(v >= 0.5 ? -6 + (v - 0.5) * 20 : -6 - (0.5 - v) * 56)); // middle = 6 dB below the engine's level, top = +4 dB (limited afterwards)
  function build() {
    const C = window.AudioContext || window.webkitAudioContext;
    try {
      ctx = new C({ sampleRate: 48000, latencyHint: 'interactive' });
    } catch (e) {
      ctx = new C();
    }
    const g = v => {
      const n = ctx.createGain();
      n.gain.value = v;
      return n;
    };
    N = { sum: g(1), beds: g(1), duck: g(1), voice: g(1), fx: g(1), gate: g(1), vol: g(volGain(volume)), post: g(db(-5.7)) };
    N.beds.connect(N.duck).connect(N.sum);
    N.voice.connect(N.sum);
    N.fx.connect(N.sum);
    N.sum.connect(N.gate);
    const lim = ctx.createDynamicsCompressor();
    lim.threshold.value = -10;
    lim.knee.value = 0;
    lim.ratio.value = 20;
    lim.attack.value = 0.002;
    lim.release.value = 0.12;
    N.gate.connect(N.vol).connect(lim).connect(N.post).connect(ctx.destination);
    const sp = ctx.createChannelSplitter(2);
    N.gate.connect(sp);
    N.an = [0, 1].map(i => {
      const a = ctx.createAnalyser();
      a.fftSize = 1024;
      a.smoothingTimeConstant = 0;
      sp.connect(a, i);
      return a;
    });
    N.tmp = new Float32Array(1024);
    ctx.onstatechange = () => emit('state');
  }
  A.start = async function () {
    // only call from a user gesture
    if (navigator.audioSession) {
      try {
        navigator.audioSession.type = 'playback';
      } catch (e) {}
    }
    if (!ctx) build();
    else if (want && ctx.state === 'running') return ctx;
    clearTimeout(sleepT);
    want = true;
    nudge();
    if (IOS && ctx.state === 'running' && ctx.currentTime > 0.5)
      await Promise.race([ctx.suspend(), new Promise(r => setTimeout(r, 300))]).catch(() => {}); // stopped and started right away: still do a real restart
    if (ctx.state !== 'running') await Promise.race([ctx.resume(), new Promise(r => setTimeout(r, 1200))]); // resume() sometimes never settles in WebKit, so do not wait forever
    const t = ctx.currentTime;
    N.gate.gain.cancelScheduledValues(t);
    N.gate.gain.setValueAtTime(0, t);
    N.gate.gain.linearRampToValueAtTime(1, t + 0.5);
    try {
      chan && chan.postMessage('playing');
    } catch (e) {}
    emit('playing', true);
    return ctx;
  };
  let sleepT = 0;
  A.stopAll = function (why) {
    if (!ctx || !want) {
      emit('stop', why);
      return;
    }
    want = false;
    const t = ctx.currentTime;
    N.gate.gain.cancelScheduledValues(t);
    N.gate.gain.setValueAtTime(N.gate.gain.value, t);
    N.gate.gain.linearRampToValueAtTime(0, t + 0.12);
    const old = [...live];
    live.clear();
    setTimeout(
      () =>
        old.forEach(s => {
          try {
            s.stop();
          } catch (e) {}
        }),
      140,
    );
    N.duck.gain.cancelScheduledValues(t);
    N.duck.gain.setTargetAtTime(1, t + 0.2, 0.05);
    sessions.forEach(s => s._reset());
    clearTimeout(sleepT);
    sleepT = setTimeout(() => {
      if (!want && ctx.state === 'running') ctx.suspend();
    }, 700);
    emit('playing', false);
    emit('stop', why);
  };
  A.isPlaying = () => want;
  A.now = () => (ctx ? ctx.currentTime : 0);
  A.ctx = () => ctx;
  A.bus = () => N;
  A.getVolume = () => volume;
  A.plainGain = () => Math.min(1, volGain(volume) * db(-5.7)); // volume for a plain <audio> outside the buses
  A.setVolume = v => {
    volume = clamp(v, 0, 1);
    try {
      sessionStorage.setItem('asmr-vol', volume);
    } catch (e) {}
    if (N) N.vol.gain.setTargetAtTime(volGain(volume), ctx.currentTime, 0.03);
    emit('volume', volume);
  };
  /* Loudness per ear right now, 0..1, independent of the volume slider; drives the visuals */
  A.levels = function () {
    if (!N || !want) return [0, 0];
    return N.an.map(a => {
      a.getFloatTimeDomainData(N.tmp);
      let s = 0;
      for (let i = 0; i < 1024; i++) s += N.tmp[i] * N.tmp[i];
      return clamp((10 * Math.log10(s / 1024 + 1e-12) + 62) / 40, 0, 1);
    });
  };

  /* Leaving, page cache, or another tab starting to play: stop here */
  /* iPad and iPhone: when Safari cleans up an old page that had audio, it can mute the new page while the state still says running
     (bugs.webkit.org 276687, open as of 2026-12). So close the context when leaving, and reload when coming back through the page cache */
  let dead = false;
  window.addEventListener('pagehide', () => {
    A.stopAll('leave');
    if (!ctx) return;
    if (IOS) {
      dead = true;
      ctx.close().catch(() => {});
    } else ctx.suspend();
  });
  window.addEventListener('pageshow', e => {
    if (e.persisted && dead) location.reload();
  });
  let chan = null;
  try {
    chan = new BroadcastChannel('asmr-as-code');
    chan.onmessage = () => want && A.stopAll('other');
  } catch (e) {}
  /* iPad and iPhone cut the sound on app switches, calls and headphone changes; sometimes the state is running but the clock stands still.
     WebKit only allows resuming on finger up, so try on down, up and return; if the clock is stuck, suspend and resume */
  let rv = 0,
    back = 0;
  const cycle = () =>
    ctx
      .suspend()
      .then(() => want && ctx.resume())
      .catch(() => {});
  const revive = () => {
    if (!want || !ctx) return;
    if (ctx.state !== 'running') {
      ctx.resume().catch(() => {});
      return;
    }
    const c = ctx.currentTime;
    clearTimeout(rv);
    rv = setTimeout(() => {
      if (want && ctx.state === 'running' && ctx.currentTime === c) cycle();
    }, 300);
  };
  ['pointerdown', 'pointerup', 'touchend', 'click'].forEach(n => document.addEventListener(n, revive, { capture: true, passive: true }));
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      back = Date.now();
      return;
    }
    if (IOS && want && ctx && ctx.state === 'running' && Date.now() - back > 1500) cycle();
    else revive();
  });
  window.addEventListener('focus', revive); // after a switch it can be mute even with a running clock, so restart
  window.addEventListener('keydown', e => {
    if (e.key === 'Escape') A.stopAll('esc');
  });

  /* ---------- Sources ---------- */
  const live = new Set();
  function source(buf) {
    const s = ctx.createBufferSource();
    s.buffer = buf;
    live.add(s);
    s.onended = () => live.delete(s);
    return s;
  }
  const envCache = {};
  function envOf(b64) {
    if (envCache[b64]) return envCache[b64];
    const s = atob(b64),
      u = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i);
    return (envCache[b64] = u);
  }

  /* A looping bed. side is L, R or both */
  A.clipOf = (tool, side) => (D.beds[tool + '-' + side] ? tool + '-' + side : D.beds[tool + '-both'] ? tool + '-both' : null);
  A.sidesOf = tool => ['L', 'R', 'both'].filter(s => D.beds[tool + '-' + s]);
  class Track {
    constructor(clip, buf, o = {}) {
      this.clip = clip;
      this.m = D.beds[clip];
      this.buf = buf;
      this.o = o;
      this.fade = ctx.createGain();
      this.fade.gain.value = 0;
      this.lv = ctx.createGain();
      this.lv.gain.value = o.level == null ? 1 : o.level;
      this.el = this.m.env.map(envOf);
      this.t0 = 0;
      this.off = 0;
      this.end = Infinity;
      if (o.mono) {
        // take the ear with sound and let Spatial place it
        const sp = ctx.createChannelSplitter(2);
        this.fade.connect(sp);
        sp.connect(this.lv, clip.endsWith('-R') ? 1 : 0);
      } else this.fade.connect(this.lv);
      this.lv.connect(o.to || N.beds);
    }
    start(at, from, fade = 0.12) {
      const m = this.m;
      at = Math.max(at || 0, ctx.currentTime + 0.01);
      const ons = m.gaps.filter(g => g[1] < m.b - 3).map(g => Math.max(0, g[1] - 0.1));
      this.off = from != null ? from : ons.length ? ons[Math.floor(Math.random() * ons.length)] : m.a;
      this.t0 = at;
      const s = (this.src = source(this.buf));
      s.loop = true;
      s.loopStart = m.a;
      s.loopEnd = m.b;
      s.connect(this.fade);
      s.start(at, this.off);
      this.fade.gain.setValueAtTime(0, at);
      this.fade.gain.linearRampToValueAtTime(m.gain, at + fade);
      return this;
    }
    pos(t) {
      const m = this.m;
      let p = this.off + Math.max(0, t - this.t0);
      return p < m.b ? p : m.a + ((p - m.a) % (m.b - m.a));
    }
    /* When this stroke ends: the nearest pause ahead */
    strokeEnd(t, search = 3.5) {
      const m = this.m,
        p = this.pos(t);
      let best = null;
      for (const add of [0, m.b - m.a])
        for (const g of m.gaps) {
          const d = g[0] + add - p;
          if (d < 0.12 || d > search) continue;
          const q = g[2] - d * 2.2 + Math.min(1.2, g[1] - g[0]) * 6;
          if (!best || q > best.q) best = { q, d };
        }
      return t + (best ? best.d + 0.04 : 0.4);
    }
    /* The quietest spot in the next few seconds, for inserted lines */
    quiet(t, within = 1.8) {
      let bi = 0,
        bv = 1e9;
      for (let i = 0; i < within * 20; i++) {
        const [l, r] = this.level(t + i / 20 + 0.1),
          v = Math.max(l, r) + i * 0.004;
        if (v < bv) {
          bv = v;
          bi = i;
        }
      }
      return t + bi / 20;
    }
    level(t) {
      if (t < this.t0 || t > this.end) return [0, 0];
      const i = Math.floor(this.pos(t) * 50);
      return this.el.map(e => (e[i] || 0) / 255);
    }
    gain(v, tau = 0.12) {
      this.lv.gain.setTargetAtTime(v, ctx.currentTime, tau);
      return this;
    }
    stop(at, fade = 0.18) {
      if (!this.src || this.end < Infinity) return this;
      at = Math.max(at || 0, ctx.currentTime + 0.01);
      this.end = at + fade;
      this.fade.gain.cancelScheduledValues(at);
      this.fade.gain.setValueAtTime(at < this.t0 + 0.12 ? 0 : this.m.gain, at);
      this.fade.gain.linearRampToValueAtTime(0, at + fade);
      try {
        this.src.stop(at + fade + 0.05);
      } catch (e) {}
      return this;
    }
  }
  A.track = async (clip, o) => {
    const b = await buffer('bed-' + clip);
    if (!ctx) throw new Error('not started');
    return new Track(clip, b, o);
  };

  /* ---------- Voice position: -90 left ear, 0 in front, 90 right ear ---------- */
  const H = D.hrir;
  let irs = null;
  const bank = {};
  async function loadIR() {
    if (irs) return;
    await fetchRaw('hrir');
    const q = new Int16Array(raw.hrir);
    irs = H.pos.map((_, p) => {
      const L = new Float32Array(H.taps),
        R = new Float32Array(H.taps),
        k = H.peak / 32767;
      for (let i = 0; i < H.taps; i++) {
        const j = (p * H.taps + i) * 2;
        L[i] = q[j] * k;
        R[i] = q[j + 1] * k;
      }
      return [L, R];
    });
  }
  function conv(i) {
    if (bank[i]) return bank[i];
    const c = ctx.createConvolver();
    c.normalize = false;
    const b = ctx.createBuffer(2, H.taps, 48000);
    b.getChannelData(0).set(irs[i][0]);
    b.getChannelData(1).set(irs[i][1]);
    c.buffer = b;
    c.channelCount = 1;
    c.channelCountMode = 'explicit';
    c.connect(N.voice);
    return (bank[i] = c);
  }
  const step = H.pos[1] - H.pos[0];
  const weights = deg => {
    const x = (clamp(deg, -90, 90) + 90) / step,
      i = Math.min(H.pos.length - 2, Math.floor(x)),
      f = x - i;
    return [
      [i, 1 - f],
      [i + 1, f],
    ];
  };
  class Spatial {
    constructor(deg = 0) {
      this.in = ctx.createGain();
      this.g = {};
      this.deg = deg;
      weights(deg).forEach(([i, w]) => {
        this._n(i).gain.value = w;
      });
    }
    _n(i) {
      if (!this.g[i]) {
        const g = ctx.createGain();
        g.gain.value = 0;
        this.in.connect(g);
        g.connect(conv(i));
        this.g[i] = g;
      }
      return this.g[i];
    }
    set(deg, tau = 0.04) {
      this.deg = deg;
      const w = Object.fromEntries(weights(deg)),
        t = ctx.currentTime;
      for (const i in w) this._n(i);
      for (const i in this.g) this.g[i].gain.setTargetAtTime(w[i] || 0, t, tau);
    }
    path(at, from, to, dur) {
      // schedule a move in advance
      const n = Math.max(2, Math.ceil(dur * 25)),
        all = new Set();
      const ds = Array.from({ length: n + 1 }, (_, k) => {
        const u = k / n;
        return from + (to - from) * (u * u * (3 - 2 * u));
      });
      ds.forEach(d => weights(d).forEach(([i]) => all.add(i)));
      all.forEach(i => {
        const c = new Float32Array(ds.map(d => (weights(d).find(w => w[0] === i) || [0, 0])[1]));
        const g = this._n(i).gain;
        g.setValueAtTime(c[0], ctx.currentTime);
        g.setValueCurveAtTime(c, at, dur);
      });
      this.deg = to;
    }
    off() {
      try {
        this.in.disconnect();
      } catch (e) {}
      for (const i in this.g) this.g[i].disconnect();
    }
  }
  A.spatial = async deg => {
    await loadIR();
    return new Spatial(deg);
  };
  const DEG = { L: -90, C: 0, R: 90 };
  A.deg = s => (typeof s === 'number' ? s : DEG[s] == null ? 0 : DEG[s]);

  let duckEnd = 0;
  A.duck = function (a, b, amount = 6) {
    const g = N.duck.gain,
      t = ctx.currentTime;
    g.setTargetAtTime(db(-amount), Math.max(t, a - 0.15), 0.05);
    if (b > duckEnd - 0.3) {
      duckEnd = b;
      g.setTargetAtTime(1, b, 0.17);
    }
  };
  /* Say a line. Returns the real start and end, which the visuals follow */
  A.say = async function (id, o = {}) {
    const v = D.voices[id];
    const [buf] = await Promise.all([buffer('v-' + id), loadIR()]);
    if (!want) return null;
    const at = Math.max(o.at || 0, ctx.currentTime + 0.04),
      from = A.deg(o.side == null ? 'L' : o.side),
      to = o.to == null ? from : A.deg(o.to);
    const s = source(buf),
      g = ctx.createGain(),
      sp = new Spatial(from);
    g.gain.value = v.gain * (o.gain == null ? 1 : o.gain);
    s.connect(g).connect(sp.in);
    if (to !== from) sp.path(at + 0.1, from, to, Math.max(0.4, Math.min(o.move || 2.5, v.dur - 0.2)));
    s.start(at);
    s.onended = () => {
      live.delete(s);
      sp.off();
    };
    if (o.duck !== 0) A.duck(at, at + v.dur, o.duck || 6);
    const r = { id, text: v.text, start: at, end: at + v.dur, side: o.side, from, to, src: s, spatial: sp };
    emit('voice', r);
    return r;
  };
  A.lineDur = id => D.voices[id].dur;
  A.voiceLevel = (id, x) => {
    const v = D.voices[id],
      e = envOf(v.env);
    return x < 0 || x > v.dur ? 0 : (e[Math.floor(x * 50)] || 0) / 255;
  };
  let br = 0;
  A.breath = async function (side, o = {}) {
    if (side !== 'L' && side !== 'R') side = Math.random() < 0.5 ? 'L' : 'R';
    const id = `breath-${side}-${(br++ % 2) + 1}`,
      m = D.shots[id],
      buf = await buffer(id);
    if (!want) return null;
    const at = Math.max(o.at || 0, ctx.currentTime + 0.03),
      s = source(buf),
      g = ctx.createGain();
    g.gain.value = m.gain * (o.gain == null ? 1 : o.gain);
    s.connect(g).connect(N.fx);
    s.start(at);
    const r = { id, side, start: at, end: at + m.dur };
    emit('breath', r);
    return r;
  };
  A.shotLevel = (id, x) => {
    const m = D.shots[id],
      e = envOf(m.env);
    return x < 0 || x > m.dur ? 0 : (e[Math.floor(x * 50)] || 0) / 255;
  };

  /* ---------- A session: queue, inserts, pause-and-switch. Same commands as the engine's /cmd ---------- */
  const sessions = new Set();
  class Session {
    constructor(on = () => {}) {
      this.on = on;
      sessions.add(this);
      this._reset();
      this.timer = setInterval(() => this._pump(), 60);
    }
    _reset() {
      this.q = [];
      this.cur = null;
      this.tool = null;
      this.side = null;
      this.free = 0;
      this.busy = false;
      this.paused = null;
      this.trim = 0;
      this.gen = (this.gen || 0) + 1;
      this.lastSay = 0;
      this.spokeAt = null;
    }
    _ev(kind, d) {
      this.on(Object.assign({ kind }, d));
    }
    /* Resolves with the time the command really takes effect */
    cmd(c) {
      if (c.op === 'say' && c.mode === 'insert') return this._insert(c);
      if (c.op === 'trim') {
        this.trim = clamp(this.trim + c.db, -15, 3);
        if (this.cur) this.cur.gain(db(this.trim), 0.25);
        this._ev('trim', { db: this.trim });
        return Promise.resolve();
      }
      return new Promise(ok => {
        this.q.push({ c, ok });
      });
    }
    clear() {
      this.q = [];
    }
    async _pump() {
      if (this.busy || !this.q.length || !want || !ctx) return;
      if (ctx.currentTime < this.free - 0.12) return;
      this.busy = true;
      const g = this.gen,
        { c, ok } = this.q.shift();
      try {
        ok(await this._run(c, g));
      } catch (e) {
        console.warn('ASMR', e);
        ok(null);
      }
      if (g === this.gen) this.busy = false;
    }
    async _line(say, at, fallback, move) {
      const side = say.side || fallback || 'C',
        from = move && this.spokeAt != null ? this.spokeAt : side;
      const v = await A.say(say.id, { at, side: from, to: side, duck: this.cur && !this.noDuck ? 6 : 0 });
      if (!v) return at;
      this.spokeAt = side;
      this._ev('say', { id: say.id, side, start: v.start, end: v.end, moving: from !== side });
      let end = v.end;
      if (say.then) {
        const b = await A.breath(say.then.side && say.then.side !== 'same' ? say.then.side : side, { at: end + 0.3 });
        if (b) {
          this._ev('breath', b);
          end = b.end;
        }
      }
      return end;
    }
    async _run(c, g) {
      const soon = () => Math.max(ctx.currentTime + 0.05, this.free);
      if (c.op === 'say') {
        const t = this.cur ? this.cur.quiet(soon(), 1.4) : soon() + 0.1;
        const e = await this._line(c, t, this.side === 'both' ? 'C' : this.side);
        this.free = e + 0.5;
        return t;
      }
      if (c.op === 'resume') {
        if (!this.paused) return;
        c = { op: 'bed', tool: this.paused.tool, side: this.paused.side };
      }
      if (c.op === 'wait') {
        this.free = ctx.currentTime + c.s;
        return;
      }
      const stop = c.op === 'stop' || c.op === 'end';
      let tool = c.tool || this.tool || (this.paused && this.paused.tool),
        side = c.side;
      if (c.op === 'side') {
        side = c.side || (this.side === 'L' ? 'R' : 'L');
        if (this.paused) {
          this.paused.side = side;
          if (c.say) this.free = await this._line(c.say, soon(), side, true);
          return;
        }
        if (A.sidesOf(tool).indexOf(side) < 0) tool = 'swab';
      }
      let next = null;
      if (!stop) {
        const ok = A.sidesOf(tool);
        if (!side || side === 'keep') side = this.side || 'L';
        if (ok.indexOf(side) < 0) side = ok[0];
        next = await A.track(tool + '-' + side, { level: db(this.trim) });
        if (c.say) await A.preload(['v-' + c.say.id]);
        if (g !== this.gen) return;
      } else if (c.say) await A.preload(['v-' + c.say.id]);
      let t = soon();
      if (this.cur) {
        const e = c.now || c.hard ? t + 0.05 : this.cur.strokeEnd(t);
        this._ev('waiting', { until: e, cmd: c });
        this.cur.stop(e, c.hard ? 0.012 : 0.14);
        t = c.hard ? e : e + 0.14 + 0.4;
        this._ev('bed-end', { at: e, tool: this.tool, side: this.side });
        if (stop) this.paused = { tool: this.tool, side: this.side };
        this.cur = null;
      }
      if (c.say) t = (await this._line(c.say, t, stop ? (this.side === 'both' ? 'C' : this.side) : side === 'both' ? 'C' : side, !stop)) + 0.45;
      if (g !== this.gen) return;
      if (stop) {
        this.tool = this.side = null;
        this.free = t;
        if (c.op === 'end') {
          const gg = this.gen;
          setTimeout(
            () => {
              if (gg === this.gen) {
                this._ev('end', {});
              }
            },
            Math.max(0, (t - ctx.currentTime) * 1000),
          );
        }
        return t;
      }
      c.hard ? next.start(t, next.m.a + 1.7, 0.008) : next.start(t);
      this.cur = next;
      this.tool = tool;
      this.side = side;
      this.paused = null;
      this.free = next.t0 + 0.3;
      this._ev('bed', { tool, side, start: next.t0, track: next });
      return next.t0;
    }
    async _insert(c) {
      await Promise.all([A.preload(['v-' + c.id]), loadIR()]);
      if (!want) return;
      const t0 = Math.max(ctx.currentTime + 0.05, this.lastSay || 0),
        t = this.cur ? this.cur.quiet(t0, 1.8) : t0;
      this.lastSay = t + A.lineDur(c.id) + 0.4;
      const e = await this._line(c, t, this.side === 'both' ? 'C' : this.side);
      this.lastSay = e + 0.3;
      return t;
    }
  }
  A.session = on => new Session(on);

  /* Run f when the audio clock reaches t */
  A.at = (t, f) => {
    const g = ++atId;
    const ms = Math.max(0, (t - A.now()) * 1000);
    const h = setTimeout(() => {
      if (want) f();
    }, ms);
    return () => clearTimeout(h);
  };
  let atId = 0;

  A.hold = s => {
    live.add(s);
    return s;
  };
})();
