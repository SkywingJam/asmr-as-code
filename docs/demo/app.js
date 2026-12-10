// Playback page: the scene JSON, a top-down head and a vertical timeline, all following the <audio> element.
(function () {
  'use strict';
  var DATA = window.ASMR_DEMO;
  var REPO = 'https://github.com/SkywingJam/asmr-as-code';
  var GAP_BRIDGE = 1.0;   // s: an automatic continuation closer than this reads as one run
  var WINDOW_S = 30;      // s of timeline visible at once
  var NOW_AT = 1 / 3;     // where "now" sits in the timeline view
  var SVG_NS = 'http://www.w3.org/2000/svg';
  var STILL = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  var TEXT = {
    zh: {
      tagline: '用 JSON 编排 ASMR，实时混音，HLS 推流',
      phones: '请戴耳机',
      video: '视频介绍（B 站）',
      intro: '一场 90 秒 ASMR 的回放。整场由一份编排 JSON 决定：几秒换什么工具、在哪只耳朵、什么时候说话。音频由引擎离线渲染，头部、时间线和高亮的那条命令都跟着音频走。',
      stageTitle: '声音在哪',
      headDesc: '俯视的头部：哪只耳朵有音效，哪边发光；人声是耳边的光点，换边时沿脸前的弧线移过去；吐气时那只耳朵外有几缕气流。',
      earL: '左耳 L', earR: '右耳 R', topView: '俯视',
      flowTitle: '时间线', flowHint: '点一下跳转，拖动或滚轮翻看',
      sideL: '左耳 L', sideR: '右耳 R',
      legendL: '左耳', legendR: '右耳', legendBoth: '双耳', legendQueue: '排队的话', legendInsert: '插话', legendBreath: '吐气', legendMove: '人声换边',
      sceneTitle: '编排',
      ruleNote: '“正在执行”按实际出声的时间算，不是 JSON 里的 t。点一条跳到它的 t。',
      fold: '收起', unfold: '展开',
      credit: '声音由 <a href="' + REPO + '">asmr-as-code</a> 引擎渲染，素材出处见 <a href="' + REPO + '/blob/main/ASSETS.md">ASSETS.md</a>。人声：Kokoro-82M（{voice}）；音效：MTO KN 的片段。',
      keys: '键盘：空格 播放/暂停，← → 前后 5 秒。',
      current: '▶ 正在执行', sounding: '发声中', waiting: '排队中',
      issued: '下达', heard: '出声', silent: '无声音',
      sides: { L: '左耳', R: '右耳', both: '双耳' },
      chips: { L: 'L', R: 'R', both: '双耳' },
      kStart: '开始', kTool: '换工具', kSide: '换边', kBoth: '换工具 · 换边', kStop: '停下',
      none: '—', subIdle: '（此刻没有人声）', subQueue: '排队的话', subInsert: '插话', moving: '移动中',
      nowSound: '音效', nowVoice: '人声', nowQueued: '排队中', colon: '：', semi: '；',
      say: '说一句', bedTo: '换到{tool} · {side}', stop: '停下', side: '换边', resume: '继续', end: '结束',
      withSay: '，带一句话', withBreath: '，再吐一口气',
      play: '播放', pause: '暂停', title: 'asmr-as-code · 演示回放'
    },
    en: {
      tagline: 'ASMR as code: JSON orchestration, live mixing, HLS streaming',
      phones: 'Wear headphones',
      video: 'Video intro (Bilibili, Chinese)',
      intro: 'A 90-second ASMR session, played back. One scene JSON decides all of it: which tool at which second, on which ear, and when to speak. The engine rendered the audio offline; the head, the timeline and the highlighted command follow the audio.',
      stageTitle: 'Where the sound is',
      headDesc: 'Head seen from above: an ear glows while a sound plays there; the voice is a light by the ear and travels along the arc in front of the face when it changes sides; a breath shows as a few puffs by that ear.',
      earL: 'Left L', earR: 'Right R', topView: 'top view',
      flowTitle: 'Timeline', flowHint: 'Click to jump; drag or scroll to look around',
      sideL: 'Left', sideR: 'Right',
      legendL: 'Left', legendR: 'Right', legendBoth: 'Both', legendQueue: 'Queued line', legendInsert: 'Inserted', legendBreath: 'Breath', legendMove: 'Voice moves across',
      sceneTitle: 'Scene',
      ruleNote: '"Running" uses the time the sound actually started, not t in the JSON. Click one to jump to its t.',
      fold: 'Hide', unfold: 'Show',
      credit: 'Audio rendered by the <a href="' + REPO + '">asmr-as-code</a> engine; asset sources in <a href="' + REPO + '/blob/main/ASSETS.md">ASSETS.md</a>. Voice: Kokoro-82M ({voice}); sound clips: MTO KN.',
      keys: 'Keys: Space play/pause, ← → back/forward 5 s.',
      current: '▶ Running', sounding: 'Sounding', waiting: 'Queued',
      issued: 'sent', heard: 'heard', silent: 'no sound',
      sides: { L: 'left ear', R: 'right ear', both: 'both ears' },
      chips: { L: 'L', R: 'R', both: 'both' },
      kStart: 'start', kTool: 'new tool', kSide: 'other side', kBoth: 'new tool, other side', kStop: 'stop',
      none: '—', subIdle: '(no voice right now)', subQueue: 'Queued line', subInsert: 'Inserted', moving: 'moving',
      nowSound: 'Sound', nowVoice: 'Voice', nowQueued: 'Queued', colon: ': ', semi: '; ',
      say: 'say a line', bedTo: 'switch to {tool}, {side}', stop: 'stop', side: 'change sides', resume: 'resume', end: 'end',
      withSay: ', with a line', withBreath: ', then a breath',
      play: 'Play', pause: 'Pause', title: 'asmr-as-code · demo playback'
    }
  };

  var $ = function (id) { return document.getElementById(id); };
  var audio = $('audio'), view = $('flow'), track = $('track'), editor = $('editor');
  var state = {
    lang: null, demo: null, T: null, runs: [], items: [], groups: [], groupState: [],
    pps: 20, nowY: 100, raf: 0, lastT: 0, glideTimer: 0,
    browse: { dy: 0, dragging: false, moved: false, y0: 0, dy0: 0, timer: 0, id: null },
    codeKey: '', codeHold: 0
  };

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }
  function svg(tag, attrs) {
    var node = document.createElementNS(SVG_NS, tag);
    for (var key in attrs) node.setAttribute(key, attrs[key]);
    return node;
  }
  function clock(t) {
    t = Math.max(0, t);
    var m = Math.floor(t / 60), s = Math.floor(t % 60);
    return m + ':' + (s < 10 ? '0' : '') + s;
  }
  function clockFine(t) {
    t = Math.max(0, t);
    var m = Math.floor(t / 60), s = (t - 60 * m).toFixed(1);
    return m + ':' + (s < 10 ? '0' : '') + s;
  }
  function toolName(tool) {
    var row = state.demo.tools[tool];
    return row ? row[state.lang] : tool;
  }
  function sideName(side) { return state.T.sides[side] || side; }
  function chip(side) { return state.T.chips[side] || side; }
  function fill(template, values) {
    return template.replace(/\{(\w+)\}/g, function (_, key) { return values[key]; });
  }
  function clamp(x, lo, hi) { return Math.min(hi, Math.max(lo, x)); }
  function active(list, t) { return list.filter(function (row) { return row.start <= t && t < row.end; }); }

  // JSON syntax colouring for one line (input is our own data, escaped first).
  function highlight(json) {
    var esc = json.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    return esc.replace(/("(?:\\.|[^"\\])*")(\s*:)?|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|\b(true|false|null)\b|([{}\[\],])/g,
      function (all, str, colon, num, lit, punct) {
        if (str) return '<span class="' + (colon ? 'k' : 's') + '">' + str + '</span>' + (colon || '');
        if (num) return '<span class="n">' + num + '</span>';
        if (lit) return '<span class="l">' + lit + '</span>';
        return '<span class="p">' + punct + '</span>';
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

  // Merge each bed with its automatic continuations so labels and the head do not flicker in the gaps.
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
    var rule = $('rule');
    rule.textContent = '';
    [['current', T.current], ['sounding', T.sounding], ['waiting', T.waiting]].forEach(function (item) {
      var span = el('span', 'smp-item');
      span.appendChild(el('span', 'smp ' + item[0]));
      span.appendChild(document.createTextNode(item[1]));
      rule.appendChild(span);
    });
    rule.appendChild(el('span', 'rule-note', T.ruleNote));
    var legend = $('legend');
    legend.textContent = '';
    [['bar L', T.legendL + ' L'], ['bar R', T.legendR + ' R'], ['bar both', T.legendBoth],
     ['bub queue', T.legendQueue], ['bub insert', '◇ ' + T.legendInsert], ['puff', T.legendBreath], ['move', T.legendMove]].forEach(function (item) {
      var li = el('li');
      var key = el('span', 'key ' + item[0]);
      if (item[0] === 'puff') key.appendChild(puffIcon());
      if (item[0] === 'move') key.appendChild(moveIcon());
      li.appendChild(key);
      li.appendChild(el('span', null, item[1]));
      legend.appendChild(li);
    });
    setFoldLabel();
    setPlayLabel();
  }

  function puffIcon() {
    var icon = svg('svg', { viewBox: '0 0 16 12', 'aria-hidden': 'true', 'class': 'puff-icon' });
    ['M1 3 q3 -2.5 6 0 t6 0', 'M3 6.5 q3 -2.5 6 0 t6 0', 'M1 10 q3 -2.5 6 0 t6 0'].forEach(function (d) {
      icon.appendChild(svg('path', { d: d }));
    });
    return icon;
  }

  // ---------- Scene JSON, laid out like the file on disk ----------

  function buildEditor() {
    var demo = state.demo, T = state.T;
    editor.textContent = '';
    var head = JSON.parse(demo.scene_header + ']}');
    var top = JSON.stringify(head, null, 2).split('\n');
    top[top.length - 2] = top[top.length - 2].replace('[]', '[');
    top.pop();
    var lineNo = 0;
    function addLine(parent, text) {
      lineNo += 1;
      var row = el('div', 'ln');
      row.appendChild(el('span', 'num', String(lineNo)));
      var code = el('span', 'lc');
      var indent = text.length - text.replace(/^ +/, '').length;
      code.style.paddingLeft = (indent + 2) + 'ch';
      code.innerHTML = highlight(text.slice(indent));
      row.appendChild(code);
      parent.appendChild(row);
      return row;
    }
    top.forEach(function (text) { addLine(editor, text); });
    state.groups = demo.events.map(function (event, index) {
      event.cmd = JSON.parse(event.json).cmd;
      var group = el('div', 'ev');
      group.tabIndex = 0;
      group.setAttribute('role', 'button');
      group.dataset.id = event.id;
      var text = JSON.stringify(JSON.parse(event.json), null, 2).split('\n').map(function (line) { return '    ' + line; });
      if (index < demo.events.length - 1) text[text.length - 1] += ',';
      text.forEach(function (line, k) {
        var row = addLine(group, line);
        if (k) return;
        var meta = el('span', 'ev-meta');
        meta.appendChild(el('b', null, '#' + event.id));
        meta.appendChild(document.createTextNode(' ' + T.issued + ' ' + clockFine(event.requested_at) + ' → ' +
          (event.start == null ? T.silent : T.heard + ' ' + clockFine(event.start))));
        row.querySelector('.lc').appendChild(meta);
        row.appendChild(el('span', 'tag'));
      });
      group.title = describe(event);
      group.addEventListener('click', function () { seek(event.t); });
      group.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') { e.preventDefault(); seek(event.t); }
      });
      editor.appendChild(group);
      return group;
    });
    addLine(editor, '  ]');
    addLine(editor, '}');
    state.groupState = state.groups.map(function () { return null; });
    state.codeKey = '';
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

  function updateEditor(t) {
    var T = state.T, states = eventStates(t), key = [];
    states.forEach(function (name, index) {
      if (name === 'current' || name === 'waiting') key.push(name[0] + index);
      if (state.groupState[index] === name) return;
      state.groupState[index] = name;
      var group = state.groups[index];
      group.className = 'ev' + (name ? ' ' + name : '');
      group.querySelector('.tag').textContent = T[name] || '';
    });
    key = key.join(' ');
    if (key !== state.codeKey) {
      var first = !state.codeKey;
      state.codeKey = key;
      if (Date.now() > state.codeHold) followCode(states, first);
    }
    return states;
  }

  // Keep the running command (and the queued one after it, if both fit) in view.
  function followCode(states, instant) {
    if (!editor.clientHeight) return;
    var current = states.indexOf('current'), waiting = states.lastIndexOf('waiting');
    var anchor = current >= 0 ? current : waiting;
    if (anchor < 0) return;
    var box = editor.getBoundingClientRect();
    var a = state.groups[anchor].getBoundingClientRect();
    var top = a.top - box.top + editor.scrollTop, bottom = top + a.height;
    if (waiting > anchor) {
      var w = state.groups[waiting].getBoundingClientRect();
      bottom = w.bottom - box.top + editor.scrollTop;
    }
    var room = editor.clientHeight;
    var target = bottom - top < room * 0.8 ? top - (room - (bottom - top)) * 0.3 : top - 8;
    target = clamp(target, 0, editor.scrollHeight - room);
    if (Math.abs(target - editor.scrollTop) < 2) return;
    editor.scrollTo({ top: target, behavior: instant ? 'auto' : 'smooth' });
  }

  // ---------- Vertical timeline ----------

  function item(node, start, end, kind) {
    node.dataset.t = start;
    track.appendChild(node);
    var row = { node: node, start: start, end: end, kind: kind, phase: '' };
    state.items.push(row);
    return row;
  }

  function moveIcon() {
    var icon = svg('svg', { viewBox: '0 0 22 12', 'aria-hidden': 'true', 'class': 'move-icon' });
    icon.appendChild(svg('path', { d: 'M2 2 L18 9' }));
    icon.appendChild(svg('path', { 'class': 'head', d: 'M12.5 9.6 L19.5 9.6 L15.2 4.2' }));
    return icon;
  }

  function buildFlow() {
    var demo = state.demo, T = state.T, runs = state.runs;
    state.items = [];
    track.textContent = '';
    var axis = el('div', 'axis');
    axis.id = 'axis';
    track.appendChild(axis);
    state.axis = axis;
    for (var t = 0; t <= demo.duration + 1e-6; t += 5) {
      var dot = el('div', 'tick' + (t % 10 === 0 ? ' major' : ''));
      dot.dataset.at = t;
      track.appendChild(dot);
      if (t % 10 === 0) {
        var label = el('div', 'tick-label', clock(t));
        label.dataset.at = t;
        track.appendChild(label);
      }
    }
    // Left of the line is the left ear, right of it the right ear. Bars and brackets sit next to the line, labels and bubbles outside.
    demo.beds.forEach(function (bed) {
      var bar = el('div', 'bar ' + bed.side);
      bar.title = toolName(bed.tool) + ' · ' + sideName(bed.side) + ' · ' + clockFine(bed.start) + '–' + clockFine(bed.end);
      item(bar, bed.start, bed.end, 'bar').side = bed.side;
    });
    // A run ends in a stop when a stop command ran before the next run (or there is no next run).
    function stopped(run, next) {
      if (!next) return true;
      return demo.events.some(function (event) {
        return event.op === 'stop' && event.executed_at != null && event.executed_at >= run.start && event.executed_at < next.start;
      });
    }
    runs.forEach(function (run, index) {
      var prev = runs[index - 1], next = runs[index + 1];
      var fresh = !prev || stopped(prev, run);
      var kind = fresh ? T.kStart : prev.tool !== run.tool && prev.side !== run.side ? T.kBoth :
        prev.side !== run.side ? T.kSide : T.kTool;
      var label = el('div', 'lab run ' + run.side);
      var line = el('span', 'lab-main');
      line.appendChild(el('span', 'tool', toolName(run.tool)));
      line.appendChild(el('span', 'ear-chip ' + run.side, chip(run.side)));
      label.appendChild(line);
      label.appendChild(el('span', 'kind', kind));
      label.title = toolName(run.tool) + ' · ' + sideName(run.side) + ' · ' + clockFine(run.start) + '–' + clockFine(run.end);
      var r = item(label, run.start, run.end, 'label');
      r.y = run.start;
      r.side = run.side;
      r.sticky = true;
      var mark = el('div', 'mk ' + run.side + ' ' + (fresh ? 'start' : 'change'));
      item(mark, run.start, run.end, 'mark').y = run.start;
      if (stopped(run, next)) {
        var stop = el('div', 'lab stop ' + run.side, '■ ' + T.kStop);
        stop.title = T.kStop + ' · ' + clockFine(run.end);
        var s = item(stop, run.end, run.end + 0.01, 'label');
        s.y = run.end;
        s.side = run.side;
        s.after = true;
        var stopMark = el('div', 'mk stop ' + run.side);
        item(stopMark, run.end, run.end + 0.01, 'mark').y = run.end;
      }
    });
    // Voice: a bracket for how long it sounds, next to the sound bars, and a bubble with the line on the outside of its ear.
    demo.lines.forEach(function (line) {
      var side = line.side === 'moving' ? line.from_side : line.side;
      var bracket = el('div', 'vbr ' + line.mode + ' ' + side);
      item(bracket, line.start, line.end, 'vbr');
      var bubble = el('div', 'bubble ' + line.mode + ' ' + side + (line.side === 'moving' ? ' moving' : ''));
      var meta = el('span', 'b-meta');
      var where = line.side === 'moving' ? line.from_side + ' → ' + line.to_side + ' · ' : '';
      meta.textContent = (line.mode === 'insert' ? '◇ ' + T.subInsert + ' · ' : '') + where + clockFine(line.start);
      bubble.appendChild(meta);
      bubble.appendChild(el('span', 'b-text', line.text));
      bubble.lang = state.lang === 'zh' ? 'zh-CN' : 'en';
      bubble.title = line.text + '\n#' + line.event_id + ' · ' + sideName(side) + ' · ' + clockFine(line.start) + '–' + clockFine(line.end);
      var b = item(bubble, line.start, line.end, 'bubble');
      b.y = line.start;
      b.side = side;
      if (line.side === 'moving') {
        // An arrow from the bubble across the line to the other ear, over the time the voice travels.
        var arrow = svg('svg', { 'class': 'mv-arrow', 'aria-hidden': 'true' });
        arrow.appendChild(svg('path', { 'class': 'shaft' }));
        arrow.appendChild(svg('path', { 'class': 'tip' }));
        arrow.dataset.t = line.start;
        track.appendChild(arrow);
        var a = { node: arrow, start: line.start, end: line.end, kind: 'arrow', phase: '', from: b, to: line.to_side, move: line.move_s || 0 };
        state.items.push(a);
      }
    });
    demo.shots.forEach(function (shot) {
      item(el('div', 'vbr shot ' + shot.side), shot.start, shot.end, 'vbr');
      var mark = el('div', 'bubble shot ' + shot.side);
      mark.appendChild(puffIcon());
      mark.appendChild(el('span', null, toolName(shot.tool) + ' · ' + chip(shot.side)));
      mark.title = toolName(shot.tool) + ' · ' + sideName(shot.side) + ' · ' + clockFine(shot.start) + '–' + clockFine(shot.end);
      var r = item(mark, shot.start, shot.end, 'bubble');
      r.y = shot.start;
      r.side = shot.side;
    });
    layoutFlow();
  }

  // The half of the timeline a label or bubble goes in: both ears on the right.
  function lane(side) { return side === 'L' ? 'L' : 'R'; }

  var GUTTER = 42;   // px on the left of the timeline for the clock labels
  var INNER = 24;    // px from the line to the sound labels, outside the sound bars and voice brackets
  var OUTER = 10;    // px from the edge to the voice bubbles

  // Place everything for the current view size; stack labels and bubbles so none overlap.
  function layoutFlow() {
    var demo = state.demo, height = view.clientHeight || 400, width = view.clientWidth || 300;
    state.pps = clamp(height / WINDOW_S, 8, 40);
    state.nowY = Math.round(height * NOW_AT);
    var pps = state.pps, ax = Math.round(GUTTER + (width - GUTTER) / 2);
    state.ax = ax;
    view.parentNode.style.setProperty('--axis', ax + 'px');
    view.parentNode.style.setProperty('--gutter', GUTTER + 'px');
    $('nowline').style.top = state.nowY + 'px';
    track.style.height = (demo.duration * pps) + 'px';
    state.axis.style.height = (demo.duration * pps) + 'px';
    track.querySelectorAll('[data-at]').forEach(function (node) { node.style.top = (node.dataset.at * pps) + 'px'; });
    var half = { L: ax - INNER - GUTTER - OUTER, R: width - OUTER - ax - INNER };
    var labelMax = Math.round(Math.min(118, Math.min(half.L, half.R) * 0.55));
    var byY = function (a, b) { return (a.y != null ? a.y : a.start) - (b.y != null ? b.y : b.start); };
    var labels = [], bubbles = [];
    state.items.forEach(function (row) {
      var top = row.start * pps;
      if (row.kind === 'bar' || row.kind === 'vbr') {
        row.node.style.top = top + 'px';
        row.node.style.height = Math.max(2, (row.end - row.start) * pps) + 'px';
      } else if (row.kind === 'mark') {
        row.node.style.top = (row.y * pps) + 'px';
      } else if (row.kind === 'label') labels.push(row);
      else if (row.kind === 'bubble') bubbles.push(row);
    });
    // Sound labels: outside the bars and brackets on their side; a both-ears label goes on the right.
    var low = { L: -Infinity, R: -Infinity };
    labels.sort(byY).forEach(function (row) {
      var s = row.node.style, side = lane(row.side);
      s.left = s.right = '';
      s.maxWidth = labelMax + 'px';
      if (side === 'L') s.right = (width - ax + INNER) + 'px';
      else s.left = (ax + INNER) + 'px';
      row.width = row.node.offsetWidth;
      row.height = row.node.offsetHeight;
      var y = Math.max(row.y * pps - 7, low[side] + 6);
      s.top = y + 'px';
      row.top = y;
      low[side] = y + row.height;
    });
    // A pinned run label stops above the next label on its side.
    labels.forEach(function (row, i) {
      var below = Infinity;
      for (var j = i + 1; j < labels.length; j++) {
        if (lane(labels[j].side) === lane(row.side)) { below = labels[j].top; break; }
      }
      row.limit = row.sticky ? Math.max(0, Math.min(row.end * pps, below) - row.height - 6 - row.top) : 0;
      row.shift = null;
    });
    // Room a bubble must leave next to the line: labels on its side at the height it covers.
    function reserved(side, top, bottom) {
      var room = 0;
      labels.forEach(function (l) {
        if (lane(l.side) !== side) return;
        if (l.top < bottom + 4 && l.top + l.height > top - 4) {
          room = Math.max(room, l.width);
        }
      });
      return room ? room + 8 : 0;
    }
    var lowB = { L: -Infinity, R: -Infinity };
    bubbles.sort(byY).forEach(function (row) {
      var s = row.node.style, side = row.side === 'R' ? 'R' : 'L';
      s.left = s.right = '';
      if (side === 'L') s.left = (GUTTER + OUTER) + 'px'; else s.right = OUTER + 'px';
      row.node.classList.remove('open', 'cut');
      var y = Math.max(row.y * pps - 6, lowB[side] + 6), room = 0, h;
      for (var pass = 0; pass < 3; pass++) {
        s.maxWidth = Math.max(64, half[side] - room) + 'px';
        h = row.node.offsetHeight;
        var next = reserved(side, y, y + h);
        if (next === room) break;
        room = Math.max(room, next);
      }
      s.top = y + 'px';
      row.node.dataset.fit = s.maxWidth;
      row.node.dataset.full = half[side] + 'px';
      row.top = y;
      row.height = h;
      lowB[side] = y + h;
      var text = row.node.querySelector('.b-text');
      row.node.classList.toggle('cut', !!text && text.scrollHeight > text.clientHeight + 1);
      row.width = row.node.offsetWidth;
    });
    // A pinned label steps aside (up and out of view) for a bubble below it that reaches into its place.
    labels.forEach(function (l) {
      l.blockers = [];
      if (!l.sticky) return;
      var lx0 = l.node.offsetLeft, lx1 = lx0 + l.width;
      bubbles.forEach(function (b) {
        if (lane(b.side) !== lane(l.side)) return;
        var bx0 = b.node.offsetLeft, bx1 = bx0 + b.width;
        if (bx1 + 4 > lx0 && lx1 + 4 > bx0 && b.top >= l.top + l.height) l.blockers.push(b);
      });
    });
    // The arrow of a line that changes sides: from its bubble across the line, landing on the other ear's side.
    state.items.forEach(function (row) {
      if (row.kind !== 'arrow') return;
      var b = row.from, rightward = row.to === 'R';
      var bw = b.node.offsetWidth;
      var x0 = rightward ? GUTTER + OUTER + bw + 3 : width - OUTER - bw - 3;
      var y0 = b.top + Math.min(b.height - 4, 16);
      var x1 = rightward ? width - OUTER - 6 : GUTTER + OUTER + 6;
      var y1 = Math.max(y0 + 14, (row.start + row.move) * pps);
      var left = Math.min(x0, x1) - 8, top = y0 - 8;
      var w = Math.abs(x1 - x0) + 16, hh = y1 - y0 + 16;
      var n = row.node;
      n.setAttribute('width', w); n.setAttribute('height', hh);
      n.setAttribute('viewBox', '0 0 ' + w + ' ' + hh);
      n.style.left = left + 'px'; n.style.top = top + 'px';
      var ax0 = x0 - left, ay0 = 8, ax1 = x1 - left, ay1 = hh - 8;
      n.firstChild.setAttribute('d', 'M' + ax0 + ' ' + ay0 + ' L' + ax1 + ' ' + ay1);
      var ang = Math.atan2(ay1 - ay0, ax1 - ax0), k = 8;
      var p = function (da) { return (ax1 - k * Math.cos(ang + da)).toFixed(1) + ' ' + (ay1 - k * Math.sin(ang + da)).toFixed(1); };
      n.lastChild.setAttribute('d', 'M' + p(0.45) + ' L' + ax1 + ' ' + ay1 + ' L' + p(-0.45));
      row.seg = [x0, y0, x1, y1];
    });
  }

  function updateFlow(t) {
    var y = state.nowY - t * state.pps + state.browse.dy;
    track.style.transform = 'translate3d(0,' + y.toFixed(1) + 'px,0)';
    $('nowline').style.transform = 'translate3d(0,' + state.browse.dy.toFixed(1) + 'px,0)';
    $('nowclock').textContent = clockFine(t);
    // Time labels hide behind the clock on the "now" line.
    var nowAt = state.nowY + state.browse.dy;
    track.querySelectorAll('.tick-label').forEach(function (label) {
      label.classList.toggle('hidden', Math.abs(label.dataset.at * state.pps + y - nowAt) < 14);
    });
    var pinAt = 12 - y; // track coordinate of the top of the view, plus a margin
    state.items.forEach(function (row) {
      if (row.sticky) {
        // The label of a sound that is still playing stays at the top until the sound ends.
        var shift = Math.max(0, Math.min(pinAt - row.top, row.limit));
        row.blockers.forEach(function (b) {
          var y = row.top + shift;
          if (y + row.height + 6 > b.top && y < b.top + b.height + 6) shift = b.top - row.height - 6 - row.top;
        });
        shift = Math.max(0, shift);
        if (shift !== row.shift) {
          row.node.style.transform = shift ? 'translateY(' + shift.toFixed(1) + 'px)' : '';
          row.node.classList.toggle('pinned', shift > 0);
          row.shift = shift;
        }
      }
      var phase = t >= row.end ? 'past' : t >= row.start ? 'on' : 'next';
      if (row.kind === 'mark' || row.kind === 'label') phase = t >= row.start ? (t < row.end ? 'on' : 'past') : 'next';
      if (phase !== row.phase) {
        row.node.classList.remove('past', 'on', 'next');
        row.node.classList.add(phase);
        row.phase = phase;
      }
    });
  }

  function glide() {
    view.classList.add('glide');
    clearTimeout(state.glideTimer);
    state.glideTimer = setTimeout(function () { view.classList.remove('glide'); }, 420);
  }

  function endBrowse(delay) {
    clearTimeout(state.browse.timer);
    state.browse.timer = setTimeout(function () {
      if (state.browse.dragging) return;
      glide();
      state.browse.dy = 0;
      view.classList.remove('browsing');
      update(audio.currentTime);
    }, delay);
  }

  function setBrowse(dy) {
    var t = audio.currentTime, pps = state.pps;
    // Keep the view between the start and the end of the session.
    state.browse.dy = clamp(dy, (t - state.demo.duration) * pps, t * pps);
    view.classList.add('browsing');
    update(t);
  }

  function timeAtY(clientY) {
    var box = view.getBoundingClientRect();
    return (clientY - box.top - state.nowY - state.browse.dy) / state.pps + audio.currentTime;
  }

  // ---------- Head ----------

  var ANGLE = { L: 148, R: 32, both: 90 };
  var C = { x: 200, y: 200, r: 124 };
  var EAR = { L: { x: 114, dir: -1 }, R: { x: 286, dir: 1 } };
  function onArc(deg, r) {
    var rad = deg * Math.PI / 180;
    return { x: C.x + (r || C.r) * Math.cos(rad), y: C.y - (r || C.r) * Math.sin(rad) };
  }
  function earArc(ear, r) {
    var e = EAR[ear], a0 = 28 * Math.PI / 180;
    var x = e.x + e.dir * r * Math.cos(a0), y1 = C.y - r * Math.sin(a0), y2 = C.y + r * Math.sin(a0);
    return 'M ' + x.toFixed(1) + ' ' + y1.toFixed(1) + ' A ' + r.toFixed(1) + ' ' + r.toFixed(1) + ' 0 0 ' +
      (e.dir > 0 ? 1 : 0) + ' ' + x.toFixed(1) + ' ' + y2.toFixed(1);
  }

  function updateHead(t) {
    var runs = active(state.runs, t), shots = active(state.demo.shots, t), lines = active(state.demo.lines, t);
    var modes = { L: null, R: null }, shotOn = { L: null, R: null };
    runs.forEach(function (run) {
      if (run.side === 'both') { modes.L = modes.L || 'both'; modes.R = modes.R || 'both'; }
      else modes[run.side] = run.side;
    });
    shots.forEach(function (shot) {
      if (shot.side === 'both') { shotOn.L = shotOn.R = shot; } else shotOn[shot.side] = shot;
    });
    ['L', 'R'].forEach(function (ear) {
      var mode = modes[ear], shot = shotOn[ear];
      var glow = $('glow-' + ear);
      glow.setAttribute('fill', 'url(#g-' + (mode || ear) + ')');
      var level = mode ? 0.82 + 0.18 * Math.sin(t * 2.1 + (ear === 'R' ? 1.3 : 0)) : shot ? 0.45 : 0;
      glow.style.opacity = level.toFixed(3);
      $('ear-' + ear).setAttribute('class', 'ear' + (mode ? ' on ' + mode : shot ? ' on ' + ear : ''));
      $('ear-label-' + ear).setAttribute('class', 'ear-label' + (mode || shot ? ' on' : ''));
      // Sound: three arcs drifting outward from the ear.
      var waves = $('waves-' + ear);
      waves.setAttribute('class', 'waves ' + (mode || ear) + (mode ? ' on' : ''));
      Array.prototype.forEach.call(waves.children, function (path, i) {
        var k = STILL ? 0.2 + i / 3 : ((t * 0.7) + i / 3) % 1;
        path.setAttribute('d', earArc(ear, 26 + 40 * k));
        path.style.opacity = mode ? (Math.sin(Math.PI * k) * 0.9).toFixed(3) : 0;
      });
      // Breath: puffs leaving the ear.
      var puff = $('puff-' + ear), e = EAR[ear];
      puff.setAttribute('class', 'puff' + (shot ? ' on' : ''));
      Array.prototype.forEach.call(puff.children, function (path, i) {
        if (!shot) { path.style.opacity = 0; return; }
        var age = t - shot.start, k = STILL ? 0.2 + i / 4 : ((age * 0.9) + i / 3) % 1;
        var env = Math.min(1, age / 0.4, (shot.end - t) / 0.6);
        var x = e.x + e.dir * (16 + 50 * k), y = C.y + (i - 1) * 15 + (i === 1 ? 0 : (i - 1) * 6 * k);
        path.setAttribute('d', 'M ' + x.toFixed(1) + ' ' + y.toFixed(1) + ' q ' + (e.dir * 6) + ' -5 ' + (e.dir * 12) + ' 0 t ' + (e.dir * 12) + ' 0');
        path.style.opacity = (Math.sin(Math.PI * k) * env).toFixed(3);
      });
    });
    var voice = $('voice'), line = lines[0], trail = $('trail');
    trail.setAttribute('d', '');
    if (line) {
      var deg = ANGLE[line.side] != null ? ANGLE[line.side] : 90;
      if (line.side === 'moving') {
        var k = clamp((t - line.start) / line.move_s, 0, 1);
        k = k * k * (3 - 2 * k);
        var a0 = ANGLE[line.from_side], a1 = ANGLE[line.to_side];
        deg = a0 + (a1 - a0) * k;
        if (k > 0.01) {
          var p0 = onArc(a0), p1 = onArc(deg);
          trail.setAttribute('d', 'M ' + p0.x.toFixed(1) + ' ' + p0.y.toFixed(1) + ' A ' + C.r + ' ' + C.r + ' 0 0 ' +
            (a1 < a0 ? 1 : 0) + ' ' + p1.x.toFixed(1) + ' ' + p1.y.toFixed(1));
        }
      }
      var p = onArc(deg);
      voice.setAttribute('transform', 'translate(' + p.x.toFixed(1) + ' ' + p.y.toFixed(1) + ')');
      var rk = STILL ? 0.3 : ((t - line.start) * 1.2) % 1;
      $('ripple').setAttribute('r', (8 + 16 * rk).toFixed(1));
      $('ripple').style.opacity = (0.8 * (1 - rk)).toFixed(3);
    }
    voice.setAttribute('class', 'voice' + (line ? ' on ' + line.mode : ''));
    return { runs: runs, shots: shots, line: line };
  }

  function updateText(t, now, states) {
    var T = state.T, demo = state.demo, box = $('now');
    box.textContent = '';
    var sound = el('span', 'now-part');
    sound.appendChild(el('span', 'now-key', T.nowSound));
    if (!now.runs.length && !now.shots.length) sound.appendChild(el('span', 'muted', T.none));
    now.runs.forEach(function (run) {
      var span = el('span', 'now-val');
      span.appendChild(el('span', 'swatch ' + run.side));
      span.appendChild(document.createTextNode(toolName(run.tool) + ' · ' + sideName(run.side)));
      sound.appendChild(span);
    });
    now.shots.forEach(function (shot) {
      var span = el('span', 'now-val');
      span.appendChild(puffIcon());
      span.appendChild(document.createTextNode(toolName(shot.tool) + ' · ' + sideName(shot.side)));
      sound.appendChild(span);
    });
    box.appendChild(sound);
    var voice = el('span', 'now-part');
    voice.appendChild(el('span', 'now-key', T.nowVoice));
    var line = now.line;
    if (!line) voice.appendChild(el('span', 'muted', T.none));
    else if (line.side === 'moving') {
      var moving = t - line.start < line.move_s;
      voice.appendChild(el('span', 'now-val', sideName(line.from_side) + ' → ' + sideName(line.to_side) + (moving ? ' · ' + T.moving : '')));
    } else voice.appendChild(el('span', 'now-val', sideName(line.side)));
    box.appendChild(voice);

    var queued = $('queued'), waiting = [];
    states.forEach(function (name, index) { if (name === 'waiting') waiting.push(describe(demo.events[index])); });
    queued.textContent = waiting.length ? T.nowQueued + T.colon + waiting.join(T.semi) : '';
    queued.classList.toggle('empty', !waiting.length);

    var tag = $('sub-tag'), sub = $('sub-text');
    if (line) {
      var where = line.side === 'moving' ? chip(line.from_side) + ' → ' + chip(line.to_side) : chip(line.side);
      tag.textContent = (line.mode === 'insert' ? '◇ ' + T.subInsert : '▮ ' + T.subQueue) + ' · ' + where;
      tag.className = 'sub-tag ' + line.mode;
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

  // ---------- Playback ----------

  function update(t) {
    var demo = state.demo;
    t = clamp(t, 0, demo.duration);
    if (Math.abs(t - state.lastT) > 1.5 && !state.browse.dragging) glide();
    state.lastT = t;
    if (document.activeElement !== $('seek') || !state.seeking) $('seek').value = t.toFixed(2);
    $('clock').textContent = clock(t) + ' / ' + clock(demo.duration);
    var now = updateHead(t);
    var states = updateEditor(t);
    updateText(t, now, states);
    updateFlow(t);
  }

  function tick() {
    update(audio.currentTime);
    state.raf = audio.paused ? 0 : requestAnimationFrame(tick);
  }

  function seek(t) {
    t = clamp(t, 0, state.demo.duration);
    try { audio.currentTime = t; } catch (err) { /* metadata not loaded yet */ }
    state.codeHold = 0;
    update(t);
  }

  function setPlayLabel() {
    var playing = !audio.paused;
    $('play').classList.toggle('playing', playing);
    $('play').setAttribute('aria-label', playing ? state.T.pause : state.T.play);
  }

  function setFoldLabel() {
    var open = $('fold').getAttribute('aria-expanded') === 'true';
    $('fold').textContent = open ? state.T.fold : state.T.unfold;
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
    buildEditor();
    buildFlow();
    if (history.replaceState) history.replaceState(null, '', '#' + lang);
    audio.src = state.demo.audio;
    audio.addEventListener('loadedmetadata', function () {
      try { audio.currentTime = t; } catch (err) { /* ignore */ }
      if (wasPlaying) toggle();
    }, { once: true });
    audio.load();
    state.lastT = t;
    update(t);
  }

  // ---------- Wiring ----------

  document.querySelectorAll('.langs button').forEach(function (button) {
    button.addEventListener('click', function () { setLang(button.dataset.lang); });
  });
  $('play').addEventListener('click', toggle);
  $('seek').addEventListener('input', function () { state.seeking = true; seek(parseFloat(this.value)); });
  $('seek').addEventListener('change', function () { state.seeking = false; });
  $('fold').addEventListener('click', function () {
    var open = this.getAttribute('aria-expanded') !== 'true';
    this.setAttribute('aria-expanded', String(open));
    $('code-col').classList.toggle('folded', !open);
    setFoldLabel();
    if (open) { state.codeKey = ''; update(audio.currentTime); }
  });
  // The reader scrolling the code pauses following for a while.
  ['wheel', 'touchmove'].forEach(function (name) {
    editor.addEventListener(name, function () { state.codeHold = Date.now() + 6000; }, { passive: true });
  });

  // Timeline: a click jumps; a drag or the wheel looks around, then the view returns to "now".
  view.addEventListener('pointerdown', function (e) {
    if (e.button !== 0) return;
    var b = state.browse;
    b.dragging = true; b.moved = false; b.y0 = e.clientY; b.dy0 = b.dy; b.id = e.pointerId;
    clearTimeout(b.timer);
  });
  view.addEventListener('pointermove', function (e) {
    var b = state.browse;
    if (!b.dragging || e.pointerId !== b.id) return;
    if (!b.moved && Math.abs(e.clientY - b.y0) < 5) return;
    if (!b.moved) { b.moved = true; try { view.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ } }
    setBrowse(b.dy0 + e.clientY - b.y0);
  });
  view.addEventListener('pointerup', function (e) {
    var b = state.browse;
    if (!b.dragging || e.pointerId !== b.id) return;
    b.dragging = false;
    if (!b.moved) {
      var target = e.target.closest && e.target.closest('[data-t]');
      var t = target && target.dataset.t != null && !target.classList.contains('tick') && !target.classList.contains('tick-label')
        ? parseFloat(target.dataset.t) : timeAtY(e.clientY);
      b.dy = 0;
      view.classList.remove('browsing');
      // A shortened bubble opens to its full line (and closes on the next tap).
      var bubble = e.target.closest && e.target.closest('.bubble');
      var setOpen = function (node, open) {
        node.classList.toggle('open', open);
        node.style.maxWidth = open ? node.dataset.full : node.dataset.fit;
      };
      track.querySelectorAll('.bubble.open').forEach(function (node) { if (node !== bubble) setOpen(node, false); });
      if (bubble && (bubble.classList.contains('cut') || bubble.classList.contains('open'))) setOpen(bubble, !bubble.classList.contains('open'));
      seek(t);
    } else endBrowse(250);
  });
  view.addEventListener('pointercancel', function () { state.browse.dragging = false; endBrowse(250); });
  view.addEventListener('wheel', function (e) {
    e.preventDefault();
    setBrowse(state.browse.dy - e.deltaY);
    endBrowse(1200);
  }, { passive: false });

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
    resizeTimer = setTimeout(function () { layoutFlow(); state.codeKey = ''; update(audio.currentTime); }, 80);
  });

  var hash = location.hash.replace('#', '');
  var prefersZh = (navigator.languages || [navigator.language || '']).some(function (code) { return /^zh/i.test(code); });
  setLang(DATA.demos[hash] ? hash : prefersZh ? 'zh' : 'en');
  // Fonts can change label heights after the first layout.
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { layoutFlow(); update(audio.currentTime); });
})();
