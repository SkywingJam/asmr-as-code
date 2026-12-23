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
    /* The back of your own right hand in a thin glove: index finger out, the other three folded away, thumb on the inside.
       Proportions of a real hand: the finger is as long as the hand is wide, and a bit over a quarter as thick */
    finger_massage: {
      r: 40,
      draw(g, o) {
        const p = o.press * 3,
          LIGHT = '#fbfdff',
          DIM = '#c9d8e6',
          line = (w, c, ...q) => {
            g.beginPath();
            q.forEach(([x, y, a, b, u, v]) => {
              g.moveTo(x, y);
              g.quadraticCurveTo(a, b, u, v);
            });
            g.lineWidth = w;
            g.strokeStyle = c;
            g.stroke();
          };
        g.lineCap = g.lineJoin = 'round';
        shape(g, '#efc04f', 2.8, () => {
          g.moveTo(-3, 178);
          g.lineTo(55, 178);
          g.bezierCurveTo(58, 196, 62, 216, 64, 236);
          g.lineTo(-12, 236);
          g.bezierCurveTo(-10, 216, -6, 196, -3, 178);
          g.closePath();
        });
        line(2.2, '#c9973a', [10, 192, 7, 208, 6, 226], [41, 190, 45, 206, 46, 220]);
        const skin = g.createLinearGradient(-30, 60, 74, 130);
        skin.addColorStop(0, LIGHT);
        skin.addColorStop(0.5, '#eef4fa');
        skin.addColorStop(1, DIM);
        shape(g, skin, 2.8, () => {
          g.moveTo(-11.5 - p * 0.4, 14 + p);
          g.bezierCurveTo(-12.5 - p, -4.5 + p, 12.5 + p, -4.5 + p, 11.5 + p * 0.4, 14 + p);
          g.bezierCurveTo(11, 26, 13.6, 36, 12.8, 48);
          g.bezierCurveTo(12, 60, 12.6, 72, 13.5, 82);
          g.bezierCurveTo(14, 67, 31, 66, 33.5, 80); // middle
          g.bezierCurveTo(37, 69, 50, 72, 52, 87); // ring
          g.bezierCurveTo(56, 78, 67, 84, 68, 98); // little
          g.bezierCurveTo(70, 114, 67, 128, 60, 143);
          g.bezierCurveTo(54, 154, 50, 161, 50, 174);
          g.lineTo(3, 174);
          g.bezierCurveTo(2, 162, -6, 155, -14, 146);
          g.bezierCurveTo(-26, 133, -37, 116, -43, 99); // thumb
          g.bezierCurveTo(-49, 82, -32, 75, -27, 89);
          g.bezierCurveTo(-23, 99, -19, 106, -13, 110);
          g.bezierCurveTo(-12, 98, -13, 90, -12.6, 78);
          g.bezierCurveTo(-12, 66, -13.8, 54, -12.8, 44);
          g.bezierCurveTo(-11.6, 34, -11, 24, -11.5 - p * 0.4, 14 + p);
          g.closePath();
        });
        // folded fingers, the web of the thumb
        line(2.4, INK, [13.5, 81, 15, 90, 13, 98], [33.5, 79, 35, 87, 33, 95], [52, 86, 53, 93, 50, 100]);
        // joints, knuckles and the nail under the glove
        line(2, '#a9bccd', [-6, 29, 0, 26.5, 6, 29], [-7, 50, 0, 47, 7, 50], [-5.5, 54.5, 0, 52, 5.5, 54.5], [-37, 101, -33, 97, -29, 98]);
        line(2.2, '#b4c5d5', [-4, 98, 1, 93.5, 6, 97], [18, 82, 23, 77.5, 28, 82], [38, 86, 42.5, 81.5, 46.5, 87]);
        g.beginPath();
        g.moveTo(-6, 16 + p);
        g.bezierCurveTo(-7, 3 + p, 7, 3 + p, 6, 16 + p);
        g.quadraticCurveTo(0, 20 + p, -6, 16 + p);
        g.fillStyle = '#ffffff';
        g.fill();
        g.lineWidth = 1.6;
        g.strokeStyle = '#b4c5d5';
        g.stroke();
        // rolled cuff
        shape(g, '#e3ecf5', 2.8, () => {
          g.moveTo(-1, 168);
          g.quadraticCurveTo(26, 174, 53, 168);
          g.bezierCurveTo(61, 168, 61, 183, 54, 184);
          g.quadraticCurveTo(26, 190, -2, 184);
          g.bezierCurveTo(-9, 183, -9, 168, -1, 168);
          g.closePath();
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
