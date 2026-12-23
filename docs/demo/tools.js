/* Drawings of the six tools. Tip at (0, 0), handle towards +y. o: {bx, by: bristle drag, press: 0..1, t: seconds, blow: 0..1} */
(function () {
  const INK = '#7a6a72',
    TAU = Math.PI * 2;
  let seed = 7;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const fluff = Array.from({ length: 96 }, (_, i) => ({
    a: rnd() * TAU,
    r: 0.72 + rnd() * 0.36,
    w: 1.6 + rnd() * 1.6,
    c: i < 40 ? '#d9cdbd' : i < 68 ? '#f3ebdf' : '#fffdf8',
    k: rnd() * 0.5 - 0.25,
  }));
  const bris = Array.from({ length: 17 }, (_, i) => ({ x: (i - 8) / 8, l: rnd() * 5, c: ['#3d2a24', '#5b4036', '#7a5a49'][i % 3] }));
  const shape = (g, fill, w, f) => {
    g.beginPath();
    f();
    if (fill) {
      g.fillStyle = fill;
      g.fill();
    }
    if (w) {
      g.lineWidth = w;
      g.strokeStyle = INK;
      g.stroke();
    }
  };
  const rod = (g, y0, y1, w0, w1, fill) =>
    shape(g, fill, 2.8, () => {
      g.moveTo(-w0, y0);
      g.lineTo(-w1, y1 - w1);
      g.quadraticCurveTo(-w1, y1, 0, y1);
      g.quadraticCurveTo(w1, y1, w1, y1 - w1);
      g.lineTo(w0, y0);
      g.closePath();
    });
  const shine = (g, x, y0, y1, w, c) => {
    g.beginPath();
    g.moveTo(x, y0);
    g.lineTo(x, y1);
    g.lineWidth = w;
    g.strokeStyle = c || '#ffffffb0';
    g.stroke();
  };
  const T = (window.EAR_TOOLS = {
    swab: {
      r: 26,
      draw(g, o) {
        rod(g, 26, 226, 4.6, 4.6, '#8db9cc');
        shine(g, -1.6, 48, 214, 2);
        const s = 1 + o.press * 0.16,
          x = o.bx * 0.16;
        shape(g, '#fffdf8', 2.8, () => {
          g.moveTo(-6, 44);
          g.bezierCurveTo(-16 * s, 34, -15 * s + x, -5, x, -7 + o.press * 4);
          g.bezierCurveTo(15 * s + x, -5, 16 * s, 34, 6, 44);
          g.quadraticCurveTo(0, 48, -6, 44);
          g.closePath();
        });
        g.beginPath();
        g.moveTo(-6 + x, 8);
        g.quadraticCurveTo(0 + x, 14, 7 + x, 9);
        g.moveTo(-8, 25);
        g.quadraticCurveTo(-1, 31, 5, 26);
        g.lineWidth = 2;
        g.strokeStyle = '#d9cfc6';
        g.stroke();
      },
    },
    brush: {
      r: 34,
      draw(g, o) {
        rod(g, 74, 230, 9, 6, '#e08e79');
        shine(g, -3.5, 92, 216, 2.6);
        const tip = b => [b.x * 21 + o.bx * 0.9, -3 + b.l + Math.abs(b.x) * 9 + o.press * 7 - o.by * 0.1];
        shape(g, '#4a342c', 2.8, () => {
          g.moveTo(-12, 52);
          g.quadraticCurveTo(-20, 24, ...tip(bris[0]));
          bris.forEach(b => g.lineTo(...tip(b)));
          g.quadraticCurveTo(20, 24, 12, 52);
          g.closePath();
        });
        bris.forEach(b => {
          const p = tip(b);
          g.beginPath();
          g.moveTo(b.x * 10.5, 50);
          g.quadraticCurveTo(b.x * 17, 24, p[0], p[1]);
          g.lineWidth = 2.3;
          g.strokeStyle = b.c;
          g.stroke();
        });
        shape(g, '#eac46a', 2.8, () => {
          g.moveTo(-13, 48);
          g.lineTo(13, 48);
          g.lineTo(10.5, 78);
          g.lineTo(-10.5, 78);
          g.closePath();
        });
        shine(g, -6, 54, 72, 2.6);
      },
    },
    bonten: {
      r: 42,
      draw(g, o) {
        rod(g, 34, 230, 4.8, 4.8, '#e6c78f');
        shine(g, -1.6, 58, 216, 2);
        const cy = 8,
          R = 36;
        fluff.forEach(f => {
          const a = f.a + Math.sin(o.t * 2 + f.a * 5) * 0.015,
            c = Math.cos(a),
            s = Math.sin(a),
            rr = R * f.r,
            sq = 1 - o.press * 0.12 * (s < 0 ? 1 : 0);
          g.beginPath();
          g.moveTo(c * 7, cy + s * 7);
          g.quadraticCurveTo(
            c * rr * 0.6 + o.bx * 0.25,
            cy + s * rr * 0.6 * sq + o.by * 0.25,
            (c + f.k * s) * rr + o.bx * 0.95,
            cy + (s - f.k * c) * rr * sq + o.by * 0.95,
          );
          g.lineWidth = f.w * 1.9;
          g.strokeStyle = f.c;
          g.stroke();
        });
        shape(g, '#d8604f', 3, () => {
          g.roundRect ? g.roundRect(-8, 46, 16, 10, 4) : g.rect(-8, 46, 16, 10);
        });
      },
    },
    metal_pick: {
      r: 20,
      draw(g, o) {
        rod(g, 24, 206, 3.6, 5.6, '#b9c7cf');
        shine(g, -1, 34, 190, 2, '#ffffffd0');
        for (let y = 128; y < 176; y += 11) {
          g.beginPath();
          g.moveTo(-5.4, y);
          g.lineTo(5.4, y + 4);
          g.lineWidth = 2.4;
          g.strokeStyle = '#74858f';
          g.stroke();
        }
        shape(g, '#dbe5ea', 2.8, () => {
          g.moveTo(-3.4, 28);
          g.bezierCurveTo(-5, 18, -11, 12, -9, 2);
          g.bezierCurveTo(-7, -7, 7, -7, 9, 2);
          g.bezierCurveTo(11, 12, 5, 18, 3.4, 28);
          g.closePath();
        });
        g.beginPath();
        g.ellipse(0, 4, 4.6, 5.6, 0, 0, TAU);
        g.fillStyle = '#93a5ae';
        g.fill();
        shape(g, '#efc04f', 2.8, () => g.arc(0, 214, 12, 0, TAU));
        g.beginPath();
        g.arc(-4, 210, 3, 0, TAU);
        g.fillStyle = '#ffffffc0';
        g.fill();
      },
    },
    finger_massage: {
      r: 40,
      draw(g, o) {
        const p = o.press * 3;
        const W = '#eef3fa';
        shape(g, '#efc04f', 2.8, () => {
          g.moveTo(-27, 158);
          g.lineTo(33, 158);
          g.lineTo(38, 236);
          g.lineTo(-32, 236);
          g.closePath();
        });
        shape(g, W, 2.8, () => {
          g.moveTo(-14 - p * 0.5, 12 + p);
          g.bezierCurveTo(-14 - p, -6 + p, 14 + p, -6 + p, 14 + p * 0.5, 12 + p);
          g.lineTo(15, 70);
          g.bezierCurveTo(24, 62, 36, 66, 37, 78);
          g.bezierCurveTo(46, 82, 46, 98, 40, 104);
          g.bezierCurveTo(47, 114, 42, 132, 36, 136);
          g.lineTo(34, 154);
          g.lineTo(-27, 154);
          g.bezierCurveTo(-30, 136, -48, 122, -52, 104);
          g.bezierCurveTo(-54, 92, -38, 86, -32, 98);
          g.lineTo(-17, 110);
          g.closePath();
        });
        g.beginPath();
        g.moveTo(15, 70);
        g.lineTo(14, 96);
        g.moveTo(37, 79);
        g.quadraticCurveTo(28, 82, 24, 92);
        g.moveTo(40, 104);
        g.quadraticCurveTo(31, 104, 27, 112);
        g.lineWidth = 3;
        g.strokeStyle = INK;
        g.stroke();
        g.beginPath();
        g.moveTo(-7, 16 + p);
        g.lineTo(-7, 52);
        g.lineWidth = 4;
        g.strokeStyle = '#ffffff';
        g.stroke();
        shape(g, '#ffffff', 2.8, () => {
          g.roundRect ? g.roundRect(-33, 148, 72, 17, 8) : g.rect(-33, 148, 72, 17);
        });
      },
    },
    blow: {
      r: 54,
      draw(g, o) {
        const q = 1 - o.blow * 0.2;
        shape(g, '#eef1ef', 2.8, () => {
          g.moveTo(-5, 0);
          g.lineTo(5, 0);
          g.lineTo(9, 58);
          g.lineTo(-9, 58);
          g.closePath();
        });
        shape(g, '#5f86a0', 2.8, () => {
          g.moveTo(-10, 56);
          g.bezierCurveTo(-46 * q, 66, -50 * q, 150, -12, 170);
          g.lineTo(-10, 186);
          g.lineTo(10, 186);
          g.lineTo(12, 170);
          g.bezierCurveTo(50 * q, 150, 46 * q, 66, 10, 56);
          g.closePath();
        });
        g.beginPath();
        g.moveTo(-24 * q, 88);
        g.quadraticCurveTo(-30 * q, 112, -22 * q, 136);
        g.lineWidth = 5;
        g.strokeStyle = '#ffffff90';
        g.stroke();
        if (o.blow > 0.05)
          for (let i = 0; i < 4; i++) {
            const u = (o.t * 2.4 + i / 4) % 1,
              y = -8 - u * 46,
              w = 5 + u * 15;
            g.globalAlpha = o.blow * (1 - u) * 0.95;
            g.beginPath();
            g.moveTo(-w, y + 3);
            g.quadraticCurveTo(0, y - 6, w, y + 3);
            g.lineWidth = 3.4;
            g.strokeStyle = '#fff';
            g.stroke();
          }
        g.globalAlpha = 1;
      },
    },
  });
  window.EAR_INK = INK;
})();
