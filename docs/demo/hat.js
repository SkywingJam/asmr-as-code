/* A small Santa hat for the cat. It puts it on by itself from 24 to 26 December, by the visitor's own calendar, and takes it off again.
   ?theme=christmas shows it on any day, ?theme=none hides it. The hat sits between the ears and is drawn behind them, so they stay clear.
   The hat itself is stiff and moves with the scalp; only the folded tip and its pompom lag a little, on a well damped spring */
const HAT_ON = (() => {
  const asked = (location.search.match(/[?&]theme=(\w+)/) || [])[1],
    day = new Date();
  return asked ? asked === 'christmas' : day.getMonth() === 11 && day.getDate() >= 24 && day.getDate() <= 26;
})();
window.CAT_HAT =
  HAT_ON &&
  function (e, { P, H, path, pen, fill, grad, clamp, lerp, calm, LINE }) {
    const { g } = e,
      RIM = '#8d4449',
      SEAT = [-1, 148], // where the middle of the brim sits on the head
      TILT = 0.15,
      PIVOT = [6, -78],
      TAU = Math.PI * 2;
    /* Units of the head, origin in the middle of the brim. The third value says how much a point swings with the tip */
    const side = (d, from, to) => path(d).map((p, i, a) => [p[0], p[1], lerp(from, to, i / (a.length - 1))]);
    const cone = [
      ...side('-49,2 C -48,-34 -32,-82 0,-90', 0, 0.12),
      ...side('0,-90 C 22,-95 44,-84 51,-60', 0.12, 1),
      ...side('38,-52 C 36,-62 29,-67 20,-63', 1, 0.3),
      ...side('20,-63 C 36,-45 47,-22 49,2', 0.3, 0),
    ];
    const shade = side('20,-63 C 12,-58 3,-59 -5,-65', 0.3, 0.12),
      fold = side('26,-54 C 19,-47 11,-45 4,-47', 0.2, 0.05),
      gleam = side('-33,-24 C -30,-46 -20,-66 -7,-75', 0, 0.08);
    /* A woolly outline: n soft bumps along a closed curve f(0..1) → [x, y, nx, ny] */
    const wool = (f, n, amp) => {
      const o = [];
      for (let i = 0; i < n * 9; i++) {
        const t = i / (n * 9),
          [x, y, nx, ny] = f(t),
          b = Math.abs(Math.sin(t * n * Math.PI)) ** 0.7 * amp * (1 + 0.22 * Math.sin(Math.floor(t * n) * 2.4));
        o.push([x + nx * b, y + ny * b]);
      }
      return o;
    };
    /* The brim: a band with round ends that follows the curve of the head */
    const BW = 52,
      BH = 10.5,
      sag = x => (x * x) / 390,
      ends = Math.PI * BH,
      all = 4 * BW + 2 * ends;
    const band = wool(
      t => {
        let d = t * all;
        if (d < 2 * BW) return [d - BW, sag(d - BW) - BH, 0, -1];
        d -= 2 * BW;
        if (d < ends) {
          const a = -Math.PI / 2 + d / BH;
          return [BW + Math.cos(a) * BH, sag(BW) + Math.sin(a) * BH, Math.cos(a), Math.sin(a)];
        }
        d -= ends;
        if (d < 2 * BW) return [BW - d, sag(BW - d) + BH, 0, 1];
        const a = Math.PI / 2 + (d - 2 * BW) / BH;
        return [-BW + Math.cos(a) * BH, sag(BW) + Math.sin(a) * BH, Math.cos(a), Math.sin(a)];
      },
      15,
      5.2,
    );
    const POM = [46, -48],
      pom = wool(t => [Math.cos(t * TAU) * 14, Math.sin(t * TAU) * 14, Math.cos(t * TAU), Math.sin(t * TAU)], 11, 3);
    const curls = [-42, -21, 1, 22, 42].map((x, i) => [x, sag(x) + (i % 2 ? 4 : -3), i % 2 ? 1 : -1]);

    let a = 0,
      v = 0;
    function step(dt) {
      if (calm) return;
      const { L, R } = e.ears,
        push = P.yv * 15 + P.tv * 90,
        pull = -push * 0.015 - P.tip * 0.7 + (R.fk - L.fk) * 1.5 + (L.fl - R.fl) * 0.08, // turning, tilting, ear flicks, wind
        to = 0.22 * Math.tanh(pull / 0.22);
      v += ((to - a) * 120 - v * 17) * dt;
      a += v * dt;
      if (Math.abs(v) > 0.06) e.wake();
    }
    function draw() {
      // a stiff frame from three points of the scalp
      const l = H(SEAT[0] - 40, SEAT[1] + 3, 2),
        r = H(SEAT[0] + 40, SEAT[1] + 3, 2),
        m = H(SEAT[0], SEAT[1], 2),
        o = [(l[0] + r[0]) * 0.25 + m[0] * 0.5, (l[1] + r[1]) * 0.25 + m[1] * 0.5],
        turn = TILT + P.tip + clamp((Math.atan2(r[1] - l[1], r[0] - l[0]) - P.tip) * 0.6, -0.16, 0.16),
        c = Math.cos(turn) * e.S,
        n = Math.sin(turn) * e.S,
        put = (x, y) => [o[0] + x * c - y * n, o[1] + x * n + y * c],
        at = p => {
          const q = a * (p[2] || 0),
            x = p[0] - PIVOT[0],
            y = p[1] - PIVOT[1];
          return put(PIVOT[0] + x * Math.cos(q) - y * Math.sin(q), PIVOT[1] + x * Math.sin(q) + y * Math.cos(q));
        },
        line = (P2, f = at) => {
          g.beginPath();
          P2.forEach((p, i) => g[i ? 'lineTo' : 'moveTo'](...f(p)));
        };
      // soft shadow on the forehead
      g.globalAlpha = 0.05;
      [15, 10, 5].forEach(w => {
        line([-46, -30, -15, 0, 15, 30, 46].map(x => [x, sag(x) + 10]));
        pen(w * 2, '#41394a');
      });
      g.globalAlpha = 1;
      line(cone);
      g.closePath();
      fill(grad(put(-34, -52), put(48, -18), [0, '#dc6a67'], [0.45, '#cb5557'], [1, '#ae4249']));
      g.save();
      g.clip();
      line(gleam);
      g.globalAlpha = 0.07;
      [22, 17, 12, 7].forEach(w => pen(w, '#ffe3da'));
      g.globalAlpha = 0.1;
      line([-46, -20, 0, 20, 46].map(x => [x, sag(x) - 12]));
      [20, 12].forEach(w => pen(w, '#5d1f2b'));
      g.globalAlpha = 1;
      g.restore();
      line(cone);
      pen(2.6, RIM);
      line(shade);
      pen(2.3, RIM);
      line(fold);
      pen(1.9, '#8d444980');
      const ball = at([...POM, 1]);
      line(pom, p => [ball[0] + p[0] * e.S, ball[1] + p[1] * e.S]);
      g.closePath();
      fill(grad([ball[0] - 6 * e.S, ball[1] - 12 * e.S], [ball[0] + 5 * e.S, ball[1] + 14 * e.S], [0, '#ffffff'], [0.55, '#fbfafa'], [1, '#e1dfe7']));
      pen(2.4, LINE);
      [
        [-7.5, -3, -4, -8, 1, -6.5],
        [2.5, -2, 6, -3, 7.5, 1],
        [-6, 4, -3, 7.5, 1.5, 6],
      ].forEach(q => {
        g.beginPath();
        g.moveTo(ball[0] + q[0] * e.S, ball[1] + q[1] * e.S);
        g.quadraticCurveTo(ball[0] + q[2] * e.S, ball[1] + q[3] * e.S, ball[0] + q[4] * e.S, ball[1] + q[5] * e.S);
        pen(1.7, '#c9c0c4');
      });
      line(band, p => put(p[0], p[1]));
      g.closePath();
      fill(grad(put(0, -12), put(0, 15), [0, '#ffffff'], [0.55, '#fbfafa'], [1, '#e1dfe7']));
      pen(2.5, LINE);
      curls.forEach(([x, y, k]) => {
        g.beginPath();
        g.moveTo(...put(x - 4.5, y));
        g.quadraticCurveTo(...put(x, y + 4.5 * k), ...put(x + 4.5, y));
        pen(1.7, '#c9c0c4');
      });
    }
    return { step, draw, swing: () => a };
  };
