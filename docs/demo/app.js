// Playback page: draws the timeline from data.js and follows the <audio> element.
(function () {
  'use strict';
  var DATA = window.ASMR_DEMO;
  var REPO = 'https://github.com/SkywingJam/asmr-as-code';
  var GAP_BRIDGE = 1.0; // seconds: an automatic continuation closer than this reads as one run

  var TEXT = {
    zh: {
      tagline: '用 JSON 编排 ASMR，实时混音，HLS 推流',
      phones: '请戴耳机',
      intro: '这是一场 90 秒 ASMR 的回放。整场由下面这份编排 JSON 决定：几秒换什么工具、在哪只耳朵、什么时候说话。音频由引擎离线渲染，头部示意、时间线和高亮的命令都跟着音频走。',
      stageTitle: '声音在哪',
      headDesc: '俯视的头部示意：哪只耳朵有音效哪边亮，人声是耳边的圆点，换边时圆点从脸前移过去。',
      earL: '左耳 L', earR: '右耳 R', topView: '俯视，脸朝上',
      nowAction: '音效', nowVoice: '人声', nowWaiting: '排队中',
      timelineTitle: '时间线（点一下或拖动，跳到那个时间）',
      rowCmd: '命令', rowL: '左耳', rowR: '右耳', rowBoth: '双耳', rowVoice: '人声',
      legendL: '左耳音效（实色）', legendR: '右耳音效（斜纹）', legendBoth: '双耳音效（圆点）',
      legendQueue: '▮ 排队的话', legendInsert: '◇ 插话：语音一好就说，不等前面的动作',
      legendShot: '◆ 吐气', legendWait: '命令下达 → 出声', legendMove: '人声换边移动',
      sceneTitle: '编排',
      rule: '高亮规则：▶ 是最近开始出声的那条命令，出声时刻取时间线里的实际开始时间（不是 JSON 里的 t）；它之前开始、声音还在响的命令浅色高亮；已经下达、还没出声的标“排队中”。点一条跳到它的 t。',
      credit: '声音由 <a href="' + REPO + '">asmr-as-code</a> 引擎渲染，素材出处见 <a href="' + REPO + '/blob/main/ASSETS.md">ASSETS.md</a>。人声：Kokoro-82M（{voice}）；音效：MTO KN 的片段。',
      keys: '键盘：空格 播放/暂停，← → 前后 5 秒。',
      current: '▶ 正在执行', sounding: '发声中', waiting: '排队中',
      issued: '下达', heard: '出声', silent: '无声音',
      sides: { L: '左耳', R: '右耳', both: '双耳' },
      none: '—', subIdle: '（此刻没有人声）', subQueue: '▮ 排队的话', subInsert: '◇ 插话',
      moving: '（移动中）', auto: '自动续播',
      say: '说一句', bedTo: '换到 {tool} · {side}', stop: '停下', side: '换边', resume: '继续', end: '结束',
      withSay: '，带一句话', withBreath: '，再吐一口气',
      play: '播放', pause: '暂停', title: 'asmr-as-code · 演示回放'
    },
    en: {
      tagline: 'ASMR as code: JSON orchestration, live mixing, HLS streaming',
      phones: 'Wear headphones',
      intro: 'A 90-second ASMR session, played back. The scene JSON below decides all of it: which tool at which second, on which ear, and when to speak. The engine rendered the audio offline; the head, the timeline and the highlighted command follow the audio.',
      stageTitle: 'Where the sound is',
      headDesc: 'Head seen from above: an ear lights up when a sound plays there; the voice is a dot by the ear and moves across the front of the face when it changes sides.',
      earL: 'Left L', earR: 'Right R', topView: 'top view',
      nowAction: 'Sound', nowVoice: 'Voice', nowWaiting: 'Queued',
      timelineTitle: 'Timeline (click or drag to jump)',
      rowCmd: 'Cmds', rowL: 'Left', rowR: 'Right', rowBoth: 'Both', rowVoice: 'Voice',
      legendL: 'Left ear (solid)', legendR: 'Right ear (stripes)', legendBoth: 'Both ears (dots)',
      legendQueue: '▮ Queued line', legendInsert: '◇ Inserted line: spoken once ready, without waiting',
      legendShot: '◆ Breath', legendWait: 'Command sent → sound starts', legendMove: 'Voice moving sides',
      sceneTitle: 'Scene',
      rule: 'Highlight: ▶ marks the command whose sound started most recently, using the actual start in the timeline (not t in the JSON); earlier commands still sounding get a light highlight; commands sent but not heard yet are marked Queued. Click one to jump to its t.',
      credit: 'Audio rendered by the <a href="' + REPO + '">asmr-as-code</a> engine; asset sources in <a href="' + REPO + '/blob/main/ASSETS.md">ASSETS.md</a>. Voice: Kokoro-82M ({voice}); sound clips: MTO KN.',
      keys: 'Keys: Space play/pause, ← → back/forward 5 s.',
      current: '▶ Running', sounding: 'Sounding', waiting: 'Queued',
      issued: 'sent', heard: 'heard', silent: 'no sound',
      sides: { L: 'left ear', R: 'right ear', both: 'both ears' },
      none: '—', subIdle: '(no voice right now)', subQueue: '▮ Queued', subInsert: '◇ Inserted',
      moving: ' (moving)', auto: 'automatic continuation',
      say: 'say a line', bedTo: 'switch to {tool}, {side}', stop: 'stop', side: 'change sides', resume: 'resume', end: 'end',
      withSay: ', with a line', withBreath: ', then a breath',
      play: 'Play', pause: 'Pause', title: 'asmr-as-code · demo playback'
    }
  };

  var $ = function (id) { return document.getElementById(id); };
  var audio = $('audio');
  var lanes = $('lanes');
  var state = { lang: null, demo: null, T: null, runs: [], marks: [], rows: [], raf: 0, dragging: false };

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }
  function pct(t) { return (100 * t / state.demo.duration) + '%'; }
  function clock(t) {
    t = Math.max(0, t);
    var m = Math.floor(t / 60), s = Math.floor(t % 60);
    return m + ':' + (s < 10 ? '0' : '') + s;
  }
  function clockFine(t) {
    var m = Math.floor(t / 60), s = (t - 60 * m).toFixed(1);
    return m + ':' + (s < 10 ? '0' : '') + s;
  }
  function toolName(tool) {
    var row = state.demo.tools[tool];
    return row ? row[state.lang] : tool;
  }
  function sideName(side) { return state.T.sides[side] || side; }
  function fill(template, values) {
    return template.replace(/\{(\w+)\}/g, function (_, key) { return values[key]; });
  }

  // JSON syntax colouring for one event line (input is our own data, escaped first).
  function highlight(json) {
    var esc = json.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    return esc.replace(/("(?:\\.|[^"\\])*")(\s*:)?|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|\b(true|false|null)\b/g,
      function (all, str, colon, num, lit) {
        if (str) return '<span class="' + (colon ? 'k' : 's') + '">' + str + '</span>' + (colon || '');
        if (num) return '<span class="n">' + num + '</span>';
        return '<span class="l">' + lit + '</span>';
      });
  }

  function describe(event) {
    var T = state.T, cmd = event.cmd || {}, text;
    if (cmd.op === 'bed') text = fill(T.bedTo, { tool: toolName(cmd.tool), side: sideName(cmd.side || 'both') });
    else text = T[cmd.op] || cmd.op;
    var say = cmd.op === 'say' ? cmd : cmd.say;
    if (say && cmd.op !== 'say') text += T.withSay;
    if (say && say.then) text += T.withBreath;
    return '#' + event.id + ' ' + text;
  }

  // Merge each bed with its automatic continuations so the head does not flicker in the gaps.
  function buildRuns(beds) {
    var runs = [];
    beds.forEach(function (bed) {
      var last = runs.length ? runs[runs.length - 1] : null;
      if (last && bed.auto && last.owner === bed.owner && last.side === bed.side && bed.start - last.end < GAP_BRIDGE) {
        last.end = Math.max(last.end, bed.end);
      } else {
        runs.push({ start: bed.start, end: bed.end, side: bed.side, tool: bed.tool, owner: bed.owner });
      }
    });
    return runs;
  }

  function applyText() {
    var T = state.T;
    document.documentElement.lang = state.lang === 'zh' ? 'zh-CN' : 'en';
    document.title = T.title;
    document.querySelectorAll('[data-i18n]').forEach(function (node) { node.textContent = T[node.dataset.i18n]; });
    document.querySelectorAll('[data-i18n-html]').forEach(function (node) {
      node.innerHTML = fill(T[node.dataset.i18nHtml], { voice: state.demo.voice });
    });
    document.querySelectorAll('.langs button').forEach(function (button) {
      button.setAttribute('aria-pressed', String(button.dataset.lang === state.lang));
    });
    var link = $('scene-link');
    link.textContent = state.demo.scene_file.split('/').pop();
    link.href = REPO + '/blob/main/' + state.demo.scene_file;
    setPlayLabel();
  }

  function buildLegend() {
    var T = state.T, legend = $('legend');
    legend.textContent = '';
    [['bed L', T.legendL], ['bed R', T.legendR], ['bed both', T.legendBoth], ['voice queue', T.legendQueue],
     ['voice insert', T.legendInsert], ['shot', T.legendShot], ['wait', T.legendWait], ['move', T.legendMove]]
      .forEach(function (item) {
        var li = el('li');
        li.appendChild(el('span', 'key ' + item[0]));
        li.appendChild(el('span', null, item[1]));
        legend.appendChild(li);
      });
  }

  function block(lane, cls, start, end, glyph, label, title) {
    var node = el('div', 'blk ' + cls);
    node.style.left = pct(start);
    node.style.width = pct(end - start);
    node.title = title;
    if (glyph) node.appendChild(el('span', 'glyph', glyph));
    if (label) node.appendChild(el('span', 'lbl', label));
    $('lane-' + lane).appendChild(node);
    return node;
  }

  function buildTimeline() {
    var demo = state.demo, T = state.T;
    ['cmd', 'L', 'R', 'both', 'voice'].forEach(function (id) { $('lane-' + id).textContent = ''; });
    lanes.querySelectorAll('.gridline').forEach(function (node) { node.remove(); });
    lanes.setAttribute('aria-valuemax', String(demo.duration));
    demo.beds.forEach(function (bed) {
      var name = toolName(bed.tool);
      block(bed.side, 'bed ' + bed.side + (bed.auto ? ' auto' : ''), bed.start, bed.end, '', name,
        name + ' · ' + sideName(bed.side) + ' · ' + clockFine(bed.start) + '–' + clockFine(bed.end) +
        (bed.auto ? ' · ' + T.auto : ' · #' + bed.event_id));
    });
    demo.shots.forEach(function (shot) {
      var name = toolName(shot.tool);
      block(shot.side, 'shot', shot.start, shot.end, '◆', name,
        name + ' · ' + sideName(shot.side) + ' · ' + clockFine(shot.start) + '–' + clockFine(shot.end) + ' · #' + shot.event_id);
    });
    demo.lines.forEach(function (line) {
      var side = line.side === 'moving' ? line.from_side + '→' + line.to_side : line.side === 'both' ? 'LR' : line.side;
      var node = block('voice', 'voice ' + line.mode, line.start, line.end, line.mode === 'insert' ? '◇' : '▮', side,
        line.text + '\n' + (line.mode === 'insert' ? T.subInsert : T.subQueue) + ' · ' + clockFine(line.start) + '–' +
        clockFine(line.end) + ' · #' + line.event_id);
      if (line.side === 'moving') {
        var bar = el('span', 'move');
        bar.style.width = (100 * Math.min(1, line.move_s / (line.end - line.start))) + '%';
        node.appendChild(bar);
      }
    });
    // Command lane: a pin when the command is sent, a dashed wait, a tick when its sound starts.
    var lastEnd = [-Infinity, -Infinity];
    state.marks = demo.events.map(function (event) {
      var start = event.start == null ? event.requested_at : event.start;
      var lane = lastEnd[0] <= event.requested_at ? 0 : 1;
      lastEnd[lane] = start + demo.duration * 0.045;
      var node = el('div', 'cmd-mark');
      node.style.left = pct(event.requested_at);
      node.style.width = pct(start - event.requested_at);
      node.style.top = (lane ? 22 : 5) + 'px';
      if (start > event.requested_at) node.appendChild(el('span', 'wait'));
      node.appendChild(el('span', 'pin' + (event.mode === 'insert' ? ' insert' : '')));
      if (event.start != null) node.appendChild(el('span', 'go'));
      node.appendChild(el('span', 'num', '#' + event.id));
      $('lane-cmd').appendChild(node);
      return node;
    });
    layoutAxis();
  }

  function layoutAxis() {
    var demo = state.demo, axis = $('axis');
    axis.textContent = '';
    lanes.querySelectorAll('.gridline').forEach(function (node) { node.remove(); });
    var width = lanes.clientWidth || 600;
    var step = width < 420 ? 30 : width < 700 ? 15 : 10;
    for (var t = 0; t <= demo.duration + 1e-6; t += step) {
      var tick = el('span', 'tick', clock(t));
      if (t === 0) tick.classList.add('first');
      if (t + step > demo.duration + 1e-6) tick.classList.add('last');
      tick.style.left = pct(t);
      axis.appendChild(tick);
      if (t > 0 && t < demo.duration) {
        var line = el('div', 'gridline');
        line.style.left = pct(t);
        lanes.insertBefore(line, lanes.firstChild);
      }
    }
    // Hide block labels that would be cut off.
    lanes.querySelectorAll('.blk').forEach(function (node) {
      var lbl = node.querySelector('.lbl'), glyph = node.querySelector('.glyph');
      if (lbl) lbl.style.display = '';
      if (glyph) glyph.style.display = '';
      if (lbl && lbl.scrollWidth + (glyph ? 16 : 10) > node.clientWidth) lbl.style.display = 'none';
      if (glyph && glyph.offsetWidth + 6 > node.clientWidth) glyph.style.display = 'none';
    });
  }

  function buildEvents() {
    var demo = state.demo, T = state.T, list = $('events');
    list.textContent = '';
    $('scene-head').textContent = demo.scene_header;
    state.rows = demo.events.map(function (event) {
      event.cmd = JSON.parse(event.json).cmd;
      var li = el('li', 'ev');
      li.tabIndex = 0;
      li.setAttribute('role', 'button');
      var meta = el('div', 'ev-meta');
      meta.appendChild(el('span', 'id', '#' + event.id));
      meta.appendChild(el('span', 'times', T.issued + ' ' + clockFine(event.requested_at) + ' →'));
      meta.appendChild(el('span', 'times', event.start == null ? T.silent : T.heard + ' ' + clockFine(event.start)));
      meta.appendChild(el('span', 'chip c-current', T.current));
      meta.appendChild(el('span', 'chip c-sounding', T.sounding));
      meta.appendChild(el('span', 'chip c-waiting', T.waiting));
      var code = el('div', 'ev-code');
      code.innerHTML = highlight(event.json) + (event.id < demo.events.length - 1 ? ',' : '');
      li.appendChild(meta);
      li.appendChild(code);
      li.addEventListener('click', function () { seek(event.t); });
      li.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') { e.preventDefault(); seek(event.t); }
      });
      list.appendChild(li);
      return li;
    });
  }

  function eventStates(t) {
    var events = state.demo.events, current = -1;
    events.forEach(function (event) {
      if (event.start != null && event.start <= t && (current < 0 || event.start >= events[current].start)) current = event.id;
    });
    return events.map(function (event) {
      if (event.id === current) return 'current';
      if (event.requested_at <= t && (event.start == null || t < event.start)) return 'waiting';
      if (event.start != null && event.start <= t) return t < event.end ? 'sounding' : 'done';
      return '';
    });
  }

  function active(list, t) { return list.filter(function (row) { return row.start <= t && t < row.end; }); }

  function updateHead(t) {
    var T = state.T;
    var runs = active(state.runs, t), shots = active(state.demo.shots, t), lines = active(state.demo.lines, t);
    var sides = { L: null, R: null };
    runs.forEach(function (run) {
      if (run.side === 'both') { sides.L = sides.L || 'both'; sides.R = sides.R || 'both'; }
      else sides[run.side] = run.side;
    });
    var shotSides = {};
    shots.forEach(function (shot) { shotSides[shot.side] = true; if (shot.side === 'both') { shotSides.L = shotSides.R = true; } });
    ['L', 'R'].forEach(function (ear) {
      var mode = sides[ear] || (shotSides[ear] ? ear : null);
      $('glow-' + ear + '-bed').classList.toggle('on', mode === ear);
      $('glow-' + ear + '-both').classList.toggle('on', mode === 'both');
      $('ear-' + ear).setAttribute('class', 'ear' + (mode ? ' on-' + mode : ''));
      $('shot-' + ear).classList.toggle('on', !!shotSides[ear]);
    });
    var dot = $('voice-dot'), line = lines[0];
    if (line) {
      var angle = function (side) { return side === 'L' ? 162 : side === 'R' ? 18 : 90; };
      var deg = angle(line.side);
      if (line.side === 'moving') {
        var k = Math.min(1, Math.max(0, (t - line.start) / line.move_s));
        deg = angle(line.from_side) + (angle(line.to_side) - angle(line.from_side)) * k;
      }
      var rad = deg * Math.PI / 180;
      dot.setAttribute('transform', 'translate(' + (110 + 72 * Math.cos(rad)).toFixed(1) + ' ' + (112 - 72 * Math.sin(rad)).toFixed(1) + ')');
    }
    dot.setAttribute('class', 'voice-dot' + (line ? ' on' : '') + (line && line.mode === 'insert' ? ' insert' : ''));

    // Text under the head.
    var action = $('now-action');
    action.textContent = '';
    runs.concat(shots).forEach(function (row, index) {
      if (index) action.appendChild(el('br'));
      if (shots.indexOf(row) >= 0) action.appendChild(el('span', null, '◆ '));
      else action.appendChild(el('span', 'swatch ' + row.side));
      action.appendChild(document.createTextNode(toolName(row.tool) + ' · ' + sideName(row.side)));
    });
    if (!action.childNodes.length) action.appendChild(el('span', 'muted', T.none));
    var voice = $('now-voice');
    if (!line) voice.innerHTML = '<span class="muted">' + T.none + '</span>';
    else if (line.side === 'moving') {
      voice.textContent = sideName(line.from_side) + ' → ' + sideName(line.to_side);
      if (t - line.start < line.move_s) voice.appendChild(el('span', 'nowrap', T.moving));
    }
    else voice.textContent = sideName(line.side) + (line.mode === 'insert' ? ' · ' + T.subInsert : '');
    return line;
  }

  function update(t) {
    var demo = state.demo, T = state.T;
    t = Math.min(Math.max(0, t), demo.duration);
    $('playhead').style.left = pct(t);
    if (!state.dragging || document.activeElement !== $('seek')) $('seek').value = t.toFixed(2);
    $('clock').textContent = clock(t) + ' / ' + clock(demo.duration);
    lanes.setAttribute('aria-valuenow', t.toFixed(1));
    lanes.setAttribute('aria-valuetext', clock(t));
    var line = updateHead(t);
    var states = eventStates(t);
    var waiting = [];
    states.forEach(function (name, index) {
      state.rows[index].className = 'ev' + (name ? ' ' + name : '');
      state.marks[index].classList.toggle('active', name === 'current' || name === 'waiting');
      if (name === 'waiting') waiting.push(describe(demo.events[index]));
    });
    var wait = $('now-waiting');
    wait.textContent = '';
    if (waiting.length) waiting.forEach(function (text, index) {
      if (index) wait.appendChild(el('br'));
      wait.appendChild(document.createTextNode(text));
    });
    else wait.appendChild(el('span', 'muted', T.none));
    var tag = $('sub-tag'), sub = $('sub-text');
    if (line) {
      tag.className = 'sub-tag chip';
      tag.textContent = line.mode === 'insert' ? T.subInsert : T.subQueue;
      sub.className = 'sub-text';
      sub.textContent = line.text;
      sub.lang = state.lang === 'zh' ? 'zh-CN' : 'en';
    } else {
      tag.className = 'sub-tag';
      tag.textContent = '';
      sub.className = 'sub-text idle';
      sub.textContent = T.subIdle;
    }
  }

  function tick() {
    update(audio.currentTime);
    state.raf = audio.paused ? 0 : requestAnimationFrame(tick);
  }

  function seek(t) {
    t = Math.min(Math.max(0, t), state.demo.duration);
    try { audio.currentTime = t; } catch (err) { /* metadata not loaded yet */ }
    update(t);
  }

  function setPlayLabel() {
    var playing = !audio.paused;
    $('play').classList.toggle('playing', playing);
    $('play').setAttribute('aria-label', playing ? state.T.pause : state.T.play);
  }

  function toggle() {
    if (audio.paused) {
      var promise = audio.play();
      if (promise && promise.catch) promise.catch(function () { setPlayLabel(); });
    } else audio.pause();
  }

  function setLang(lang) {
    if (!DATA.demos[lang] || lang === state.lang) return;
    var t = state.demo ? audio.currentTime : 0, wasPlaying = state.demo && !audio.paused;
    state.lang = lang;
    state.demo = DATA.demos[lang];
    state.T = TEXT[lang];
    state.runs = buildRuns(state.demo.beds);
    $('seek').max = String(state.demo.duration);
    applyText();
    buildLegend();
    buildTimeline();
    buildEvents();
    if (history.replaceState) history.replaceState(null, '', '#' + lang);
    audio.src = state.demo.audio;
    audio.addEventListener('loadedmetadata', function () {
      try { audio.currentTime = t; } catch (err) { /* ignore */ }
      if (wasPlaying) toggle();
    }, { once: true });
    audio.load();
    update(t);
  }

  function timeAt(clientX) {
    var box = lanes.getBoundingClientRect();
    return Math.min(1, Math.max(0, (clientX - box.left) / box.width)) * state.demo.duration;
  }

  // Wire up controls.
  document.querySelectorAll('.langs button').forEach(function (button) {
    button.addEventListener('click', function () { setLang(button.dataset.lang); });
  });
  $('play').addEventListener('click', toggle);
  $('seek').addEventListener('input', function () { state.dragging = true; seek(parseFloat(this.value)); });
  $('seek').addEventListener('change', function () { state.dragging = false; });
  lanes.addEventListener('pointerdown', function (e) {
    state.dragging = true;
    lanes.setPointerCapture(e.pointerId);
    seek(timeAt(e.clientX));
  });
  lanes.addEventListener('pointermove', function (e) { if (state.dragging && lanes.hasPointerCapture(e.pointerId)) seek(timeAt(e.clientX)); });
  ['pointerup', 'pointercancel'].forEach(function (name) {
    lanes.addEventListener(name, function () { state.dragging = false; });
  });
  audio.addEventListener('play', function () { setPlayLabel(); if (!state.raf) state.raf = requestAnimationFrame(tick); });
  audio.addEventListener('pause', function () { setPlayLabel(); update(audio.currentTime); });
  audio.addEventListener('ended', function () { setPlayLabel(); update(state.demo.duration); });
  audio.addEventListener('seeked', function () { if (audio.paused) update(audio.currentTime); });
  document.addEventListener('keydown', function (e) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    var onRange = e.target === $('seek');
    if (e.key === ' ' || e.code === 'Space') {
      e.preventDefault();
      if (!e.repeat) toggle();
    } else if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !onRange) {
      e.preventDefault();
      seek(audio.currentTime + (e.key === 'ArrowLeft' ? -5 : 5));
    }
  });
  // Buttons fire click on Space keyup; the keydown handler above already toggled.
  document.addEventListener('keyup', function (e) { if (e.key === ' ' || e.code === 'Space') e.preventDefault(); });
  var resizeTimer = 0;
  window.addEventListener('resize', function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(layoutAxis, 80);
  });

  var hash = location.hash.replace('#', '');
  var prefersZh = (navigator.languages || [navigator.language || '']).some(function (code) { return /^zh/i.test(code); });
  setLang(DATA.demos[hash] ? hash : prefersZh ? 'zh' : 'en');
})();
