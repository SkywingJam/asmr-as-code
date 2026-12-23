/* The stage: one cat, one hand that follows yours, and one hand that follows commands.
   The canvas stays fixed on screen. While you scroll, the cat moves from the centre to the side (to the top on phones),
   then back to the centre to sleep. story.js drives the command hand through window.STAGE. */
(function () {
  'use strict';
  const A = ASMR,
    X = TEXT,
    TOOLS = EAR_TOOLS,
    $ = s => document.querySelector(s),
    body = document.body,
    clamp = A.clamp,
    TAU = Math.PI * 2;
  const lerp = (a, b, t) => a + (b - a) * t,
    ease = v => {
      v = clamp(v, 0, 1);
      return v * v * (3 - 2 * v);
    };
  const calm = matchMedia('(prefers-reduced-motion:reduce)').matches,
    touchy = matchMedia('(pointer:coarse)').matches;
  const cv = $('#stage'),
    g = cv.getContext('2d'),
    BAR = 48;

  /* Flattens cubic Bezier paths; every line in cat.js is written this way */
  const path = s => {
    const n = s.match(/-?[\d.]+/g).map(Number),
      o = [[n[0], n[1]]];
    for (let i = 2; i < n.length; i += 6) {
      const [x, y] = o[o.length - 1];
      for (let k = 1; k <= 22; k++) {
        const t = k / 22,
          m = 1 - t,
          a = m * m * m,
          b = 3 * m * m * t,
          c = 3 * m * t * t,
          d = t * t * t;
        o.push([a * x + b * n[i] + c * n[i + 2] + d * n[i + 4], a * y + b * n[i + 1] + c * n[i + 3] + d * n[i + 5]]);
      }
    }
    return o;
  };

  let W = 1,
    H = 1,
    S = 1,
    cx = 0,
    oy = 0,
    dpr = 1,
    now = 0,
    tool = 'swab',
    both = false,
    night = 0,
    quiet = false,
    gaze = null;
  const hands = new Map(),
    live = { L: 0, R: 0 },
    mine = { L: 0, R: 0 },
    seen = { L: 0, R: 0 }; // live: any touch; mine: only your own
  const mkEar = k => ({ k, dents: [], th: 0, thv: 0, heat: 0, hx: 72, hy: 150, fl: 0, fk: 0, fkv: 0, itch: 0, bear: 1, tw: [] }),
    ears = { L: mkEar(-1), R: mkEar(1) };
  const pair = () => both || tool === 'finger_massage',
    isBoth = h => (h.auto ? h.two : pair());
  const cat = EAR_KIT({
    g,
    path,
    clamp,
    lerp,
    calm,
    TAU,
    get S() {
      return S;
    },
    get V() {
      return S;
    },
    get cx() {
      return cx;
    },
    get oy() {
      return oy;
    },
    get W() {
      return W;
    },
    get H() {
      return H;
    },
    get now() {
      return now;
    },
    get ears() {
      return ears;
    },
    get hands() {
      return hands;
    },
    get live() {
      return live;
    },
    get night() {
      return night;
    },
    get tool() {
      return tool;
    },
    get quiet() {
      return quiet;
    },
    get gaze() {
      return mouse && now - mouse.t < 6 && mouse.t > rolled ? mouse : gaze;
    },
    pair: () => {
      for (const h of hands.values()) if (!h.gone && isBoth(h)) return true;
      return false;
    },
    wake: () => wake(),
  });
  const { EAR, HOLE, MID, PU, TALL, GIVE, WIDE, OFF, DESK } = cat,
    HALF = cat.BW / 2;

  /* ---------- Where the cat sits ---------- */
  let box = { hero: 800, tray: 116, view: 800, end: 1e9, two: true, band: 0 },
    pose = { a: 0, b: 0 },
    scrollY0 = -1;
  function measure() {
    const vh = $('#vh').offsetHeight,
      w = cv.clientWidth;
    box.view = vh;
    box.hero = $('.hero').offsetHeight;
    box.tray = $('.tray').offsetHeight + $('.peek').offsetHeight;
    box.two = w >= 740;
    box.band = box.two ? 0 : Math.round(clamp(vh * 0.47, 250, 440));
    box.end = $('#end').offsetTop;
    document.documentElement.style.setProperty('--band', box.band + 'px');
  }
  function poses() {
    const slim = W < 620,
      flat = box.view < 480,
      top = flat ? 34 : slim ? 70 : 92,
      bot = flat ? 6 : slim ? 96 : 104,
      room = box.hero - box.tray - BAR;
    const s0 = Math.min((W - 14) / WIDE, (room - top - bot) / TALL, 1.5),
      y0 = BAR + top + Math.max(0, (room - top - bot - TALL * s0) * 0.5);
    let s1, x1, y1;
    const vh = box.view;
    if (box.two) {
      const cw = Math.min(W, 1280),
        l = (W - cw) / 2;
      s1 = Math.min((cw * 0.47 - 24) / WIDE, (vh - BAR - (flat ? 60 : 150)) / TALL, 1.3);
      x1 = l + cw * 0.25;
      y1 = BAR + (flat ? 26 : 60) + clamp((vh - BAR - (flat ? 60 : 150) - TALL * s1) / 2, 0, 70);
    } else {
      s1 = Math.min((W - 40) / WIDE, (box.band - BAR - 84) / (TALL - 22));
      x1 = W / 2;
      y1 = BAR + 14;
    }
    const s2 = Math.min((W - 24) / WIDE, (vh - BAR - (flat ? 24 : 300)) / TALL, 1.25),
      y2 = flat ? BAR + 10 : BAR + (vh - BAR - TALL * s2) * 0.46;
    return [
      [W / 2 - OFF * s0, y0, s0],
      [x1 - OFF * s1, y1, s1],
      [W / 2 - OFF * s2, y2, s2],
    ];
  }
  /* Scroll-linked values go only to the elements that use them, and only when they change: on the root they would restyle the whole page */
  const heroEl = $('.hero'),
    barEl = $('.bar'),
    endEl = $('#end'),
    coverEl = $('#cover'),
    kept = new Map();
  function put(el, key, v) {
    const m = kept.get(el) || kept.set(el, {}).get(el);
    if (m[key] === v) return;
    m[key] = v;
    el.style.setProperty(key, v);
  }
  let P3 = null,
    movedAt = -1e9, // when the cat last changed place
    mouse = null,
    rolled = -9; // Eyes: look at whichever moved last, the mouse or the yarn
  addEventListener(
    'pointermove',
    e => {
      if (e.pointerType !== 'mouse') return;
      mouse = { sx: e.clientX, sy: e.clientY, t: now };
      if (!hands.size) hot = Math.max(hot, performance.now() + 500);
    },
    { passive: true },
  );
  document.documentElement.addEventListener('mouseleave', () => {
    mouse = null;
  });
  /* While Safari's address bar slides away, iPhones report the scroll position only every 100 ms (WKWebViewIOS.mm, "to save power").
     roll.est fills the gaps from the last speed; on touch screens the cat then follows it on a spring, so it glides instead of stepping */
  const roll = { y: -1, v: 0, t: 0, est: 0 },
    glide = { a: 0, av: 0, b: 0, bv: 0 };
  function guess() {
    const y = Math.max(0, scrollY),
      t = performance.now() / 1000,
      age = t - roll.t;
    if (y !== roll.y) {
      const d = y - roll.y;
      // the first report after a rest comes at once, so it holds one frame of movement; a long jump is a link, not a finger
      roll.v = roll.y < 0 || (age > 0.25 && Math.abs(d) > 90) ? 0 : d / (age > 0.25 ? 0.017 : Math.max(age, 0.008));
      roll.y = roll.est = y;
      roll.t = t;
    } else roll.est = age < 0.13 ? Math.max(0, y + roll.v * 0.15 * (1 - Math.exp(-age / 0.15))) : y;
    return roll.est;
  }
  /* Moves glide.a or glide.b towards its goal; false once it has arrived */
  function chase(k, to, dt) {
    const v = k + 'v',
      off = to - glide[k];
    if (!dt || !touchy || calm || (Math.abs(off) < 0.0008 && Math.abs(glide[v]) < 0.02)) {
      glide[k] = to;
      glide[v] = 0;
      return off !== 0;
    }
    glide[v] += (off * 400 - glide[v] * 40) * dt;
    glide[k] += glide[v] * dt;
    return true;
  }
  function place(force, dt = 0) {
    const w = cv.clientWidth,
      h = cv.clientHeight,
      sy = guess();
    if (!w) return;
    if (force || w !== W || h !== H) {
      W = w;
      H = h;
      dpr = Math.min(2, devicePixelRatio || 1);
      const cw = Math.floor(W * dpr),
        ch = Math.floor(H * dpr);
      if (cv.width !== cw || cv.height !== ch) {
        cv.width = cw;
        cv.height = ch;
      }
      measure();
      P3 = poses();
      scrollY0 = -1;
    }
    const ey = box.end - sy,
      from = box.two ? box.view * 0.5 : box.band * 1.05,
      goalA = ease(sy / (box.hero * 0.82)),
      fresh = scrollY0 < 0,
      going = [chase('a', goalA, fresh ? 0 : dt), chase('b', ease(1 - ey / from), fresh ? 0 : dt)].includes(true);
    if (sy === scrollY0 && !going) return;
    if (!fresh && sy !== scrollY0) rolled = now;
    scrollY0 = sy;
    const { a, b } = glide,
      mix = i => lerp(lerp(P3[0][i], P3[1][i], a), P3[2][i], b);
    pose = { a, b };
    const was = [cx, oy, S];
    cx = mix(0);
    oy = mix(1);
    S = mix(2);
    if (was[0] !== cx || was[1] !== oy || was[2] !== S) movedAt = performance.now();
    night = b;
    box.cover = box.two ? 0 : ease((goalA - 0.45) / 0.4) * ease((ey - box.band * 1.02) / (box.band * 0.35));
    clip =
      a < 0.6 || b > 0.4
        ? ''
        : box.two
          ? `inset(0 ${Math.max(0, W - cx - 262 * S)}px 0 0)`
          : `inset(0 0 ${Math.max(0, H - Math.max(box.band, oy + (TALL + 12) * S))}px 0)`;
    put(coverEl, 'opacity', box.cover.toFixed(3));
    put(heroEl, '--a', Math.min(a, 0.42).toFixed(3));
    put(barEl, '--a', Math.max(a, 0.85).toFixed(3));
    put(barEl, '--b', Math.min(b, 0.13).toFixed(3));
    put(endEl, '--b', b.toFixed(3));
    body.classList.toggle('low', a > 0.5);
    body.classList.toggle('night', b > 0.5);
    put(heroEl, '--deskY', P3[0][1] + DESK * P3[0][2] + 'px');
    label();
    wake();
  }
  const local = (E, X, Y) => cat.local(E, X, Y),
    flatPos = (k, u, y) => [cx + k * (HALF + u) * S, oy + y * S];
  function reach(u, y) {
    // 0 inside the ear, distance to the edge outside
    let inside = false,
      best = 1e9;
    const P = EAR.out;
    for (let i = 0, j = P.length - 1; i < P.length; j = i++) {
      const a = P[i],
        b = P[j];
      if (a[1] > y !== b[1] > y && u < ((b[0] - a[0]) * (y - a[1])) / (b[1] - a[1]) + a[0]) inside = !inside;
      best = Math.min(best, Math.hypot(a[0] - u, a[1] - y));
    }
    return inside ? 0 : best;
  }

  /* ---------- Sound under your hand: each stroke starts from an onset in the recording and fades when you stop ---------- */
  class Rub {
    constructor(tr, swap) {
      const c = A.ctx(),
        N = A.bus(),
        G = v => {
          const n = c.createGain();
          n.gain.value = v;
          return n;
        },
        F = (t, f) => {
          const n = c.createBiquadFilter();
          n.type = t;
          n.frequency.value = f;
          return n;
        };
      this.buf = tr.buf;
      this.m = tr.m;
      this.in = G(tr.m.gain);
      this.lo = F('lowshelf', 280);
      this.hi = F('highshelf', 3600);
      this.lp = F('lowpass', 18000);
      this.out = G(0);
      this.in.connect(this.lo).connect(this.hi).connect(this.lp).connect(this.out);
      if (swap) {
        const a = c.createChannelSplitter(2),
          b = c.createChannelMerger(2);
        this.out.connect(a);
        a.connect(b, 0, 1);
        a.connect(b, 1, 0);
        b.connect(N.beds);
      } else this.out.connect(N.beds);
      const e = tr.el[0].map((v, i) => Math.max(v, tr.el[1][i] || 0)),
        n = e.length,
        th = (255 * (60 - 22)) / 60,
        hot = i => Math.max(e[i - 1] || 0, e[i], e[i + 1] || 0) >= th;
      this.seg = [];
      for (let i = Math.floor(this.m.a * 50), B = Math.min(n, Math.floor(this.m.b * 50)); i < B; ) {
        if (!hot(i)) {
          i++;
          continue;
        }
        let j = i;
        while (j < B && hot(j)) j++;
        if (j - i >= 5) this.seg.push([i / 50, j / 50]);
        i = j;
      }
      if (!this.seg.length) this.seg = [[this.m.a, this.m.b]];
      this.cur = null;
      this.last = 0;
      this.dist = 9;
      this.used = -1;
    }
    _go(t, fade) {
      this._cut(t, 0.06);
      let k;
      do k = Math.floor(Math.random() * this.seg.length);
      while (k === this.used && this.seg.length > 1);
      this.used = k;
      const [a, b] = this.seg[k],
        c = A.ctx(),
        s = A.hold(c.createBufferSource()),
        f = c.createGain(),
        from = b - a > 2.2 ? a + Math.floor(Math.random() * 2) * Math.random() * (b - a) * 0.4 : a;
      s.buffer = this.buf;
      s.playbackRate.value = 0.96 + Math.random() * 0.08;
      s.connect(f).connect(this.in);
      f.gain.setValueAtTime(0, t);
      f.gain.linearRampToValueAtTime(1, t + fade);
      s.start(t, Math.max(0, from - 0.03));
      this.cur = { s, f, t, from, b, r: s.playbackRate.value };
      this.dist = 0;
      const me = this.cur;
      s.onended = () => {
        if (this.cur === me) this.cur = null;
        f.disconnect();
      };
    }
    _cut(t, d) {
      const c = this.cur;
      if (!c) return;
      this.cur = null;
      c.f.gain.cancelScheduledValues(t);
      c.f.gain.setTargetAtTime(0, t, d / 3);
      try {
        c.s.stop(t + d * 2);
      } catch (e) {}
    }
    /* v: speed, d: distance moved, near: 0 ear canal to 1 rim, lobe: 0..1 towards the face, press: 0..1 */
    feed(v, d, near, lobe, press, fresh, amp = 1) {
      const t = A.ctx().currentTime + 0.003;
      this.dist += d;
      const idle = t - this.last > 0.17,
        p = this.cur ? this.cur.from + (t - this.cur.t) * this.cur.r : 0;
      if (!this.cur || fresh || (idle && this.dist > 0.015)) this._go(t, 0.014);
      else if (p > this.cur.b - 0.02 && this.dist > 0.075) this._go(t, 0.04);
      else if (p > this.m.b) this._go(t, 0.05);
      const e = (0.16 + 0.84 * (1 - Math.exp(-v / 0.95))) * lerp(1.16, 0.74, near) * lerp(0.72, 1.12, press) * amp;
      this.out.gain.cancelScheduledValues(t);
      this.out.gain.setTargetAtTime(e, t, 0.03);
      this.lo.gain.setTargetAtTime(lerp(5, -4, near) + press * 2, t, 0.06);
      this.hi.gain.setTargetAtTime(lerp(-2.5, 2, near) - lobe * 4, t, 0.06);
      this.lp.frequency.setTargetAtTime(lerp(18000, 5200, lobe), t, 0.06);
      this.last = t;
      this.tail = false;
    }
    tick(t) {
      if (!this.cur) return;
      if (t - this.last > 0.075 && !this.tail) {
        this.tail = true;
        this.out.gain.setTargetAtTime(0, t, 0.17);
      }
      if (t - this.last > 1.3) this._cut(t, 0.05);
    }
    drop() {
      this.cur = null;
      this.last = 0;
      this.dist = 9;
    }
  }
  const rigs = {},
    making = {},
    all = [],
    need = t =>
      t === 'finger_massage'
        ? { B: ['finger_massage-both'] }
        : t === 'blow'
          ? { L: ['blow-R', true], R: ['blow-R'] }
          : { L: [t + '-L'], R: [t + '-R'] };
  function rig(t) {
    if (rigs[t] || making[t] || !A.ctx()) return making[t];
    return (making[t] = Promise.all(Object.entries(need(t)).map(async ([k, [clip, sw]]) => [k, new Rub(await A.track(clip, { level: 0 }), sw)]))
      .then(l => {
        rigs[t] = Object.fromEntries(l);
        all.push(...l.map(x => x[1]));
      })
      .catch(e => console.error(e))
      .finally(() => delete making[t]));
  }

  /* ---------- Your hand ---------- */
  const lift = h => (h.touch ? 58 * ease((now - h.t0) / 0.28) : 0); // On touch screens the tool rises above the finger
  const sideAt = X => (X < cx ? 'L' : 'R');
  function touchAt(X, Y, tl) {
    const side = sideAt(X),
      [u, y] = local(ears[side], X, Y),
      d = reach(u, y);
    return {
      side,
      u,
      y,
      on: d < TOOLS[tl].r * 0.55,
      d,
      near: clamp(Math.hypot(u - HOLE[0], (y - HOLE[1]) * 0.85) / 128, 0, 1),
      lobe: cat.lobe(u, y),
    };
  }
  const onCat = (X, Y) => touchAt(X, Y, tool).d < 34 || !!cat.face(X, Y);
  function sound(h, d, fresh) {
    if (!A.isPlaying() || h.pin) return; // held down by a paw: nothing moves, nothing sounds
    const q = rigs[tool];
    if (!q) {
      rig(tool);
      return;
    }
    if (tool === 'blow' && !h.down) return;
    const c = touchAt(h.x, h.y, tool),
      face = !c.on ? cat.face(h.x, h.y) : null;
    if (!c.on && !face) return;
    if (face) {
      c.near = 0.8;
      c.lobe = 1;
    }
    const press = h.touch ? 0.55 : h.down ? 1 : 0.2,
      v = tool === 'blow' ? lerp(2.2, 0.5, c.near) : h.v,
      two = pair() || !!face;
    if (two && q.B) q.B.feed(v, d, c.near, c.lobe, press, fresh);
    else
      ['L', 'R'].forEach(k => {
        if (k === c.side || two) q[k].feed(v, d, c.near, c.lobe, press, fresh, face && !pair() ? face[k] : 1);
      });
    [c.side, two && (c.side === 'L' ? 'R' : 'L')].forEach(s => {
      if (!s) return;
      live[s] = mine[s] = now;
      seen[s] += 0.016;
      if (!face) warm(ears[s], c, h, d);
    });
  }
  function warm(E, c, h, d) {
    cat.tickle(E, c, h, d);
    E.heat = Math.min(1, E.heat + d * 0.06);
    E.hx = lerp(E.hx, c.u, 0.08);
    E.hy = lerp(E.hy, c.y, 0.08);
  }
  const where = e => {
    if (shifted()) return [e.clientX, e.clientY]; // the canvas itself is moved and scaled now, the page is not
    const b = cv.getBoundingClientRect();
    return [e.clientX - b.left, e.clientY - b.top];
  };
  const mkHand = (o, X, Y) =>
    Object.assign(
      {
        rx: X,
        ry: Y,
        x: X,
        y: Y,
        sx: X,
        sy: Y,
        v: 0,
        bx: 0,
        by: 0,
        bvx: 0,
        bvy: 0,
        a: 0,
        t0: now,
        at: performance.now(),
        down: false,
        show: 0,
        blow: 0,
      },
      o,
    );
  function grab(e) {
    let h = hands.get(e.pointerId);
    const [X, Y] = where(e);
    if (!h) {
      h = mkHand({ id: e.pointerId, touch: e.pointerType === 'touch' }, X, Y);
      hands.set(e.pointerId, h);
    }
    h.gone = false;
    return h;
  }
  function moved(h, X, Y) {
    const t = performance.now(),
      dt = clamp((t - h.at) / 1000, 0.004, 0.1),
      px = Math.hypot(X - h.rx, Y - h.ry),
      d = px / S / 300;
    h.rx = X;
    h.ry = Y;
    h.x = X;
    h.y = Y - lift(h);
    h.at = t;
    if (px < 0.4) return;
    h.v = lerp(h.v, d / dt, 0.4);
    sound(h, d);
    wake();
  }
  let rubbing = null; // Touch: a drag that starts on the cat rubs it, anywhere else scrolls
  cv.addEventListener(
    'touchstart',
    e => {
      if (!A.isPlaying() || !e.cancelable) return;
      const hit = [...e.changedTouches].some(t => onCat(...where(t)));
      if (hit || (hands.size && rubbing)) e.preventDefault();
    },
    { passive: false },
  );
  cv.addEventListener('contextmenu', e => e.preventDefault());
  cv.addEventListener('pointermove', e => {
    if (!A.isPlaying() || (e.pointerType === 'touch' && !hands.has(e.pointerId))) return;
    const h = grab(e),
      l = e.getCoalescedEvents ? e.getCoalescedEvents() : [],
      [X, Y] = where(l.length ? l[l.length - 1] : e);
    moved(h, X, Y);
  });
  cv.addEventListener('pointerdown', e => {
    if (e.button > 0 || !A.isPlaying()) return;
    const [X, Y] = where(e);
    if (e.pointerType === 'touch') {
      if (!onCat(X, Y)) return;
      hands.delete(e.pointerId);
      rubbing = e.pointerId;
    }
    const h = grab(e);
    try {
      cv.setPointerCapture(e.pointerId);
    } catch (x) {}
    h.down = true;
    h.v = Math.max(h.v, 1.1);
    sound(h, 0.1, true);
    wake();
  });
  cv.addEventListener('click', e => {
    if (A.isPlaying()) return;
    const [X, Y] = where(e);
    if (onCat(X, Y)) begin();
  });
  const up = e => {
    if (rubbing === e.pointerId && e.type !== 'pointermove') rubbing = null;
    const h = hands.get(e.pointerId);
    if (!h) return;
    h.down = false;
    if (h.touch || e.type !== 'pointerup') h.gone = true;
    wake();
  };
  ['pointerup', 'pointercancel', 'pointerleave'].forEach(n => cv.addEventListener(n, up));

  /* ---------- The command hand: moves only while there is sound ---------- */
  const MOVE = {
    swab: p => [90 + 15 * Math.cos(p), 186 + 20 * Math.sin(p)],
    brush: p => [84 + 16 * Math.sin(p * 0.5), 158 + 46 * Math.sin(p)],
    bonten: p => [84 + 14 * Math.cos(p * 0.7), 168 + 22 * Math.sin(p * 0.7)],
    metal_pick: p => [92 + 8 * Math.cos(p), 188 + 16 * Math.sin(p)],
    finger_massage: p => [82 + 19 * Math.cos(p * 0.8), 150 + 25 * Math.sin(p * 0.8)],
    blow: () => [118, 214],
  };
  let act = null,
    phase = 0;
  const auto = mkHand({ id: 'auto', auto: true, tool: 'swab', two: false, gone: true }, 0, 0);
  function perform(o) {
    if (o && (!hands.has('auto') || (auto.gone && auto.show < 0.05))) {
      const k = o.side === 'R' ? 1 : -1,
        [x, y] = flatPos(k, ...MOVE[o.tool](phase));
      auto.sx = x + k * 70 * S;
      auto.sy = y + 110 * S;
      auto.show = 0;
    }
    act = o;
    if (o) {
      auto.gone = false;
      auto.t0 = now;
      hands.set('auto', auto);
    } else auto.gone = true;
    wake();
  }
  function drive(dt) {
    if (!act) return;
    const lv = clamp(Math.max(...act.level()), 0, 1),
      on = lv > 0.16,
      wind = act.tool === 'blow',
      k = act.side === 'R' ? 1 : -1,
      sp = on ? 1.6 + lv * 5.4 : 0;
    auto.pace = lerp(auto.pace || 0, sp, 1 - Math.exp(-dt * 9));
    phase += auto.pace * dt;
    auto.tool = act.tool;
    auto.two = act.side === 'both';
    const [x, y] = flatPos(k, ...MOVE[act.tool](phase));
    auto.rx = auto.x = x;
    auto.ry = auto.y = y;
    auto.down = on;
    auto.v = auto.pace;
    auto.wind = wind ? lv : 0;
    if (on) {
      ['L', 'R'].forEach(s => {
        if (s !== act.side && act.side !== 'both') return;
        live[s] = now;
        const [u, w] = MOVE[act.tool](phase);
        if (!wind || lv > 0.4) warm(ears[s], { u, y: w, near: 0.3 }, auto, dt * 0.12);
      });
    }
    wake();
  }

  /* ---------- Tool tray ---------- */
  const mini = (c, f) => {
      const r = Math.min(3, devicePixelRatio || 1) * 1.2,
        w = 76,
        h = 76;
      c.width = w * r;
      c.height = h * r;
      const x = c.getContext('2d');
      x.scale(r, r);
      x.lineCap = x.lineJoin = 'round';
      f(x);
    },
    still = { bx: 0, by: 0, press: 0, t: 0, blow: 0 };
  $('.tools').innerHTML = Object.keys(TOOLS)
    .map(
      (k, i) =>
        `<button data-t="${k}" aria-pressed="${k === tool}" aria-keyshortcuts="${i + 1}"><canvas></canvas><span>${X.tools[k]}</span></button>`,
    )
    .join('');
  document.querySelectorAll('.tools button').forEach(b => {
    const k = b.dataset.t,
      z = { swab: 0.62, brush: 0.56, bonten: 0.58, metal_pick: 0.7, finger_massage: 0.4, blow: 0.38 }[k];
    mini(b.firstChild, x => {
      x.beginPath();
      x.rect(0, 0, 76, 76);
      x.clip();
      x.translate(k === 'finger_massage' ? 38 : 28, k === 'bonten' ? 23 : 9);
      x.rotate(k === 'finger_massage' || k === 'blow' ? -0.12 : -0.3);
      x.scale(z, z);
      TOOLS[k].draw(x, still);
    });
  });
  mini($('#both canvas'), x => {
    [-1, 1].forEach(k => {
      const dot = (P, f, st) => {
        x.beginPath();
        P.forEach((p, i) => {
          const X = 38 + k * (4 + p[0] * 0.21),
            Y = 6 + p[1] * 0.22;
          i ? x.lineTo(X, Y) : x.moveTo(X, Y);
        });
        x.closePath();
        x.fillStyle = f;
        x.fill();
        if (st) {
          x.lineWidth = 2.6;
          x.strokeStyle = EAR_INK;
          x.stroke();
        }
      };
      dot(EAR.out, '#85746f', 1);
      dot(EAR.well, '#dcbcb4');
    });
  });
  function pick(k) {
    tool = k;
    document.querySelectorAll('.tools button').forEach(x => x.setAttribute('aria-pressed', x.dataset.t === k));
    $('#both').setAttribute('aria-pressed', pair());
    rig(k);
    hint(k === 'blow' ? (touchy ? X.blowTouch : X.blowMouse) : k === 'finger_massage' ? X.fingers : '', 3600);
    wake();
  }
  $('.tools').onclick = e => {
    const b = e.target.closest('button');
    if (b) pick(b.dataset.t);
  };
  $('#both').onclick = () => {
    if (tool === 'finger_massage') {
      hint(X.fingers, 2400);
      return;
    }
    both = !both;
    $('#both').setAttribute('aria-pressed', both);
    wake();
  };
  addEventListener('keydown', e => {
    const k = Object.keys(TOOLS)[+e.key - 1];
    if (k && !e.metaKey && !e.ctrlKey && !e.altKey) pick(k);
  });

  let ht = 0,
    step = 0;
  const hint = (t, ms) => {
    const h = $('#hint');
    clearTimeout(ht);
    if (t) h.textContent = t;
    h.style.opacity = t ? 1 : 0;
    if (ms)
      ht = setTimeout(() => {
        h.style.opacity = 0;
      }, ms);
  };
  function coach() {
    if (step === 1 && seen.L + seen.R > 0.5) {
      step = 2;
      hint('', 0);
    }
    if (step === 2 && Math.max(seen.L, seen.R) > 3) {
      step = 3;
      if (Math.min(seen.L, seen.R) < 0.3) hint(X.other, 3200);
    }
    if (step === 3 && Math.min(seen.L, seen.R) > 1.2) {
      step = 4;
      hint(touchy ? X.twoFingers : X.press, 3600);
    }
  }

  async function begin() {
    await A.start();
    await rig(tool);
    if (step < 1) {
      step = 1;
      hint(touchy ? X.startTouch : X.startMouse, 9000);
    }
    wake();
    ['brush', 'bonten'].forEach(rig);
  }
  $('#go').onclick = begin;
  $('#go').textContent = X.go;
  A.on('playing', on => {
    body.classList.toggle('before', !on);
    if (on) hands.forEach((h, k) => k !== 'auto' && hands.delete(k));
  });
  A.on('stop', () => {
    all.forEach(r => r.drop());
    cat.stop();
    hands.forEach((h, k) => k !== 'auto' && hands.delete(k));
    perform(null);
    talk(null);
    cmd('');
    $('#go').textContent = step ? X.again : X.go;
    hint('');
    wake();
  });

  /* ---------- The small line under the cat: the engine command that matches this moment ---------- */
  let said = '',
    sent = '';
  const wide = s => [...s].reduce((n, c) => n + (c.charCodeAt(0) > 0x2e7f ? 1.67 : 1), 0);
  function label() {
    if (!said) return;
    const el = $('#lcd'),
      flat = box.view < 480 && pose.a < 0.5,
      lw = flat ? 250 : Math.min(620, (box.two && pose.a > 0.5 && pose.b < 0.5 ? Math.min(W, 1280) * 0.47 : W) - 24),
      rows = said.split('\n'),
      n = Math.max(30, ...rows.map(wide)),
      mid = cx + OFF * S;
    const x = flat ? 14 : clamp(mid - lw / 2, 12, Math.max(12, W - lw - 12)),
      y = flat ? box.hero - box.tray - 34 : oy + (TALL + (pose.a > 0.5 && !box.two ? -6 : 6)) * S;
    put(el, 'width', lw + 'px');
    put(el, 'text-align', flat ? 'left' : 'center');
    put(el, '--lcd', clamp((lw - 4) / n / 0.605, 7.5, rows.length > 1 ? 14 : 16) + 'px');
    put(el, 'transform', `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`);
  }
  function cmd(s) {
    sent = s || '';
  } // Command sent by story.js; your own hand takes over
  function lcd() {
    const l = now - mine.L < 0.35 && mine.L,
      r = now - mine.R < 0.35 && mine.R,
      quietly = now - Math.max(mine.L, mine.R) > 1.4,
      bed = (t, s) => `{"op":"bed","tool":"${t}","side":"${s}"}`,
      duo = w => `{"op":"bed","tool":"${tool}","who":"${w}"}`;
    let s = said;
    if (!A.isPlaying()) s = '';
    else if (cat.mood.pin && cat.mood.pin.held)
      s = '{"op":"stop"}'; // the cat says so itself
    else if (l && r) s = tool === 'finger_massage' ? bed(tool, 'both') : duo('main') + '\n' + duo('partner');
    else if (l) s = bed(tool, 'L');
    else if (r) s = bed(tool, 'R');
    else if (quietly) s = sent || (pose.a < 0.5 ? '{"op":"stop"}' : '');
    if (s !== said) {
      said = s;
      $('#lcd code').textContent = s;
      label();
    }
  }

  /* ---------- Speech bubble that follows the voice ---------- */
  let line = null;
  const DEG = { L: -1, C: 0, R: 1 };
  function talk(o) {
    line = o;
    const b = $('#say');
    if (o) {
      b.textContent = o.text;
      b.style.setProperty('--w', b.offsetWidth);
    }
    b.classList.toggle('on', !!o);
    wake();
  }
  function bubble() {
    if (!line) return;
    const t = line.clock();
    if (t > line.end) {
      talk(null);
      return;
    }
    const b = $('#say'),
      p = ease((t - line.start - 0.1) / Math.max(0.4, line.end - line.start - 0.3)),
      v = lerp(DEG[line.from], DEG[line.to], p),
      w = b.offsetWidth,
      ex = cx + v * (HALF + 92) * S,
      ey = oy + (v ? lerp(118, 46, Math.abs(v)) : 118) * S;
    const x = clamp(ex - w * (0.5 - v * 0.22), 8, W - w - 8);
    b.style.transform = `translate(${x}px,${Math.max(BAR - 6, ey - b.offsetHeight - 12)}px)`;
    b.style.setProperty('--tip', clamp(ex - x, 18, w - 18) + 'px');
    wake();
  }

  /* ---------- Drawing ---------- */
  function hold(h, x, y, k, a) {
    const tl = h.auto ? h.tool : tool,
      s = Math.max(S, h.auto ? 0.6 : 0.82) * (h.touch ? 1 : 0.96);
    g.save();
    g.globalAlpha = h.show;
    g.translate(x, y + (1 - h.show) * 26);
    g.rotate(a);
    g.scale(k * s, s);
    const c = Math.cos(-a),
      n = Math.sin(-a),
      bx = (h.bx * c - h.by * n) * k,
      by = h.bx * n + h.by * c;
    TOOLS[tl].draw(g, { bx, by, press: h.press || 0, t: now, blow: h.blow });
    g.restore();
  }
  let hot = 0,
    last = 0;
  const wake = () => {
    hot = performance.now() + 900;
  };
  function dent(E, key, c, dt, soft, tl) {
    let d = E.dents.find(q => q.key === key);
    if (!d) {
      if (!c) return;
      d = { key, x: c.u, y: c.y, ax: c.u, ay: c.y, dx: 0, dy: 0, vx: 0, vy: 0, p: 0, pv: 0, r: 50 };
      E.dents.push(d);
    }
    let tx = 0,
      ty = 0,
      tp = 0;
    if (c) {
      const k = 1 - Math.exp(-dt / (tl === 'finger_massage' ? 0.42 : 0.17));
      d.ax = lerp(d.ax, c.u, k);
      d.ay = lerp(d.ay, c.y, k);
      d.x = c.u;
      d.y = c.y;
      d.r = TOOLS[tl].r * 0.9 + 16;
      const q = tl === 'finger_massage' ? 1.1 : tl === 'bonten' ? 0.4 : 0.7,
        l = Math.hypot(c.u - d.ax, c.y - d.ay) || 1,
        m = Math.min(l * q, 34) / l;
      tx = (c.u - d.ax) * m * soft;
      ty = (c.y - d.ay) * m * soft;
      tp = c.press * (tl === 'bonten' ? 0.5 : 1);
    }
    const K = 300,
      Z = c ? 27 : 25;
    /* Well damped: a cat is not jelly */ d.vx += ((tx - d.dx) * K - d.vx * Z) * dt;
    d.vy += ((ty - d.dy) * K - d.vy * Z) * dt;
    d.pv += ((tp - d.p) * 340 - d.pv * 30) * dt;
    d.dx += d.vx * dt;
    d.dy += d.vy * dt;
    d.p += d.pv * dt;
    if (!c && Math.abs(d.dx) + Math.abs(d.dy) + Math.abs(d.p) * 10 + (Math.abs(d.vx) + Math.abs(d.vy)) * 0.05 < 0.25)
      E.dents.splice(E.dents.indexOf(d), 1);
  }
  function step1(dt) {
    drive(dt);
    const keys = { L: new Set(), R: new Set() };
    let any = 0;
    hands.forEach((h, id) => {
      const tl = h.auto ? h.tool : tool,
        two = isBoth(h);
      h.y = h.ry - lift(h);
      const held = h.pin && h.pin();
      if (held) [h.x, h.y] = held;
      const f = 1 - Math.exp(-dt * (h.auto ? 13 : 38)),
        ox = h.sx,
        oy2 = h.sy;
      h.sx = lerp(h.sx, h.x, f);
      h.sy = lerp(h.sy, h.y, f);
      const mx = (h.sx - ox) / dt / S,
        my = (h.sy - oy2) / dt / S;
      h.v *= Math.exp(-dt * 5);
      const wx = clamp(-mx * 0.045, -26, 26),
        wy = clamp(-my * 0.045, -26, 26);
      h.bvx += ((wx - h.bx) * 210 - h.bvx * 15) * dt;
      h.bvy += ((wy - h.by) * 210 - h.bvy * 15) * dt;
      h.bx += h.bvx * dt;
      h.by += h.bvy * dt;
      const lean = h.auto ? clamp((h.sx - cx) / (120 * S), -1, 1) * 0.42 : clamp((h.sx - cx) / (W * 0.5), -1, 1) * (h.touch ? 0.2 : 0.46);
      h.a = lerp(h.a, held ? held[2] : -lean + clamp(mx * 0.00016, -0.16, 0.16), 1 - Math.exp(-dt * (held ? 24 : 14)));
      h.show = clamp(h.show + (h.gone ? -dt / 0.22 : dt / (h.auto ? 0.3 : 0.12)), 0, 1);
      if (h.gone && h.show <= 0) {
        hands.delete(id);
        return;
      }
      const c = touchAt(h.sx, h.sy, tl),
        skin = !c.on && cat.face(h.sx, h.sy),
        on = (c.on || skin) && !h.gone && A.isPlaying();
      h.on = !!on;
      h.press = lerp(h.press || 0, on ? (h.auto ? (h.down ? 0.6 : 0.2) : h.down ? (h.touch ? 0.7 : 1) : 0.3) : 0, 1 - Math.exp(-dt * 20));
      const wind = tl === 'blow';
      h.blow = lerp(h.blow, wind && !h.gone && !h.pin ? (h.auto ? h.wind : h.down ? 1 : 0) : 0, 1 - Math.exp(-dt * 12));
      if (wind && h.down && !h.gone && !h.auto) sound(h, 0.004);
      any = 1;
      if (!on) return;
      c.press = wind ? h.blow * 0.5 : h.press;
      [c.side, two && (c.side === 'L' ? 'R' : 'L')].forEach(s => {
        if (!s) return;
        keys[s].add(id);
        dent(ears[s], id, c, dt, (wind ? 0.2 : 0.5 + h.press * 0.5) * (skin ? 0.8 : 1), tl);
        if (wind && !skin) ears[s].fl = Math.max(ears[s].fl, h.blow);
      });
    });
    let e = 0;
    for (const s of ['L', 'R']) {
      const E = ears[s];
      E.dents.slice().forEach(d => {
        if (!keys[s].has(d.key)) dent(E, d.key, null, dt, 1);
      });
      let to = 0;
      E.dents.forEach(d => {
        to += ((d.dy * (d.x - PU) - d.dx * (d.y - MID)) / 22000) * cat.pull(d);
      });
      E.thv += ((clamp(to * 1.1, -GIVE, GIVE) - E.th) * 190 - E.thv * (calm ? 20 : 22)) * dt;
      E.th += E.thv * dt;
      E.fl *= Math.exp(-dt * 6);
      E.heat *= Math.exp(-dt / 14);
      e += E.dents.length + (Math.abs(E.thv) > 0.01 ? 1 : 0) + (E.fl > 0.02 ? 1 : 0);
    }
    cat.step(dt);
    if (e || any) wake();
  }
  const ticks = [];
  /* Drawing the cat is the expensive part of a frame. On touch screens, while scrolling moves it, the last drawing is only moved
     and scaled, which costs next to nothing, and renewed now and then: rarely on a phone where drawing makes frames late */
  let at = [0, 0, 1], // the place [x, y, scale] of the last drawing
    clip = '',
    drawn = -1e9,
    skipped = 0,
    raf = 0,
    painted = false,
    cost = 16; // how long a frame with a drawing takes on this device
  const shifted = () => at[0] !== cx || at[1] !== oy || at[2] !== S;
  function paint(t, sliding) {
    at = sliding ? (P3[0][2] >= P3[2][2] ? P3[0] : P3[2]) : [cx, oy, S]; // large, so that it stays sharp while it grows
    drawn = t;
    skipped = 0;
    painted = true;
    const k = at[2] / S;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, cv.width, cv.height);
    g.setTransform(dpr * k, 0, 0, dpr * k, dpr * (at[0] - cx * k), dpr * (at[1] - oy * k));
    g.lineCap = g.lineJoin = 'round';
    cat.draw();
    if (night > 0.02) {
      g.save();
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.globalCompositeOperation = 'source-atop';
      g.fillStyle = `rgba(34,40,70,${night * 0.4})`;
      g.fillRect(0, 0, cv.width, cv.height);
      g.restore();
    }
    hands.forEach(h => {
      const k = (h.auto ? h.tool : tool) === 'finger_massage' && h.sx < cx ? -1 : 1; // thumbs point inwards on both sides
      hold(h, h.sx, h.sy, k, h.a);
      if (isBoth(h)) hold(h, 2 * cx - h.sx, h.sy, -k, -h.a);
    });
    cat.raised();
  }
  function frame(t) {
    requestAnimationFrame(frame);
    const gap = t - raf;
    if (painted) cost = lerp(cost, Math.min(gap, 120), 0.3);
    painted = false;
    raf = t;
    place(false, Math.min(0.034, gap / 1000));
    if (t > hot && t - last < (calm ? 110 : 31)) return;
    const dt = Math.min(0.034, (t - last) / 1000 || 0.016);
    last = t;
    now = t / 1000;
    ticks.forEach(f => f(dt, now));
    step1(dt);
    if (A.isPlaying()) {
      all.forEach(r => r.tick(A.now()));
      if (pose.a < 0.3) coach();
    }
    lcd();
    bubble();
    const sliding = touchy && !rubbing && t - movedAt < 120,
      rolling = sliding || (touchy && !rubbing && now - rolled < 0.15);
    // [milliseconds, frames] between two drawings; counting frames too keeps a slow phone from drawing every time
    const slow = cost > 23,
      [ms, n] = !rolling ? [0, 0] : hands.size ? (slow ? [60, 2] : [30, 1]) : sliding ? [slow ? 700 : 100, 5] : [slow ? 150 : 48, 2];
    if ((sliding ? S > at[2] * 1.12 : shifted()) || (t - drawn > ms && skipped >= n)) paint(t, sliding);
    else skipped++;
    const off = shifted(),
      q = S / at[2];
    put(cv, 'transform', off ? `translate(${(cx - at[0] * q).toFixed(2)}px,${(oy - at[1] * q).toFixed(2)}px) scale(${q.toFixed(4)})` : 'none');
    put(cv, 'clip-path', off || !clip ? 'none' : clip);
  }
  window.STAGE = {
    perform,
    talk,
    cmd,
    begin,
    rig,
    wake,
    ease,
    lerp,
    calm,
    touchy,
    box,
    roll,
    ticks,
    measure: () => place(true),
    get pose() {
      return pose;
    },
    get poses() {
      return P3;
    },
    get W() {
      return W;
    },
    get playing() {
      return A.isPlaying();
    },
    set quiet(v) {
      quiet = v;
    },
    set gaze(v) {
      gaze = v;
    },
    busy: () => now - Math.max(mine.L, mine.R) < 0.5,
  };
  window.earDebug = {
    rigs,
    hands,
    ears,
    cat,
    live,
    get paint() {
      return { at, cost, skipped, shifted: shifted() };
    },
    get act() {
      return act;
    },
    geo: () => ({ cx, oy, S, W, H, HALF, night, pose, box }),
  };
  place(true);
  requestAnimationFrame(frame);
})();
