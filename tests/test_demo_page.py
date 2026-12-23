"""Checks for the static demo page data in docs/demo/data.js."""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from tools import build_demo_page

ROOT = Path(__file__).resolve().parents[1]
DATA_JS = ROOT / 'docs/demo/data.js'
PREFIX = 'window.ASMR_DEMO = '


def parse_data_js(text):
    lines = [line for line in text.splitlines() if not line.startswith('//')]
    body = '\n'.join(lines).strip()
    if not body.startswith(PREFIX) or not body.endswith(';'):
        raise ValueError('data.js must be a single window.ASMR_DEMO assignment')
    return json.loads(body[len(PREFIX):-1])


class DemoPageDataTests(unittest.TestCase):
    def setUp(self):
        self.data = parse_data_js(DATA_JS.read_text(encoding='utf-8'))

    def test_both_demos_have_the_scripted_moments(self):
        self.assertEqual(sorted(self.data['demos']), ['en', 'zh'])
        for lang, demo in self.data['demos'].items():
            with self.subTest(lang=lang):
                self.assertEqual(demo['duration'], 90)
                self.assertEqual(len(demo['lines']), 6)
                self.assertEqual(sum(line['mode'] == 'insert' for line in demo['lines']), 1)
                self.assertEqual(sum(shot['tool'] == 'breath' for shot in demo['shots']), 1)
                self.assertEqual(sum(line['side'] == 'moving' for line in demo['lines']), 1)
                self.assertEqual({bed['side'] for bed in demo['beds']}, {'L', 'R', 'both'})

    def test_times_stay_inside_the_render(self):
        for lang, demo in self.data['demos'].items():
            rows = demo['beds'] + demo['lines'] + demo['shots']
            rows += [{'start': e['requested_at'], 'end': e['end']} for e in demo['events']]
            for row in rows:
                with self.subTest(lang=lang, row=row):
                    self.assertLessEqual(0, row['start'])
                    self.assertLessEqual(row['start'], row['end'])
                    self.assertLessEqual(row['end'], 90)
            for event in demo['events']:
                self.assertLessEqual(event['requested_at'], event['start'])

    def test_events_match_the_scene_files_and_audio_exists(self):
        for lang, demo in self.data['demos'].items():
            with self.subTest(lang=lang):
                scene = json.loads((ROOT / demo['scene_file']).read_text(encoding='utf-8'))
                events = sorted(scene['events'], key=lambda event: event['t'])
                self.assertEqual([json.loads(e['json']) for e in demo['events']], events)
                self.assertEqual([e['id'] for e in demo['events']], list(range(len(events))))
                audio = (DATA_JS.parent / demo['audio']).resolve()
                self.assertTrue(audio.is_file(), audio)
                self.assertGreater(audio.stat().st_size, 100000)
                for tool in {row['tool'] for row in demo['beds'] + demo['shots']}:
                    self.assertTrue(demo['tools'][tool]['zh'] and demo['tools'][tool]['en'])

    def test_a_centre_line_passes_through_the_page_data(self):
        row = {'kind': 'voice', 'start': 1.0, 'end': 2.0, 'event_id': 0, 'side': 'C',
               'text': 'front', 'mode': 'queue', 'op': 'say'}
        moving = dict(row, start=3.0, end=4.0, side='moving', from_side='C', to_side='R', move_s=2.5)
        demo = build_demo_page.demo_data('zh', {'duration': 90, 'commands': [], 'intervals': [row, moving]}, {})
        self.assertEqual([line['side'] for line in demo['lines']], ['C', 'moving'])
        self.assertEqual(demo['lines'][1]['from_side'], 'C')

    def test_page_files_reference_only_local_assets(self):
        page = ROOT / 'docs/demo'
        html = (page / 'index.html').read_text(encoding='utf-8')
        linked = re.findall(r'<script src="([^"]+)"|<link rel="stylesheet" href="([^"]+)"', html)
        names, versions = zip(*((script or style).split('?v=') for script, style in linked))
        # Browsers keep scripts and styles for hours: one shared version, raised with each change, keeps old and new from mixing.
        self.assertEqual(1, len(set(versions)), versions)
        for name in ('data.js', 'story.js', 'style.css'):
            self.assertIn(name, names)
        for name in names:
            with self.subTest(name=name):
                self.assertTrue((page / name).is_file())
                if name in ('data.js', 'sounds.js'):
                    continue
                text = (page / name).read_text(encoding='utf-8')
                self.assertNotIn('@import', text)
                self.assertIsNone(re.search(r"""(?:src|fetch\(|url\()\s*=?\s*['"(]*https?:""", text))

    def test_every_clip_the_page_can_load_exists(self):
        page = ROOT / 'docs/demo'
        text = (page / 'sounds.js').read_text(encoding='utf-8')
        sounds = json.loads(text[text.index('{'):text.rindex('}') + 1])
        names = ['bed-' + name for name in sounds['beds']] + ['v-' + name for name in sounds['voices']]
        names += list(sounds['shots']) + ['purr']
        self.assertEqual(sorted(names), sorted(path.stem for path in (page / 'audio').glob('*.js')))
        for name in names:
            with self.subTest(clip=name):
                head = (page / 'audio' / (name + '.js')).read_text(encoding='utf-8')[:80]
                self.assertRegex(head, r"^ASMR_ASSET\(['\"]%s['\"]," % re.escape(name))
        # Every spoken line exists in both languages.
        voices = {name.rsplit('-', 1)[0] for name in sounds['voices']}
        self.assertEqual(sorted(sounds['voices']), sorted('%s-%s' % (v, lang) for v in voices for lang in ('en', 'zh')))

    def test_page_script_matches_the_markup(self):
        html = (ROOT / 'docs/demo/index.html').read_text(encoding='utf-8')
        ids = set(re.findall(r'\bid="([\w-]+)"', html))
        for script in ('stage.js', 'story.js', 'cat.js'):
            text = (ROOT / 'docs/demo' / script).read_text(encoding='utf-8')
            used = re.findall(r"\$\('#([\w-]+)", text) + re.findall(r"getElementById\('([\w-]+)'\)", text)
            for name in set(used):
                with self.subTest(script=script, id=name):
                    self.assertIn(name, ids)
        # The markup is Chinese; every marked label needs an English text, and no English text is left over.
        text = (ROOT / 'docs/demo/text.js').read_text(encoding='utf-8')
        english = text[text.index('const EN = {'):text.index('window.TEXT')]
        keys = set(re.findall(r'data-i18n(?:-label)?="(\w+)"', html))
        self.assertEqual(keys | {'desc'}, set(re.findall(r'^    (\w+):', english, re.M)))

    def test_data_js_is_up_to_date_with_a_fresh_render(self):
        if os.environ.get('ASMR_REAL_ASSETS') != '1':
            self.skipTest('renders both 90 s demos: set ASMR_REAL_ASSETS=1')
        with tempfile.TemporaryDirectory(prefix='demo-page-test-') as folder:
            timelines = build_demo_page.render_timelines(folder)
        first = build_demo_page.build(timelines)
        self.assertEqual(first, build_demo_page.build(json.loads(json.dumps(timelines))))
        self.assertEqual(first, DATA_JS.read_text(encoding='utf-8'),
                         'docs/demo/data.js is stale: run python -m tools.build_demo_page')


if __name__ == '__main__':
    unittest.main()
