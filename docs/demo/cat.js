/* The ragdoll cat. The head is one deformable skin: lines are written facing front, then all go through warp().
   A moving ear drags the scalp, mask and brows with it; whiskers and fur lag on springs; features shift by depth when it turns. */
window.EAR_KIT = function (e) {
  const { g, path, clamp, lerp, calm, TAU } = e,
    A = ASMR,
    HALF = 42,
    PU = 66,
    MID = 208,
    NECK = 350;
  const sm = v => {
      v = clamp(v, 0, 1);
      return v * v * (3 - 2 * v);
    },
    LINE = '#a3989a',
    DARK = '#5f514e',
    INK = '#43373b',
    near = (a, b, dt, k) => lerp(a, b, 1 - Math.exp(-dt * k));
  const EAR = {
    out: path('-4,174 C 16,138 50,90 90,54 C 100,46 113,48 117,60 C 131,104 139,166 135,236 C 104,236 28,216 -4,174'),
    rim: path('-4,174 C 16,138 50,90 90,54 C 100,46 113,48 117,60 C 131,104 139,166 135,236'),
    well: path('23,175 C 40,144 64,110 92,82 C 98,77 104,79 106,86 C 116,124 121,174 117,223 C 86,217 43,201 23,175'),
    deep: path('58,206 C 62,172 82,152 97,154 C 112,158 119,192 115,225 C 94,221 72,214 58,206'),
    pocket: path('136,188 C 127,190 123,199 126,210'),
    edge: path('20,160 C 40,126 62,98 86,76'),
  };

  /* ---------- Pose: everything is on springs ---------- */
  const P = {
    yaw: 0,
    yv: 0,
    pit: 0,
    pv: 0,
    tip: 0,
    tv: 0,
    sx: 0,
    svx: 0,
    sy: 0,
    svy: 0,
    breath: 0,
    joy: 0,
    smile: false,
    purr: 0,
    lid: 1,
    blink: 2,
    look: [0, 0],
    wide: 0,
    wL: 0,
    wLv: 0,
    wR: 0,
    wRv: 0,
  };
  const twitch = (E, n) => {
    if (calm || E.tw.length) return;
    for (let i = 0; i < n; i++) E.tw.push(e.now + i * 0.17);
    E.itch = 0;
    E.bear = 0.7 + Math.random() * 1.5;
    e.wake();
  };
  const mood = CAT_MOOD(e, { P, near, clamp, lerp, calm, twitch, HALF });
  const ear01 = (u, y) => sm((216 - y + (u - PU) * 0.3) / 74); // 1 on the ear, 0 on the face
  function warp(x, y, z0 = 0) {
    let dx = 0,
      dy = 0;
    const E2 = e.ears;
    for (const E of [E2.L, E2.R]) {
      const u = x * E.k - HALF;
      if (u < -170) continue;
      const top = ear01(u, y);
      const w = sm((306 - y + (u - PU) * 0.2) / 215) * sm((u + 104) / 124); // Ear rotation fades into the scalp instead of stopping at the root
      if (w > 0.003 && (E.th || E.fk || E.flat)) {
        const flat = E.flat || 0,
          a = E.th * w + E.fk * w * w * lerp(0.55, 1, top) + flat * 0.92 * w * w,
          c = Math.cos(a) - 1,
          s = Math.sin(a),
          px = u - PU,
          py = y - MID;
        dx += E.k * (px * c - py * s);
        dy += px * s + py * c;
        if (flat) {
          // airplane ears: turned outwards and foreshortened
          const far = flat * w * w * 0.24;
          dx -= E.k * (px * (c + 1) - py * s) * far;
          dy -= (px * s + py * (c + 1)) * far;
        }
      }
      const give = lerp(0.3, 0.82, top);
      for (const d of E.dents) {
        const ex = u - d.x,
          ey = y - d.y,
          r = d.r * lerp(1.25, 1, top),
          q = ex * ex + ey * ey,
          f = Math.exp(-q / (2 * r * r)) * give;
        if (f < 0.004) continue;
        const l = Math.sqrt(q) + 0.01,
          p = d.p * 11 * (l / r) * 1.6 * f * lerp(0.5, 1, top);
        dx += E.k * (d.dx * f + (ex / l) * p);
        dy += d.dy * f + (ey / l) * p;
      }
      if (E.fl > 0.01 && u > -30) {
        const f = E.fl * top * clamp((230 - y) / 170, 0, 1);
        dx += Math.sin(e.now * 74 + y * 0.06) * 3 * f;
        dy += Math.sin(e.now * 61 + u * 0.05) * 1.8 * f;
      }
    }
    const q = 1 - (x / 205) ** 2 - ((y - 266) / 170) ** 2,
      z = sm(q * 1.15),
      up = sm((214 - y) / 120);
    dx += P.yaw * (15 * z + z0 - 5 * up) - Math.abs(x) * P.yaw * 0.055 * up;
    dy += P.pit * (9 * z + z0 * 0.6 - 3 * up);
    return [x + dx, y + dy];
  }
  const toScreen = (x, y) => {
    const c = Math.cos(P.tip),
      n = Math.sin(P.tip),
      q = y - NECK,
      b = P.breath * 1.5;
    return [e.cx + (x * c - q * n + mood.x) * e.S, e.oy + (NECK + x * n + q * c - b + mood.y) * e.V];
  };
  const unput = (X, Y) => {
    const x = (X - e.cx) / e.S - mood.x,
      q = (Y - e.oy) / e.V - NECK - mood.y,
      c = Math.cos(P.tip),
      n = Math.sin(P.tip);
    return [x * c + q * n, NECK - x * n + q * c];
  };
  const H = (x, y, z, t) => {
    const p = warp(x, y, z);
    return t ? toScreen(p[0] + P.sx * t, p[1] + P.sy * t) : toScreen(p[0], p[1]);
  }; // t: how loose the fur tip is
  const at = (E, u, y) => H(E.k * (HALF + u), y),
    local = (E, X, Y) => {
      const [x, y] = unput(X, Y);
      return [x * E.k - HALF, y];
    };
  /* Local frame at (x, y) that follows the skin, for the eyes and nose */
  function on(x, y, z, f) {
    const h = 14,
      o = H(x, y, z),
      a = H(x + h, y, z),
      a2 = H(x - h, y, z),
      b = H(x, y + h, z),
      b2 = H(x, y - h, z);
    g.save();
    g.transform((a[0] - a2[0]) / h / 2, (a[1] - a2[1]) / h / 2, (b[0] - b2[0]) / h / 2, (b[1] - b2[1]) / h / 2, o[0], o[1]);
    f();
    g.restore();
  }

  /* ---------- Fur edges ---------- */
  function fluff(f, n, amp, over = 0.98) {
    // Right half, top to bottom: [x, y, looseness]
    const o = [];
    for (let i = 0; i < n; i++) {
      const a = f(i / n),
        b = f((i + 1) / n),
        dx = b[0] - a[0],
        dy = b[1] - a[1],
        l = Math.hypot(dx, dy) || 1,
        k = amp((i + 0.5) / n) * (1 + Math.sin(i * 5.7) * 0.16),
        nx = dy / l,
        ny = -dx / l,
        p = (u, v) => {
          const o2 = f(Math.min(1, (i + u) / n));
          return [o2[0] + nx * k * v, o2[1] + ny * k * v];
        },
        end = i === n - 1 && over < 0.98;
      const c1 = p(0.5, 1.02),
        t = end ? p(1, 0.8) : p(1.1, 0.86),
        c2 = p(1, 0.34),
        m = end ? t : b;
      for (let j = 0; j < 6; j++) {
        const s = j / 6,
          r = 1 - s;
        o.push([r * r * a[0] + 2 * r * s * c1[0] + s * s * t[0], r * r * a[1] + 2 * r * s * c1[1] + s * s * t[1], (s * k) / 15, i / n]);
      }
      if (!end)
        for (let j = 0; j < 4; j++) {
          const s = j / 4,
            r = 1 - s;
          o.push([r * r * t[0] + 2 * r * s * c2[0] + s * s * m[0], r * r * t[1] + 2 * r * s * c2[1] + s * s * m[1], (r * k) / 15, (i + 0.9) / n]);
        }
      else o.push([t[0], t[1], k / 15, 1]);
    }
    return o;
  }
  const both = R =>
    R.concat(
      R.slice(0, -1)
        .reverse()
        .map(p => [-p[0], p[1], p[2], p[3]]),
    );
  const headR = fluff(
      t => {
        const a = t * Math.PI;
        return [168 * Math.sin(a) * (1 + 0.05 * Math.sin(a * 1.5)), 264 - 120 * Math.cos(a)];
      },
      13,
      t => (t < 0.38 ? 0 : 15),
    )
      .filter(p => p[3] < 8 / 13 - 0.001)
      .concat(
        // Below the cheeks: a few big tufts that meet in a point
        path(
          '159,307 C 165,324 161,342 146,353 C 146,346 143,340 137,336 C 136,357 127,375 109,383 C 111,375 110,368 106,362 C 98,381 82,394 62,401 C 66,395 70,389 71,383 C 52,396 24,403 0,420',
        ).map((q, i, a) => [q[0], q[1], 0.4 * Math.sin((i / a.length) * Math.PI), 0.62 + (0.38 * i) / a.length]),
      ),
    head = both(headR);
  /* Body: chest to the front, back rounding to the right, two front paws, fur in big tufts. Coordinates are sketch pixels converted by M(); the right side is narrowed to fit phones */
  const M = p => {
      let x = (p[0] - 784) / 1.867,
        y = 250 + (p[1] - 431) / 1.867;
      if (x > 120) x = 120 + (x - 120) * 0.87;
      return [x, y - 10 * clamp((y - 310) / 100, 0, 1)];
    },
    ref = d => path(d).map(M);
  const trunk = ref(
    '620,480 C 540,486 436,500 410,570 C 402,590 399,602 400,613 C 411,606 422,602 433,598 C 404,632 392,680 415,721 C 424,706 434,696 446,688 C 434,712 434,740 440,762 C 440,800 462,846 514,853 C 700,856 1000,858 1120,852 C 1190,846 1222,790 1224,726 C 1224,700 1218,676 1210,652 C 1216,664 1226,672 1237,677 C 1244,640 1222,590 1186,562 C 1150,534 1110,524 1060,520',
  );
  const chest = ref(
      '380,470 C 600,470 800,470 1000,470 C 1000,540 1000,600 1003,660 C 1014,700 1010,740 985,776 C 962,800 930,810 905,812 C 905,830 905,850 905,880 C 700,880 500,880 380,880 C 380,740 380,600 380,470',
    ),
    side = ref('1003,650 C 1014,696 1010,740 985,776 C 962,800 930,810 905,812');
  const hip = ref(
      '420,735 C 440,768 466,784 487,788 C 482,768 484,750 492,735 C 506,764 540,782 570,792 C 570,820 570,850 570,880 C 520,880 460,880 410,880 C 410,830 410,780 420,735',
    ),
    lock = ref('437,742 C 446,770 468,784 487,788 C 482,768 484,750 492,735 C 502,756 516,770 534,779');
  const locks = [
    [605, 747, 610, 770, 634, 787],
    [695, 790, 693, 815, 689, 838],
    [695, 790, 706, 820, 728, 843],
    [883, 765, 881, 782, 867, 792],
    [972, 738, 971, 762, 984, 780],
  ].map(q => [M([q[0], q[1]]), M([q[2], q[3]]), M([q[4], q[5]])]);
  const paw = [-1, 1].map(k =>
      ref(
        k < 0
          ? '507,834 C 507,800 548,783 598,783 C 648,784 688,806 689,838 C 690,866 650,873 598,873 C 546,872 507,866 507,834'
          : '741,843 C 738,812 778,788 826,788 C 872,788 908,804 908,836 C 908,866 872,874 826,874 C 780,875 744,872 741,843',
      ),
    ),
    toes = [
      [
        [577, 834, 573, 852, 578, 867],
        [628, 834, 634, 852, 629, 867],
      ],
      [
        [797, 836, 793, 853, 797, 868],
        [844, 836, 850, 853, 845, 867],
      ],
    ].map(a => a.map(q => [M([q[0], q[1]]), M([q[2], q[3]]), M([q[4], q[5]])]));
  const brush = path(
    '1226,682 C 1252,716 1262,764 1243,812 C 1241,804 1238,800 1236,798 C 1232,832 1208,862 1176,877 C 1180,870 1182,866 1182,860 C 1146,888 1100,902 1048,899 C 1056,894 1060,890 1064,884 C 1028,896 986,894 955,886 C 960,884 964,881 967,877 C 930,878 898,866 898,843 C 900,812 950,796 1032,806 C 1012,800 996,794 985,786 C 1030,774 1080,780 1122,774 C 1104,772 1088,768 1076,759 C 1120,764 1170,756 1189,721 C 1192,730 1196,738 1198,746 C 1216,730 1228,708 1226,682',
  ).map(p => M(p).concat(clamp((1215 - p[0]) / 317, 0, 1))); // third value: distance from the tail root
  const jaw = headR.filter(p => p[3] >= 0.42),
    top = headR.filter(p => p[3] < 0.1),
    crown = top
      .slice(1)
      .reverse()
      .map(p => [-p[0], p[1], p[2]])
      .concat(top);
  const mask = path(
    '6,138 C 10,172 22,200 32,232 C 38,254 44,270 58,284 C 64,292 74,294 80,291 C 84,303 98,308 107,302 C 114,311 128,311 135,302 C 146,303 156,296 160,284 C 170,280 176,270 178,258 C 190,240 200,220 204,200 C 190,160 172,136 150,120 C 100,110 40,112 6,138',
  );
  const hair = (u, y, a, l, w, bend) => {
    a *= Math.PI / 180;
    const c = Math.cos(a),
      n = Math.sin(a),
      q = (d, o) => [u + c * d - n * o, y + n * d + c * o];
    return [q(-6, -w / 2), q(l * 0.55, -w / 2 - bend), q(l, 0), q(l * 0.5, w / 2 - bend * 0.7), q(-6, w / 2)];
  };
  const tuft = Array.from({ length: 8 }, (_, i) => {
    const t = i / 7;
    return hair(22 + t * 40, 188 - t * 64, -50 + t * 16 + Math.sin(i * 7.3) * 7, 78 - t * 32 + Math.sin(i * 4.1) * 8, 12 - t * 3, 11 - t * 3);
  });
  const base = Array.from({ length: 10 }, (_, i) => {
    const t = i / 9;
    return hair(20 + t * 94, 192 + t * 42, -70 + t * 6 + Math.sin(i * 3.1) * 9, 30 - Math.abs(t - 0.4) * 14, 17, 4);
  }); // Short hairs over the ear root, so the ear grows out of the head

  const pts = (P2, f) => {
      g.beginPath();
      P2.forEach((p, i) => {
        const q = f(p);
        i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]);
      });
    },
    onHead = p => H(p[0], p[1], 0, p[2]);
  const pen = (w, c) => {
      g.lineWidth = w * e.S;
      g.strokeStyle = c;
      g.stroke();
    },
    fill = c => {
      g.fillStyle = c;
      g.fill();
    };
  const grad = (a, b, ...c) => {
    const q = g.createLinearGradient(a[0], a[1], b[0], b[1]);
    c.forEach(x => q.addColorStop(x[0], x[1]));
    return q;
  };
  const quad = (a, b, c) => {
    g.beginPath();
    g.moveTo(...a);
    g.quadraticCurveTo(...b, ...c);
  };
  const leaf = (E, h) => {
    const p = h.map(q => at(E, q[0], q[1]));
    g.beginPath();
    g.moveTo(...p[0]);
    g.quadraticCurveTo(...p[1], ...p[2]);
    g.quadraticCurveTo(...p[3], ...p[4]);
    g.closePath();
  };

  const hat = window.CAT_HAT && CAT_HAT(e, { P, H, path, pen, fill, grad, clamp, lerp, calm, LINE }); // hat.js, only around Christmas

  /* ---------- Drawing ---------- */
  /* Body: breathes and dents, but does not turn with the head */
  const body = (x, y, t = 0) => {
    let dx = 0,
      dy = 0;
    for (const E of [e.ears.L, e.ears.R])
      for (const d of E.dents) {
        const ex = x - E.k * (HALF + d.x),
          ey = y - d.y,
          q = ex * ex + ey * ey,
          v = d.r * 1.3,
          f = Math.exp(-q / (2 * v * v)) * 0.32;
        if (f < 0.004) continue;
        dx += E.k * d.dx * f + (ex / v) * d.p * 7 * f;
        dy += d.dy * f + (ey / v) * d.p * 7 * f;
      }
    if (mood.pin) {
      // the shoulder on that side comes up with the paw
      const sx = (x * mood.pin.s - 92) / 62,
        sy2 = (y - 372) / 60;
      dy -= 11 * mood.arm * Math.exp(-(sx * sx + sy2 * sy2) / 2);
    }
    const up = clamp((476 - y) / 200, 0, 1);
    return [
      e.cx + (x * (1 + P.breath * 0.011 * Math.sin(up * Math.PI)) + dx + P.sx * t * 0.5 + P.yaw * 5 * up) * e.S,
      e.oy + (y + dy - P.breath * up * 3 + (P.purr > 0.05 && !calm ? Math.sin(e.now * 82 + x * 0.012) * 0.28 * P.purr : 0)) * e.V,
    ];
  };
  const B = p => body(p[0], p[1]),
    MB = (x, y) => B(M([x, y]));
  function tail() {
    // sways more towards the tip
    const w = calm ? 0 : Math.sin(P.wag || 0) * (5 + mood.huff * 13),
      f = p => body(p[0] + w * p[2] * p[2], p[1] - Math.abs(w) * 0.6 * p[2] * p[2]);
    pts(brush, f);
    g.closePath();
    fill(grad(MB(1130, 740), MB(1090, 905), [0, '#9a8882'], [0.5, '#8a7771'], [1, '#7a6863']));
    pen(2.6, '#67564f');
    quad(f([...M([1212, 772]), 0.1]), f([...M([1180, 838]), 0.2]), f([...M([1090, 858]), 0.45]));
    pen(2, '#6756504d');
    quad(f([...M([1010, 846]), 0.6]), f([...M([975, 850]), 0.75]), f([...M([940, 842]), 0.85]));
    pen(2, '#6756504d');
  }
  function draw() {
    const S = e.S,
      two = [-1, 1],
      blob = (x, y, R, c0, c1) => {
        const c = MB(x, y),
          q = g.createRadialGradient(c[0], c[1], 0, c[0], c[1], R * S);
        q.addColorStop(0, c0);
        q.addColorStop(1, c1);
        g.fillStyle = q;
        g.fillRect(c[0] - R * S, c[1] - R * S, R * 2 * S, R * 2 * S);
      };
    {
      const c = MB(822, 862);
      g.beginPath();
      g.ellipse(c[0], c[1], 208 * S, 17 * S, 0, 0, TAU);
      fill('#41394a1f');
    }
    pts(trunk, B);
    g.closePath();
    fill(grad(MB(1165, 540), MB(1070, 790), [0, '#a08e87'], [0.32, '#b5a59e'], [0.66, '#e3dad6'], [1, '#f8f5f3']));
    g.save();
    g.clip();
    blob(1218, 640, 62, '#93817a90', '#93817a00');
    pts(chest, B);
    g.closePath();
    fill(grad(MB(780, 640), MB(780, 800), [0, '#e6e5ed'], [0.6, '#f7f7fa'], [1, '#fdfcfc']));
    fill(grad(MB(408, 540), MB(560, 712), [0, '#8d7c76'], [0.3, '#a2928b'], [0.62, '#cfc5c2a0'], [1, '#e6e5ed00']));
    pts(hip, B);
    g.closePath();
    fill(grad(MB(436, 800), MB(560, 836), [0, '#b3a19a'], [0.5, '#d9ccc7'], [0.96, '#f0eae800']));
    blob(708, 850, 46, '#cbbcb7c0', '#cbbcb700');
    blob(905, 800, 30, '#cbbcb780', '#cbbcb700');
    {
      const k = g.getTransform().a;
      g.shadowColor = '#66575c66';
      g.shadowBlur = 26 * S * k;
      g.shadowOffsetY = 13 * S * k;
      pts(head, onHead);
      g.closePath();
      fill('#fff');
    }
    g.restore(); // shadow of the head on the body
    pts(trunk, B);
    g.closePath();
    pen(2.6, LINE);
    pts(side, B);
    pen(2.6, '#b9adae');
    pts(lock, B);
    pen(2.6, LINE);
    locks.forEach(q => {
      quad(B(q[0]), B(q[1]), B(q[2]));
      pen(2.5, '#b3a4a2');
    });
    tail();
    paw.forEach((q, i) => {
      const s = i ? 1 : -1,
        off = mood.low(s);
      if (mood.pin && mood.pin.s === s && !off) return; // this one is up holding the tool
      // Front paws; they knead slowly when it is happy
      const kn = calm ? 0 : P.purr * Math.max(0, Math.sin(e.now * 2.1 + (i ? Math.PI : 0))),
        // leaving the ground or landing: it draws itself together into the round paw of raised()
        c = s < 0 ? -100 : 22,
        [ox, oy, up] = off || [0, 0, 0],
        f = p => body(c + (p[0] - c) * (1 - 0.14 * up) + ox, 454 + (p[1] - 454) * (1 + 0.4 * up) + oy - kn * 9 + (1 - kn) * P.purr * 0.8);
      pts(q, f);
      g.closePath();
      fill(grad(MB(600, 783 - kn * 16), MB(600, 874 - kn * 16), [0, '#ffffff'], [0.62, '#fbfafa'], [1, '#e8e5ea']));
      pen(2.6, LINE);
      toes[i].forEach(t => {
        quad(f(t[0]), f(t[1]), f(t[2]));
        pen(2.6, LINE);
      });
    });

    pts(head, onHead);
    g.closePath();
    fill(grad(H(0, 150), H(0, 392), [0, '#fefdfc'], [0.55, '#fdfcfb'], [1, '#e9ebf1']));
    g.save();
    g.clip();
    two.forEach(k => {
      const f = p => H(p[0] * k, p[1]);
      pts(mask, f);
      g.closePath();
      const c = grad(H(0, 120), H(0, 312), [0, '#8c7b76'], [0.28, '#998984'], [0.6, '#a79892'], [1, '#cabdb8']);
      g.lineJoin = 'round';
      g.globalAlpha = 0.11;
      for (let w = 24; w > 2; w -= 3.6) pen(w, c);
      g.globalAlpha = 1;
      fill(c);
      [
        [18, 146, 26, 168, 25, 192, 5.5],
        [35, 142, 46, 164, 47, 187, 5.5],
        [57, 160, 67, 176, 70, 192, 4.5],
      ].forEach(z => {
        quad(f([z[0], z[1]]), f([z[2], z[3]]), f([z[4], z[5]]));
        pen(z[6], '#7d6c6799');
      });
      [
        [148, 240, 164, 240, 182, 230],
        [143, 262, 162, 266, 180, 259],
      ].forEach(z => {
        quad(f([z[0], z[1]]), f([z[2], z[3]]), f([z[4], z[5]]));
        pen(4.5, '#8674708c');
      });
    });
    g.restore();
    [crown, jaw, jaw.map(p => [-p[0], p[1], p[2]])].forEach((q, i) => {
      pts(q, onHead);
      pen(2.5, i ? LINE : '#8a7b78');
    });
    if (hat) hat.draw();
    two.forEach(k => ear(e.ears[k < 0 ? 'L' : 'R']));
    two.forEach(eye);
    nose();
    two.forEach(whisk);
    forearm();
  }
  function ear(E) {
    const f = p => at(E, p[0], p[1]);
    pts(EAR.out, f);
    g.closePath();
    const c = grad(at(E, 66, 50), at(E, 66, 238), [0, '#6a5a56'], [0.32, '#7d6d68'], [0.62, '#94847e'], [1, '#a1928c']);
    fill(c);
    g.save();
    g.clip();
    pts(EAR.well, f);
    g.closePath();
    g.globalAlpha = 0.16;
    [15, 10, 5].forEach(w => pen(w, '#cfaea6'));
    g.globalAlpha = 1;
    fill(grad(at(E, 100, 84), at(E, 80, 216), [0, '#c39f97'], [0.5, '#d6b3ab'], [1, '#c79f96']));
    g.clip();
    pts(EAR.deep, f);
    g.closePath();
    g.globalAlpha = 0.25;
    [18, 11, 5].forEach(w => pen(w, '#a3827b'));
    g.globalAlpha = 1;
    fill('#9b7a73');
    if (E.heat > 0.02) {
      const [a, b] = at(E, E.hx, E.hy),
        r = 110 * e.S,
        q = g.createRadialGradient(a, b, 0, a, b, r);
      q.addColorStop(0, `rgba(240,110,105,${E.heat * 0.45})`);
      q.addColorStop(1, 'rgba(240,110,105,0)');
      g.fillStyle = q;
      g.fillRect(a - r, b - r, r * 2, r * 2);
    }
    tuft.forEach((h, i) => {
      leaf(E, h);
      fill(i % 2 ? '#ecdcd4d0' : '#f8f1ecd8');
    });
    g.restore();
    base.forEach(h => {
      leaf(E, h);
      fill(c);
    });
    pts(EAR.edge, f);
    pen(3, '#ffffff1f');
    pts(EAR.pocket, f);
    pen(2.3, DARK);
    pts(EAR.rim, f);
    pen(2.8, DARK);
  }
  /* The raised foreleg. The forearm belongs to the cat; the paw is drawn after the tools, so it lies on top of the shaft */
  const side1 = q => p => [e.cx + p[0] * q.s * e.S, e.oy + p[1] * e.V];
  function forearm() {
    const q = mood.leg();
    if (!q) return;
    const f = side1(q),
      a = q.inner.map(f),
      b = q.outer.map(f);
    g.beginPath();
    g.moveTo(...a[3]);
    g.bezierCurveTo(...a[2], ...a[1], ...a[0]);
    g.lineTo(...f([q.x, q.y]));
    g.lineTo(...b[0]);
    g.bezierCurveTo(...b[1], ...b[2], ...b[3]);
    g.closePath();
    fill(grad(f(q.base), f([q.x, q.y]), [0, '#f7f6f900'], [0.24, '#f8f7fad8'], [0.5, '#fbfafc'], [1, '#ffffff']));
    [a, b].forEach(c => {
      g.beginPath();
      g.moveTo(...c[0]);
      g.bezierCurveTo(...c[1], ...c[2], ...c[3]);
      pen(2.6, grad(c[0], c[3], [0, LINE], [0.62, LINE], [1, '#a3989a00']));
    });
    if (q.s > 0) tail(); // it is wrapped round the front, so it hides the root of the right foreleg
  }
  function raised() {
    const q = mood.leg();
    if (!q) return;
    const [x, y] = side1(q)([q.x, q.y]),
      edge = a => {
        // three toes on the far side of a round paw
        const toes = Math.abs(a) < 1.08 ? 3.6 * Math.abs(Math.sin((Math.PI * (a + 1.08)) / 0.72)) : 0,
          r = 36 + toes;
        return [r * 1.05 * Math.cos(a), r * Math.sin(a)];
      },
      ring = (a, b) => {
        g.beginPath();
        for (let i = 0; i <= 60; i++) g[i ? 'lineTo' : 'moveTo'](...edge(a + ((b - a) * i) / 60));
      };
    let [a, b] = q.open;
    a = ((a % TAU) - TAU) % TAU;
    b = ((b % TAU) + TAU) % TAU;
    g.save();
    g.translate(x, y);
    g.scale(q.s * e.S, e.S);
    g.rotate(q.turn);
    ring(0, TAU);
    const shade = g.createLinearGradient(6, -10, -6, 40);
    shade.addColorStop(0, '#ffffff');
    shade.addColorStop(1, '#f6f4f8');
    g.fillStyle = shade;
    g.fill();
    ring(a, b);
    g.lineWidth = 2.6;
    g.strokeStyle = LINE;
    g.stroke();
    [-0.36, 0.36].forEach(v => {
      const o = edge(v);
      g.beginPath();
      g.moveTo(o[0], o[1]);
      g.quadraticCurveTo(o[0] - 8, o[1] * 0.98, o[0] - 16, o[1] * 0.86);
      g.stroke();
    });
    g.restore();
  }
  function eye(k) {
    if (P.joy > 0.02)
      on(k * 114, 306, 0, () => {
        const b = g.createRadialGradient(0, 0, 0, 0, 0, 34);
        b.addColorStop(0, `rgba(240,120,125,${P.joy * 0.4})`);
        b.addColorStop(1, 'rgba(240,120,125,0)');
        g.fillStyle = b;
        g.fillRect(-34, -34, 68, 68);
      });
    on(k * 64, 250, 4, () => {
      const pn = (w, c) => {
          g.lineWidth = w;
          g.strokeStyle = c;
          g.stroke();
        },
        oval = (x, y, a, b, f) => {
          g.beginPath();
          g.ellipse(x, y, a, b, 0, 0, TAU);
          g.fillStyle = f;
          g.fill();
        },
        arc = (...p) => {
          g.beginPath();
          g.moveTo(p[0], p[1]);
          g.quadraticCurveTo(p[2], p[3], p[4], p[5]);
        };
      if (P.lid < 0.16 && mood.squint > 0.3) {
        // squeezed shut against the wind
        const open = 13 * mood.squint + (calm ? 0 : Math.sin(e.now * 47) * 0.5);
        g.beginPath();
        g.moveTo(k * 22, -open);
        g.quadraticCurveTo(k * 2, -open * 0.32, -k * 13, 1);
        g.quadraticCurveTo(k * 3, open * 0.42, k * 21, open);
        g.lineCap = g.lineJoin = 'round';
        pn(6, INK);
        return;
      }
      if (P.lid < 0.16) {
        const u = P.smile ? -1 : P.doze ? 0.7 : 1;
        arc(-26, 5 - u * 5, 0, 5 + u * 17, 26, 5 - u * 5);
        pn(6, INK);
        return;
      }
      const shape = (a, b) => {
        g.beginPath();
        g.ellipse(0, 0, a, b, k * -0.2, 0, TAU);
      };
      g.beginPath();
      g.moveTo(-k * 20, -6);
      g.quadraticCurveTo(-k * 31, 6, -k * 34, 15);
      g.quadraticCurveTo(-k * 24, 19, -k * 10, 22);
      g.closePath();
      g.fillStyle = INK;
      g.fill();
      shape(30, 27.5);
      g.fill();
      g.save();
      shape(25.5, 23.5);
      g.clip();
      const c = g.createLinearGradient(0, -24, 0, 24);
      c.addColorStop(0, '#3f7ba6');
      c.addColorStop(0.5, '#74b5da');
      c.addColorStop(1, '#c9ebf7');
      g.fillStyle = c;
      g.fillRect(-32, -32, 64, 64);
      const dx = P.look[0] * 5,
        dy = P.look[1] * 4.5,
        r = 11.5 + P.wide * 3.5;
      for (let i = 0; i < 22; i++) {
        const a = (i / 22) * TAU,
          q = 1 + Math.sin(i * 9.1) * 0.12;
        g.beginPath();
        g.moveTo(dx + Math.cos(a) * r, dy + Math.sin(a) * r * 1.1);
        g.lineTo(dx * 0.5 + Math.cos(a) * 23 * q, dy * 0.5 + Math.sin(a) * 22 * q);
        pn(1.1, i % 2 ? '#ffffff38' : '#2d668f30');
      }
      shape(25.5, 23.5);
      pn(4, '#2f648a55');
      oval(dx, dy, r, r * 1.12, '#1f191f');
      const s = g.createLinearGradient(0, -25, 0, -4);
      s.addColorStop(0, '#1c2c4070');
      s.addColorStop(1, '#1c2c4000');
      g.fillStyle = s;
      g.fillRect(-32, -32, 64, 32);
      oval(-8 + dx * 0.35, -9.5 + dy * 0.3, 7.2, 7.2, '#fff');
      oval(9 + dx * 0.35, 9 + dy * 0.3, 3.4, 3.4, '#ffffffd8');
      oval(3 + dx * 0.35, 15 + dy * 0.3, 1.7, 1.7, '#ffffffa0');
      if (P.lid < 0.97) {
        const h = -30 + (1 - P.lid) * 52;
        g.beginPath();
        g.moveTo(-36, -40);
        g.lineTo(36, -40);
        g.lineTo(36, h);
        g.quadraticCurveTo(0, h - 7 * P.lid, -36, h);
        g.closePath();
        g.fillStyle = '#a2938d';
        g.fill();
        pn(4.5, INK);
      }
      g.restore();
    });
  }
  function nose() {
    on(0, 300, 7, () => {
      const pn = (w, c) => {
          g.lineWidth = w;
          g.strokeStyle = c;
          g.stroke();
        },
        arc = (...p) => {
          g.beginPath();
          g.moveTo(p[0], p[1]);
          g.quadraticCurveTo(p[2], p[3], p[4], p[5]);
        },
        up = P.smile ? 2.5 : -4 * mood.squint; // the mouth goes flat in the wind
      [-1, 1].forEach(q => {
        arc(0, 11, q * 9, 23, q * (25 + up), 15 - up);
        pn(3.1, '#8c7073');
        [
          [36, 8],
          [46, 15],
          [34, 20],
        ].forEach(z => {
          g.beginPath();
          g.arc(q * z[0], z[1], 1.8, 0, TAU);
          g.fillStyle = '#c9b9b8';
          g.fill();
        });
      });
      arc(0, 0, 0, 6, 0, 12);
      pn(2.9, '#8c7073');
      g.beginPath();
      g.moveTo(-14, -15);
      g.quadraticCurveTo(0, -22, 14, -15);
      g.quadraticCurveTo(9.5, -3, 0, 1);
      g.quadraticCurveTo(-9.5, -3, -14, -15);
      const c = g.createLinearGradient(0, -20, 0, 2);
      c.addColorStop(0, '#f3a5ae');
      c.addColorStop(1, '#e2808d');
      g.fillStyle = c;
      g.fill();
      pn(1.9, '#c26f7b');
      g.beginPath();
      g.ellipse(-4, -13.5, 4.4, 2, -0.1, 0, TAU);
      g.fillStyle = '#ffffff9c';
      g.fill();
    });
  }
  function whisk(k) {
    // Roots on the skin, tips lag behind
    const s = k < 0 ? P.wL : P.wR;
    [
      [46, 303, 268, 262, 206],
      [50, 310, 291, 294, 202],
      [46, 318, 314, 327, 196],
    ].forEach((z, i) => {
      const a = H(k * z[0], z[1], 5),
        b = H(k * 118, z[2] + 4, 3),
        c = toScreen(k * z[4] + P.yaw * 4, z[3]);
      b[1] += s * 7 * e.S;
      c[0] += P.sx * 1.4 * e.S;
      c[1] += (s * 26 + P.sy + (P.purr > 0.05 && !calm ? Math.sin(e.now * 80 + i * 2) * 0.7 * P.purr : 0)) * e.S;
      quad(a, b, c);
      pen(1.9, i ? '#a49a9e' : '#cfc7c9');
    });
  }

  /* ---------- Every frame ---------- */
  let nap = 4;
  const spring = (p, v, to, k, z, dt) => {
    P[v] += ((to - P[p]) * k - P[v] * z) * dt;
    P[p] += P[v] * dt;
  };
  function step(dt) {
    const h = [...e.hands.values()].find(q => !q.gone),
      G = h || e.gaze,
      live = e.live,
      act = e.now - Math.max(live.L, live.R) < 0.25,
      one = h && !e.pair() && e.hands.size === 1,
      idle = calm ? 0 : 1;
    const soft = v => v / Math.sqrt(1 + v * v),
      hx = h ? clamp((h.sx - e.cx) / (e.W * 0.34), -1, 1) : G ? soft((G.sx - e.cx) / (260 * e.S)) : 0,
      hy = h ? clamp((h.sy - e.oy - 260 * e.V) / (240 * e.V), -1, 1) : G ? soft((G.sy - e.oy - 260 * e.V) / (190 * e.V)) : 0,
      t = e.now,
      doze = e.night > 0.6;
    P.doze = doze;
    if (t > nap) {
      nap = t + 5 + Math.random() * 7;
      twitch(Math.random() < 0.5 ? e.ears.L : e.ears.R, 1 + Math.round(Math.random()));
    }
    P.bp = (P.bp || 0) + dt * (doze ? 1.25 : P.smile ? 1.7 : 2.1);
    P.deep = near(P.deep || 1, doze ? 1.6 : 1, dt, 1);
    P.breath = idle * Math.sin(P.bp) * P.deep;
    P.wag = (P.wag || 0) + dt * (0.8 + mood.huff * 5);
    const { calmly } = mood.step(dt, h, act, doze),
      held = mood.pin && mood.pin.held;
    P.joy = clamp(P.joy + (act && calmly ? dt / 7 : -dt / (calmly ? 5 : 2)), 0, 1);
    P.smile = P.joy > (P.smile ? 0.22 : 0.5) && calmly;
    spring(
      'yaw',
      'yv',
      calm
        ? 0
        : held
          ? 0
          : e.pair()
            ? Math.sin(t * 0.5) * 0.08
            : h
              ? lerp(hx * (P.smile ? 0.55 : 0.85), mood.shy < 0 ? -0.85 : 0.85, Math.abs(mood.shy))
              : doze
                ? 0.12
                : G
                  ? hx * 0.5
                  : Math.sin(t * 0.43) * 0.16,
      46,
      11,
      dt,
    );
    spring('pit', 'pv', calm ? 0 : h ? hy * 0.7 : doze ? 0.5 : G ? hy * 0.4 : Math.sin(t * 0.31) * 0.12, 46, 11, dt);
    spring(
      'tip',
      'tv',
      calm
        ? 0
        : (one && act ? clamp((h.sx - e.cx) / (190 * e.S), -1, 1) * 0.085 * (1 - Math.abs(mood.shy)) : Math.sin(t * 0.37) * 0.008) +
            mood.nuzzle * 0.1 +
            (mood.pin ? -mood.pin.s * mood.arm : mood.shy) * 0.11,
      34,
      9,
      dt,
    );
    const push = P.yv * 15 + P.tv * 90;
    spring('sx', 'svx', clamp(-push * 0.3, -6, 6), 130, 19, dt);
    spring('sy', 'svy', clamp(-P.pv * 4 + (e.ears.L.fkv + e.ears.R.fkv) * 0.08, -4, 4), 130, 19, dt);
    [
      ['wL', 'wLv', e.ears.L, -1],
      ['wR', 'wRv', e.ears.R, 1],
    ].forEach(([p, v, E, k]) => spring(p, v, clamp(-k * push * 0.034 - E.fk * 0.8 + (P.smile ? -0.16 : 0), -0.6, 0.6), 150, 20, dt));
    for (const E of [e.ears.L, e.ears.R]) {
      if (E.tw.length && t >= E.tw[0]) {
        E.tw.shift();
        E.fkv += E.kick || 19;
      }
      E.fkv += (-E.fk * 1000 - E.fkv * 38) * dt;
      E.fk += E.fkv * dt;
      E.itch *= Math.exp(-dt / 5);
      if (!E.tw.length) E.kick = 0;
      if (!calm) E.thv -= E.k * P.yv * 0.3 * dt * 10;
      if (E.tw.length || Math.abs(E.fkv) > 0.05) e.wake();
    } // turning the head swings the ears a little
    P.blink -= dt;
    if (P.blink < 0) P.blink = 2.4 + Math.random() * 3.6;
    const goal = held ? 0.5 : P.blink < 0.13 || mood.squint > 0.3 || P.smile || doze ? 0 : 1; // held: that flat look
    P.lid = near(P.lid, goal, dt, 22);
    if (Math.abs(P.lid - goal) > 0.03 || P.blink < 0.2) e.wake();
    P.look[0] = near(P.look[0], held ? 0 : hx, dt, 11);
    P.look[1] = near(P.look[1], held ? 0.05 : hy, dt, 11);
    P.wide = near(P.wide, h && !act ? 1 : G ? 0.75 : 0.35, dt, 4);
    if (Math.abs(P.yv) + Math.abs(P.pv) + Math.abs(P.svx) * 0.05 > 0.22) e.wake();
    if (hat) hat.step(dt);
    purring(dt);
  }

  /* ---------- Purring: a real cat recording. Starts once its eyes close, fades after you stop. Switching it back on gives a short preview ---------- */
  const PURR = ['purr', 31.18, 0.1413];
  let wanted = true,
    node = null,
    asked = false,
    peek = 0;
  const hush = t => {
    if (!node) return;
    const n = node;
    node = null;
    n.g.gain.setTargetAtTime(0, A.now(), t);
    try {
      n.s.stop(A.now() + t * 6);
    } catch (x) {}
  };
  function purring(dt) {
    const p = PURR,
      on = A.isPlaying() && wanted;
    if (on && e.now < peek) {
      P.joy = Math.max(P.joy, 0.56);
      P.smile = true;
    }
    const go = on && P.smile && !e.quiet;
    P.purr = near(P.purr, go ? 1 : 0, dt, go ? (e.now < peek ? 3 : 0.9) : 0.55);
    if (P.purr < 0.004) P.purr = 0;
    if (go && !node && !asked) {
      asked = true;
      A.preload([p[0]])
        .then(([b]) => {
          asked = false;
          if (!A.isPlaying() || node || !wanted) return;
          const c = A.ctx(),
            s = A.hold(c.createBufferSource()),
            g = c.createGain();
          g.gain.value = 0;
          s.buffer = b;
          s.loop = true;
          s.loopStart = 0.5;
          s.loopEnd = p[1];
          s.playbackRate.value = 0.985 + Math.random() * 0.03;
          s.connect(g).connect(A.bus().sum);
          s.start(0, 0.5 + Math.random() * (p[1] - 6));
          node = { s, g, v: p[2] };
        })
        .catch(x => {
          asked = false;
          console.error(x);
        });
    }
    if (node) {
      node.g.gain.setTargetAtTime(P.purr * P.purr * node.v, A.now(), 0.1);
      if (!P.purr) hush(0.05);
    }
  }
  const b = document.getElementById('purr');
  b.textContent = TEXT.purrOn;
  b.onclick = () => {
    wanted = !wanted;
    b.setAttribute('aria-pressed', wanted);
    b.textContent = wanted ? TEXT.purrOn : TEXT.purrOff;
    if (!wanted) hush(0.12);
    peek = wanted ? e.now + 6 : 0;
    e.wake();
  };

  return {
    EAR,
    HOLE: [90, 192],
    PU,
    MID,
    TALL: 496,
    GIVE: 0.3,
    BW: HALF * 2,
    WIDE: 446,
    OFF: 12,
    DESK: 420,
    at,
    local,
    draw,
    raised,
    step,
    P,
    mood,
    hat,
    lobe: (u, y) => clamp((y - 214) / 20, 0, 1) || (u < 14 || u > 126 ? 0.5 : 0),
    pull: d => ear01(d.x, d.y),
    face(X, Y) {
      const [x, y] = unput(X, Y);
      if (Math.hypot((x - 12) / 222, (y - 318) / 170) >= 1) return null;
      const f = clamp(x / 190, -1, 1);
      return { L: clamp(0.85 - f, 0.1, 1.1), R: clamp(0.85 + f, 0.1, 1.1) };
    },
    tickle(E, c, h, d) {
      E.itch += (h.auto ? h.tool : e.tool) === 'blow' ? 0.035 : d * (c.near > 0.6 ? 2.6 : 0.9) * (h.down && !h.touch ? 0.5 : 1);
      if (E.itch > E.bear) twitch(E, Math.random() < 0.5 ? 2 : 1);
    },
    stop() {
      mood.reset();
      P.purr = 0;
      peek = 0;
      P.joy = Math.min(P.joy, 0.2);
      if (node) node.g.disconnect();
      node = null;
      asked = false;
    },
  };
};
