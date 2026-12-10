"""Build docs/demo/data.js for the static playback page from the two example scenes.
Usage: python -m tools.build_demo_page [--timelines DIR] [--check]

By default both scenes are rendered into a temporary folder to get fresh timelines
(about 10 s each). With --timelines DIR, DIR/timeline.zh.json and DIR/timeline.en.json
are read instead. --check compares the result with the existing data.js and exits 1
when they differ. The output only depends on the scenes, catalog and timelines.
"""
import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/demo/data.js'
LANGS = ('zh', 'en')
# English labels for tools and one-shot sounds; Chinese labels come from the catalog.
TOOL_EN = {
    'swab': 'Cotton swab', 'spatula_swab': 'Flat swab', 'brush': 'Small brush',
    'metal_pick': 'Metal ear pick', 'bonten': 'Bonten', 'blow': 'Blowing',
    'finger_massage': 'Ear massage', 'swab_poke': 'Swab bundle', 'binaural_pick': 'Binaural ear pick',
    'razor': 'Razor', 'breath': 'Breath',
}
SHOT_ZH = {'breath': '吐气'}
VOICE_NAMES = {'zh': 'Kokoro zf_xiaobei', 'en': 'Kokoro af_nicole'}


def scene_path(lang):
    return ROOT / 'examples' / ('scene.%s.json' % lang)


def render_timelines(folder):
    """Render both scenes with the offline engine and return {lang: timeline dict}."""
    from asmr_as_code import engine
    from asmr_as_code.config import apply_engine
    from asmr_as_code.simulate import render
    saved = copy.deepcopy(engine.CFG)
    result = {}
    try:
        for lang in LANGS:
            path = Path(folder) / ('timeline.%s.json' % lang)
            render(scene_path(lang), Path(folder) / ('demo.%s.wav' % lang), timeline=path)
            result[lang] = json.loads(path.read_text(encoding='utf-8'))
            apply_engine(copy.deepcopy(saved))
    finally:
        apply_engine(saved)
    return result


def read_timelines(folder):
    return {lang: json.loads((Path(folder) / ('timeline.%s.json' % lang)).read_text(encoding='utf-8'))
            for lang in LANGS}


def r3(value):
    return None if value is None else round(float(value), 3)


def show_header(scene):
    """The scene file's top-level fields before its event list, as shown above the events."""
    head = {k: v for k, v in scene.items() if k != 'events'}
    return json.dumps(head, ensure_ascii=False)[:-1] + ', "events": ['


def demo_data(lang, timeline, tools_zh):
    scene = json.loads(scene_path(lang).read_text(encoding='utf-8'))
    # simulate.render submits events sorted by t (stable), and event_id indexes that order.
    events = sorted(scene['events'], key=lambda event: event['t'])
    commands = {row['event_id']: row for row in timeline['commands']}
    intervals = timeline['intervals']
    duration = float(timeline['duration'])
    beds, lines, shots, used = ([], [], [], set())
    owner = {}  # (tool, side) -> event that started the bed an automatic continuation extends
    for row in intervals:
        base = {'start': r3(row['start']), 'end': r3(row['end']), 'event_id': row['event_id'], 'side': row['side']}
        if row['kind'] == 'bed':
            used.add(row['tool'])
            key = (row['tool'], row['side'])
            if row['event_id'] is not None:
                owner[key] = row['event_id']
            beds.append(dict(base, tool=row['tool'], auto=row['event_id'] is None, owner=owner.get(key)))
        elif row['kind'] == 'voice':
            line = dict(base, text=row['text'], mode=row['mode'], op=row['op'], utterance=row.get('utterance'))
            if row['side'] == 'moving':
                line.update(from_side=row['from_side'], to_side=row['to_side'], move_s=r3(row['move_s']))
            lines.append(line)
        elif row['kind'] == 'shot':
            used.add(row['tool'])
            shots.append(dict(base, tool=row['tool']))
    rows = []
    for index, event in enumerate(events):
        sounds = [row for row in intervals if row['event_id'] == index and row['kind'] != 'insert']
        tail = [row['end'] for row in beds if row['owner'] == index]
        command = commands.get(index, {})
        rows.append({
            'id': index,
            't': event['t'],
            'requested_at': r3(command.get('requested_at', event['t'])),
            'executed_at': r3(command.get('executed_at')),
            'start': r3(min(row['start'] for row in sounds)) if sounds else None,
            'end': r3(max([row['end'] for row in sounds] + tail)) if sounds else None,
            'op': event.get('cmd', {}).get('op'),
            'mode': (event.get('cmd', {}).get('mode') or 'queue') if event.get('cmd', {}).get('op') == 'say' else None,
            'json': json.dumps(event, ensure_ascii=False),
        })
    for row in beds + lines + shots:
        if not 0 <= row['start'] <= row['end'] <= duration:
            raise ValueError('interval outside the render: %r' % row)
    missing = sorted(tool for tool in used if tool not in TOOL_EN)
    if missing:
        raise ValueError('add English labels for: ' + ', '.join(missing))
    audio = '../media/demo.%s.m4a' % lang
    if not (ROOT / 'docs/demo' / audio).resolve().is_file():
        raise FileNotFoundError(audio)
    return {
        'lang': lang,
        'audio': audio,
        'duration': duration,
        'voice': VOICE_NAMES[lang],
        'scene_file': 'examples/scene.%s.json' % lang,
        'scene_header': show_header(scene),
        'events': rows,
        'beds': beds,
        'lines': lines,
        'shots': shots,
        'tools': {tool: {'zh': tools_zh.get(tool) or SHOT_ZH.get(tool, tool), 'en': TOOL_EN[tool]}
                  for tool in sorted(used)},
    }


def build(timelines):
    catalog = json.loads((ROOT / 'examples/catalog.mtokn.json').read_text(encoding='utf-8'))
    tools_zh = {name: row.get('zh') for name, row in catalog['tools'].items()}
    data = {'version': 1, 'demos': {lang: demo_data(lang, timelines[lang], tools_zh) for lang in LANGS}}
    body = json.dumps(data, ensure_ascii=False, indent=1)
    return ('// Generated by tools/build_demo_page.py from examples/scene.*.json and their timelines.\n'
            '// Do not edit by hand; rerun: python -m tools.build_demo_page\n'
            'window.ASMR_DEMO = ' + body + ';\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--timelines', help='read timeline.zh.json and timeline.en.json from this folder')
    parser.add_argument('--out', default=str(OUT))
    parser.add_argument('--check', action='store_true', help='exit 1 if the output file is out of date')
    args = parser.parse_args(argv)
    if args.timelines:
        text = build(read_timelines(args.timelines))
    else:
        with tempfile.TemporaryDirectory(prefix='demo-page-') as folder:
            text = build(render_timelines(folder))
    out = Path(args.out)
    if args.check:
        current = out.read_text(encoding='utf-8') if out.exists() else ''
        print('%s is %s' % (out, 'up to date' if current == text else 'out of date'))
        return 0 if current == text else 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding='utf-8')
    print('wrote %s (%d bytes)' % (out, len(text.encode('utf-8'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
