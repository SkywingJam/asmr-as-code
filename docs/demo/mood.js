/* The cat's temper. It only decides how the cat reacts; the sound under your hand stays the same.
   - rubbing the root of an ear: it pushes its head into your hand
   - bonten on the tip of an ear: the ear flicks by reflex
   - blowing: airplane ears and narrowed eyes
   - the metal pick coming close: the head slowly moves away, the eyes stay on the pick
   - the same ear for too long: the tail swishes, a paw comes up as a warning, then hooks the tool and holds it
   All numbers are in the head's own units, see cat.js. */
window.CAT_MOOD = function (e, k) {
  'use strict';
  const { P, near, clamp, lerp, calm, twitch, HALF } = k;
  const ease = v => {
    v = clamp(v, 0, 1);
    return v * v * (3 - 2 * v);
  };
  const M = { nuzzle: 0, up: 0, shy: 0, x: 0, xv: 0, y: 0, yv: 0, squint: 0, huff: 0, pin: null, arm: 0 };
  const PATIENCE = { swab: 1, brush: 1, finger_massage: 0.8, bonten: 1.15, blow: 1.5, metal_pick: 1.7 };
  /* The paw never reaches for the ear. It goes round the shaft, hooks it from the outside and pulls it in, toes pointing inwards.
     Positions are for the right side, mirrored for the left; `elbow` is the x of the elbow, `turn` where the toes point */
  const TIMES = { lift: 0.24, ready: 0.5, press: 0.17, hold: 2, back: 0.42 },
    REST = { R: { x: 22, y: 454, turn: -1.3, elbow: 52 }, L: { x: 100, y: 453, turn: -1.5, elbow: 104 } }, // where cat.js draws the lying paws
    LOW = 396, // below this the paw is drawn as the lying one, on its way up or down
    READY = { x: 74, y: 338, turn: -1.72, elbow: 74 },
    ROUND = { x: 180, y: 320, turn: -2.2, elbow: 142 },
    HELD = { x: 141, y: 338, turn: -2.8, elbow: 154 },
    PULL = 0.24;
  const GRIP = 27; // from the middle of the paw to the shaft, so that the toes close over it
  const LENGTH = { swab: 226, brush: 230, bonten: 230, metal_pick: 226, finger_massage: 236, blow: 186 };
  const fuse = () => 10 + Math.random() * 4;
  const fresh = E => {
    E.nag = 0;
    E.fuse = fuse();
    E.flat = E.flat || 0;
    E.flick = 0;
  };
  const sides = () => [e.ears.L, e.ears.R];
  const spring = (p, v, to, dt) => {
    M[v] += ((to - M[p]) * 75 - M[v] * 17.5) * dt;
    M[p] += M[v] * dt;
  };

  /* Where the tool is, measured against the head at rest, so that the reaction cannot chase itself */
  function look(h) {
    const x = (h.sx - e.cx) / e.S,
      y = (h.sy - e.oy) / e.V,
      s = x < 0 ? -1 : 1,
      u = x * s - HALF,
      below = y - (174 + (u + 4) * 0.446); // distance below the line where the ear meets the head
    return {
      x,
      y,
      s,
      E: s < 0 ? e.ears.L : e.ears.R,
      root: u > -25 && u < 150 && below > -14 && below < 38,
      tip: y < 122,
      far: Math.hypot(x - s * 116, y - 160),
    };
  }

  function step(dt, h, act, doze) {
    const t = e.now,
      z = h && look(h),
      tool = h && (h.auto ? h.tool : e.tool),
      two = e.pair(),
      yours = h && !h.auto,
      rub = h && h.on && act && !h.pin;
    sides().forEach(E => E.fuse || fresh(E));

    /* 1. Ear root: push into the hand, with a slow kneading rhythm */
    const likes = rub && z.root && tool !== 'blow' && tool !== 'metal_pick';
    M.nuzzle = near(M.nuzzle, likes && !two ? z.s : 0, dt, likes ? 3.4 : 2.2);
    M.up = near(M.up, likes && two ? 1 : 0, dt, likes ? 3.4 : 2.2);
    if (likes) P.joy = clamp(P.joy + dt / 3, 0, 1);

    /* 2. Bonten on the tip: reflex flicks, one or two at a time */
    if (rub && tool === 'bonten' && z.tip && !calm)
      (two ? sides() : [z.E]).forEach(E => {
        if (t < E.flick) return;
        E.kick = 42;
        twitch(E, Math.random() < 0.4 ? 2 : 1);
        E.flick = t + 0.5 + Math.random() * 0.8;
      });

    /* 3. Blowing: both ears go flat, the near one more */
    const wind = h && tool === 'blow' && h.blow > 0.25 && z.far < 210 && !h.pin;
    M.squint = near(M.squint, wind ? 1 : 0, dt, wind ? 13 : 3);

    /* 4. Metal pick: lean away slowly */
    const close = h && yours && tool === 'metal_pick' && !h.gone && !doze && !h.pin ? clamp(1.25 - (z.far - 40) / 160, 0, 1) : 0,
      away = close && !two ? -z.s * close : 0;
    M.shy = near(M.shy, away, dt, Math.abs(away) > Math.abs(M.shy) ? 1.1 : 1.9);

    sides().forEach(E => {
      const mine = z && (two || z.E === E),
        to = wind ? (mine ? 0.8 : 0.58) : Math.max(close * (mine ? 0.32 : 0.12), M.pin ? 0.3 : 0, mine ? M.huff * 0.22 : 0);
      E.flat = near(E.flat, to, dt, to > E.flat ? 12 : 3);
      /* 5. Patience, per ear */
      if (rub && yours && mine) E.nag += dt * PATIENCE[tool] * (likes ? 0.3 : 1) * (two ? 0.6 : 1);
      else E.nag = Math.max(0, E.nag - dt * (rub ? 0.7 : 0.4));
    });
    M.huff = near(M.huff, clamp((Math.max(...sides().map(E => E.nag / E.fuse)) - 0.5) / 0.5, 0, 1), dt, 4);
    if (!M.pin && rub && yours && !two && !doze && z.E.nag > z.E.fuse) grab(h, z);
    if (M.pin) paw(dt);

    const beat = calm ? 0 : Math.sin(t * 4.4) * 3.5;
    const lean = M.pin ? -M.pin.s * M.arm : 0;
    spring('x', 'xv', calm ? 0 : M.nuzzle * (15 + beat) + (Math.abs(M.shy) > Math.abs(lean) ? M.shy : lean) * 25, dt);
    spring('y', 'yv', calm ? 0 : -Math.abs(M.nuzzle) * 4 - M.up * (7 + beat) + Math.abs(M.shy) * 5 + M.arm * 10, dt);
    if (Math.abs(M.xv) + Math.abs(M.yv) > 0.6 || M.squint > 0.02 || M.pin || M.huff > 0.02) e.wake();
    return { calmly: !wind && !close && !M.pin }; // whether this kind of touch makes it happier
  }

  /* ---------- The paw ---------- */
  const rest = s => (s > 0 ? REST.R : REST.L);
  function grab(h, z) {
    M.pin = { h, s: z.s, tool: e.tool, phase: 'lift', t: 0, from: rest(z.s), at: rest(z.s), held: false };
  }
  function go(phase) {
    const p = M.pin;
    Object.assign(p, { phase, t: 0, from: p.at, held: phase === 'hold' });
  }
  function paw(dt) {
    const p = M.pin,
      h = p.h,
      z = look(h);
    p.t += dt;
    if (p.phase === 'lift' || p.phase === 'ready') {
      // still a warning: take the tool away and it puts the paw down again
      if (h.gone || z.s !== p.s || z.far > 200 || e.tool !== p.tool) {
        sides().forEach(E => (E.nag *= 0.5));
        go('back');
      } else if (p.t > TIMES[p.phase]) go(p.phase === 'lift' ? 'ready' : 'press');
    } else if (p.phase === 'press' && p.t > TIMES.press) {
      go('hold');
      p.pull = [h.rx, h.ry];
      h.pin = () => shaft(p);
      P.joy = Math.min(P.joy, 0.12);
    } else if (p.phase === 'hold' && (p.t > TIMES.hold || h.gone)) {
      release(h);
      sides().forEach(fresh);
      go('back');
    } else if (p.phase === 'back' && p.t > TIMES.back) {
      M.pin = null;
      M.arm = 0;
      return;
    }
    const to = { lift: READY, ready: READY, press: ROUND, hold: HELD, back: rest(p.s) }[p.phase],
      v = p.phase === 'ready' ? 1 : ease(p.t / (p.phase === 'hold' ? PULL : TIMES[p.phase])),
      give = p.phase === 'hold' ? tug(p) : [0, 0],
      mix = k => lerp(p.from[k], to[k], v);
    p.at = { x: mix('x') + give[0] * p.s, y: mix('y') + give[1], turn: mix('turn'), elbow: mix('elbow') };
    M.arm = near(M.arm, p.phase === 'back' ? 0 : p.phase === 'lift' || p.phase === 'ready' ? 0.75 : 1, dt, 13);
  }
  /* It gives a little when you pull, but does not let go */
  function tug(p) {
    const dx = (p.h.rx - p.pull[0]) / e.S,
      dy = (p.h.ry - p.pull[1]) / e.V,
      l = Math.hypot(dx, dy) + 0.01,
      k = 8 / (l + 30);
    return [dx * k, dy * k];
  }
  /* Where the caught tool lies: its shaft under the toes, its tip leaning out, away from the ear. Returns screen x, y and the angle */
  function shaft(p) {
    const size = (Math.max(e.S, 0.82) * (p.h.touch ? 1 : 0.96)) / e.S, // tools keep a minimum size on small screens
      along = Math.min(138, 0.62 * LENGTH[p.tool] * size),
      lean = 0.36 * ease(p.t / PULL),
      x = p.at.x + GRIP * Math.cos(p.at.turn) + Math.sin(lean) * along,
      y = p.at.y + GRIP * Math.sin(p.at.turn) - Math.cos(lean) * along;
    return [e.cx + p.s * x * e.S, e.oy + y * e.V, p.s * lean];
  }
  function release(h) {
    if (!h.pin) return;
    h.pin = null;
    h.x = h.rx;
    h.y = h.ry;
  }
  function reset() {
    if (M.pin) release(M.pin.h);
    M.pin = null;
    M.arm = 0;
    sides().forEach(fresh);
  }

  /* A short, thick foreleg. It leaves the chest fur, sinks to an elbow on the outer side and bends up from there. Both edges fade into the
     fur, so no elbow shows. Everything is returned for the right side */
  /* How far the lying paw is off the ground while it leaves or lands: x, y and 0..1; null when it is up or not in use */
  function low(s) {
    const p = M.pin,
      r = rest(s);
    return p && p.s === s && p.at.y > LOW ? [(p.at.x - r.x) * s, p.at.y - r.y, (r.y - p.at.y) / (r.y - LOW)] : null;
  }
  function leg() {
    const p = M.pin;
    if (!p || p.at.y > LOW) return null;
    const { x, y, turn } = p.at,
      elbow = [p.at.elbow, 414],
      l = Math.hypot(x - elbow[0], y - elbow[1]) || 1,
      d = [(x - elbow[0]) / l, (y - elbow[1]) / l],
      n = [d[1], -d[0]],
      off = (a, b) => [x + d[0] * a + n[0] * b, y + d[1] * a + n[1] * b],
      inner = off(-19, 32),
      outer = off(-15, -33.5);
    return {
      s: p.s,
      x,
      y,
      turn,
      base: [elbow[0] - 34, 424],
      inner: [inner, [inner[0] - 1, inner[1] + 34], [elbow[0] - 36, 404], [elbow[0] - 72, 403]],
      outer: [outer, [outer[0] + 5, outer[1] + 40], [elbow[0] + 30, 438], [elbow[0] - 34, 437]],
      open: [Math.atan2(inner[1] - y, inner[0] - x) - turn, Math.atan2(outer[1] - y, outer[0] - x) - turn],
    };
  }

  return Object.assign(M, { step, leg, low, reset });
};
