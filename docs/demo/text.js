/* Words in both languages. The Chinese body text is in index.html; here are its English versions (keyed by data-i18n) and the strings scripts need.
   ?lang=en or ?lang=zh picks a language, otherwise the last choice, then the browser's. */
(function () {
  const q = (location.search.match(/[?&]lang=(zh|en)/) || location.hash.match(/^#(zh|en)$/) || [])[1];
  let saved = null;
  try {
    if (q) localStorage.setItem('asmr-lang', q);
    saved = localStorage.getItem('asmr-lang');
  } catch (e) {}
  const lang =
    q || (saved === 'zh' || saved === 'en' ? saved : (navigator.languages || [navigator.language || '']).some(l => /^zh/i.test(l)) ? 'zh' : 'en');
  document.documentElement.lang = lang === 'zh' ? 'zh-Hans' : 'en';
  if (lang === 'en') document.documentElement.classList.add('wait');

  const WORDS = {
    zh: {
      tools: { swab: '棉签', brush: '小毛刷', bonten: '梵天', metal_pick: '耳挖', finger_massage: '手指', blow: '吹气' },
      purrOn: '呼噜声：开',
      purrOff: '呼噜声：关',
      go: '戴好耳机，开始',
      again: '接着折腾',
      blowTouch: '按住耳朵，慢慢吹',
      blowMouse: '按住鼠标，往耳朵里吹',
      fingers: '手指是两只耳朵一起揉的',
      other: '另一只也试试',
      twoFingers: '两根手指可以一边一个',
      press: '按住鼠标，会更使劲一点',
      startTouch: '手指按在耳朵上，慢慢蹭',
      startMouse: '棉签跟着你走，挪到耳朵上慢慢蹭',
      say: ['“帮我掏掏左边”', '“右边换小毛刷”', '“再轻一点”', '“陪我说说话”', '“两只耳朵一起揉”', '“困了”'],
      finishing: '等它做完手上这一下……',
      play: '从头放',
      stop: '停',
      loading: '等一下……',
      quote: ['“', '”'],
      rows: ['开场', '左耳，棉签', '插一句，棉签没停', '换到右耳，小毛刷', '停下，吹一口气', '两只耳朵一起揉', '收尾'],
      copy: '复制',
      copied: '好了',
      copyFail: '没复制上，手动选一下',
    },
    en: {
      tools: { swab: 'Swab', brush: 'Brush', bonten: 'Bonten', metal_pick: 'Pick', finger_massage: 'Fingers', blow: 'Blow' },
      purrOn: 'Purring: on',
      purrOff: 'Purring: off',
      go: 'Headphones on, start',
      again: 'Keep going',
      blowTouch: 'Hold an ear to blow gently',
      blowMouse: 'Hold the mouse button to blow',
      fingers: 'Fingers rub both ears at once',
      other: 'Try the other ear too',
      twoFingers: 'Two fingers can take one ear each',
      press: 'Hold the mouse button to press harder',
      startTouch: 'Put a finger on an ear and rub slowly',
      startMouse: 'The swab follows you. Rub an ear slowly',
      say: ['“Do my left ear”', '“Small brush, right side”', '“A bit softer”', '“Talk to me”', '“Rub both ears”', '“I’m sleepy”'],
      finishing: 'Letting it finish this stroke…',
      play: 'Play it all',
      stop: 'Stop',
      loading: 'One moment…',
      quote: ['“', '”'],
      rows: [
        'Opening',
        'Left ear, cotton swab',
        'A line slips in, the swab goes on',
        'Over to the right, small brush',
        'Stop, one soft breath',
        'Both ears, fingers',
        'Good night',
      ],
      copy: 'Copy',
      copied: 'Copied',
      copyFail: 'Could not copy, please select it',
    },
  };

  const EN = {
    desc: 'Write one command, hear it at your ear. Ear cleaning, brushes, massage and a voice, mixed live and sent to your headphones.',
    stageLabel: 'A ragdoll cat. Tools follow your hand, and the ear you touch is the ear that hears it. Scroll down and it follows written commands.',
    volume: 'Volume',
    stopAll: 'Stop',
    holding: 'In your hand',
    foot: '*Don’t try this at home. You’ll be hissed at.',
    both: 'Both ears',
    peek: 'Scroll down, see who it listens to',
    talkH: 'No hands needed, just say it',
    talk1:
      'As you rub its ears on the first screen, the small line under the cat keeps changing. That line is a command: which tool, which ear, and whether to say something.',
    talk2:
      'It works the other way round too: give the command and the sound starts by itself. You can write it, a program can, your AI can. Sounds and voice are mixed live and sent to your headphones. That is <span class="nb">ASMR as Code</span>.',
    ask: 'Try telling it:',
    canned: 'These lines are set up in advance. Your own AI would understand you and write the commands itself.',
    careH: 'It has a light touch',
    care1h: 'Finish the stroke, then switch',
    care1: 'Changing ears or tools never cuts a sound off halfway. It finishes, pauses, then starts again on a fresh stroke.',
    care2h: 'Gentler while someone talks',
    care2: 'The voice slips into a quiet moment. The tool turns itself down, then comes back.',
    care3h: 'Words land right at your ear',
    care3: 'Left, right, or straight in front of you.',
    wayL: 'Left ear',
    wayC: 'In front',
    wayR: 'Right ear',
    care4h: 'Two voices work too',
    care4: 'One at each ear, taking turns.',
    showH: 'Ninety seconds, seven commands',
    show1: 'The engine did all of this by itself. The yarn leans towards the ear that hears it.',
    pickLine: 'Pick a line to start there',
    left: 'Left',
    right: 'Right',
    takeH: 'Take it home',
    take1: 'You need Python 3.9 or newer, and ffmpeg.',
    step1: 'Let it in',
    step2: 'Keep it on call',
    step3: 'Hand it to your AI',
    skill: 'The repo comes with a skill, a guide written for AI agents. This installs it for Claude Code. For Codex, put it in its skills folder.',
    then: 'Then say “I’d like some ear cleaning”. It picks a tool and sends you a link. Open it, and it goes on: changing sides, keeping you company. Without speech synthesis you only get the sounds. For a voice, it can use Kokoro or Fish Audio.',
    file: 'No server needed either: write a whole session in one file and turn it straight into audio.',
    render: 'python -m asmr_as_code.simulate \\\n  examples/scene.en.json demo.wav',
    repo: 'Code and docs',
    video: 'Video intro, in Chinese',
    endH: 'Shh, it’s asleep',
    back: 'Go back and pet it',
    sources: 'Where the sounds come from',
    credits:
      '<p>The ear cleaning, brush, massage and breath sounds come from the YouTube channel <a href="https://www.youtube.com/@jojokeiosu" target="_blank" rel="noopener">MTO KN</a>, used as the author allows. They were only trimmed, converted and levelled. For commercial use, or to share the clips on their own, please contact the author first.</p><p>The voice was made in advance with <a href="https://huggingface.co/hexgrad/Kokoro-82M" target="_blank" rel="noopener">Kokoro-82M</a> (Apache-2.0). It is placed around you with the <a href="https://zenodo.org/records/4297951" target="_blank" rel="noopener">KU100 near-field HRIRs</a> from TH Köln (Arend, Neidhardt, Pörschmann) and ear data from <a href="https://doi.org/10.14279/depositonce-8487" target="_blank" rel="noopener">HUTUBS</a> (Brinkmann et al.), both <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>; this page uses some of the positions, matched in loudness.</p><p>The purring is a real cat, recorded by <a href="https://freesound.org/s/717866/" target="_blank" rel="noopener">TRP</a>, CC0. The typeface is <a href="https://github.com/Warren2060/ChillRound" target="_blank" rel="noopener">ChillRound</a>, OFL 1.1.</p><p>The ninety seconds are exactly what the engine rendered. The hands-on part belongs to this page: sound that follows how fast you move, inner and outer ear sounding different, muffled petting on the face, and the purring. The left-ear blow is the right-ear one with its channels swapped.</p><p>The project code is under the MIT License, which does not cover the material above.</p>',
  };

  window.TEXT = Object.assign({ lang, EN }, WORDS[lang], {
    apply() {
      if (lang === 'en') {
        document.querySelectorAll('[data-i18n]').forEach(e => {
          e.innerHTML = EN[e.dataset.i18n];
        });
        document.querySelectorAll('[data-i18n-label]').forEach(e => e.setAttribute('aria-label', EN[e.dataset.i18nLabel]));
        document.querySelector('meta[name=description]').content = EN.desc;
        document.documentElement.classList.remove('wait');
      }
      const a = document.querySelector('.lang'),
        to = lang === 'zh' ? 'en' : 'zh';
      a.href = '?lang=' + to + ((location.search.match(/[?&]theme=\w+/) || [''])[0].replace('?', '&') || '');
      a.lang = to === 'zh' ? 'zh-Hans' : 'en';
      a.textContent = to === 'zh' ? '中文' : 'EN';
    },
  });
})();
