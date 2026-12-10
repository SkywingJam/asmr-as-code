"""Timeline and voice-directory checks using only short synthetic fixtures."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from asmr_as_code import engine
from asmr_as_code.config import apply_engine
from asmr_as_code.simulate import render
from asmr_as_code.tts import write_wav
from tools.check_real_demo import check, check_audio, check_side, missing_assets

ROOT = Path(__file__).resolve().parents[1]


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.previous = copy.deepcopy(engine.CFG)
        (ROOT / 'examples/out').mkdir(parents=True, exist_ok=True)
        self.folder = tempfile.TemporaryDirectory(dir=ROOT / 'examples/out', prefix='timeline-')
        self.root = Path(self.folder.name)
        signal = np.sin(2 * np.pi * 440 * np.arange(48000) / 48000) * 0.1
        self.clip = self.root / '01.wav'
        write_wav(self.clip, 48000, signal)
        (self.root / 'manifest.json').write_text(json.dumps({'files': [{'file': '01.wav', 'text': 'test'}]}))
        (self.root / 'catalog.json').write_text(json.dumps({'tools': {}, 'sources': [], 'shots': 'shots.json'}))
        write_wav(self.root / 'shot.wav', 48000, np.stack([signal, signal * 0.001], axis=1))
        (self.root / 'shots.json').write_text(json.dumps({'breath': [{'file': 'shot.wav', 'side': 'L', 'pair': False}]}))

    def tearDown(self):
        apply_engine(self.previous)
        self.folder.cleanup()

    def render_scene(self, scene):
        path = self.root / 'scene.json'
        path.write_text(json.dumps(scene))
        timeline = self.root / 'timeline.json'
        audio = render(path, self.root / 'demo.wav', timeline=timeline)
        return audio, json.loads(timeline.read_text())

    def test_insert_overtakes_pending_queue_with_actual_times(self):
        line = {'op': 'say', 'text': 'test', 'utterance': '01', 'side': 'L'}
        scene = {'duration': 7, 'voice_dir': '.', 'events': [
            {'t': 0, 'cmd': line}, {'t': 0.1, 'cmd': dict(line)},
            {'t': 0.2, 'cmd': dict(line, mode='insert')}]}
        audio, data = self.render_scene(scene)
        lines = [i for i in data['intervals'] if i['kind'] == 'voice']
        self.assertEqual([i['event_id'] for i in lines], [0, 2, 1])
        self.assertGreater(data['commands'][1]['executed_at'], 0.1)
        self.assertEqual(data['commands'][2]['executed_at'], 0.2)
        for row in lines:
            self.assertGreater(np.max(np.abs(audio[int(row['start']*48000):int(row['end']*48000)])), 0.01)
        self.assertAlmostEqual(lines[0]['start'], 0.805, places=6)
        self.assertEqual(len(data['lines']), 3)

    def test_speech_and_shot_have_separate_audio_intervals(self):
        scene = {'duration': 4, 'events': [{'t': 0, 'cmd': {
            'op': 'say', 'clip': '01.wav', 'side': 'L', 'mode': 'insert',
            'then': {'shot': 'breath', 'side': 'L', 'gap': 0.25}}}]}
        audio, data = self.render_scene(scene)
        voice = next(i for i in data['intervals'] if i['kind'] == 'voice')
        shot = next(i for i in data['intervals'] if i['kind'] == 'shot')
        insert = next(i for i in data['intervals'] if i['kind'] == 'insert')
        self.assertAlmostEqual(shot['start']-voice['end'], 0.25, places=5)
        self.assertAlmostEqual(shot['end']-shot['start'], 1, places=5)
        self.assertEqual(insert['end'], shot['end'])
        self.assertEqual(shot['source'], 'shot.wav')
        check_side(audio[int(shot['start']*48000):int(shot['end']*48000)], 'L')

    def test_centre_line_and_moves_in_and_out_of_it(self):
        from tools.make_demo import generate
        catalog = generate(self.root / 'audio')
        clip = str(self.root / 'long.wav')
        write_wav(clip, 48000, np.random.default_rng(1).standard_normal(4 * 48000) * 0.05)
        scene = {'duration': 30, 'catalog': str(catalog), 'events': [
            {'t': 0, 'cmd': {'op': 'say', 'clip': clip, 'side': 'C', 'mode': 'insert'}},
            {'t': 6, 'cmd': {'op': 'bed', 'tool': 'keyboard', 'side': 'L'}},
            {'t': 8, 'cmd': {'op': 'side', 'side': 'R', 'say': {'clip': clip}}},
            {'t': 16, 'cmd': {'op': 'side', 'side': 'L', 'say': {'clip': clip, 'side': 'C'}}}]}
        audio, data = self.render_scene(scene)
        lines = [i for i in data['intervals'] if i['kind'] == 'voice']
        self.assertEqual([i['side'] for i in lines], ['C', 'moving', 'moving'])
        self.assertEqual((lines[1]['from_side'], lines[1]['to_side']), ('C', 'R'))
        self.assertEqual((lines[2]['from_side'], lines[2]['to_side']), ('R', 'C'))
        first = audio[int(lines[0]['start'] * 48000):int(lines[0]['end'] * 48000)]
        self.assertLess(abs(10 * np.log10(np.mean(first[:, 0] ** 2) / np.mean(first[:, 1] ** 2))), 1.0)

    def test_voice_directory_rejects_mismatched_script(self):
        scene = {'duration': 1, 'voice_dir': '.', 'events': [
            {'t': 0, 'cmd': {'op': 'say', 'utterance': '01', 'text': 'wrong'}}]}
        with self.assertRaisesRegex(ValueError, 'manifest text'):
            self.render_scene(scene)

    def test_voice_directory_switch_and_timeline_preserve_audio(self):
        scene = {'duration': 3, 'voice_dir': '.', 'events': [
            {'t': 0, 'cmd': {'op': 'say', 'utterance': '01', 'text': 'test', 'side': 'L'}}]}
        first, _ = self.render_scene(scene)
        plain = render(self.root / 'scene.json', self.root / 'plain.wav')
        np.testing.assert_array_equal(first, plain)
        alternate = self.root / 'alternate'
        alternate.mkdir()
        (alternate / 'manifest.json').write_text((self.root / 'manifest.json').read_text())
        signal = np.sin(2 * np.pi * 660 * np.arange(48000) / 48000) * 0.1
        write_wav(alternate / '01.wav', 48000, signal)
        scene['voice_dir'] = 'alternate'
        second, data = self.render_scene(scene)
        self.assertFalse(np.array_equal(first, second))
        self.assertEqual(next(i for i in data['intervals'] if i['kind'] == 'voice')['clip'], 'alternate/01.wav')

    def test_checks_reject_known_bad_audio_and_report_missing_assets(self):
        with self.assertRaisesRegex(AssertionError, 'peak'):
            check_audio(np.ones((48000, 2)), 1)
        with self.assertRaisesRegex(AssertionError, 'loudness'):
            check_audio(np.zeros((48000, 2)), 1)
        with self.assertRaisesRegex(AssertionError, 'ear mismatch'):
            check_side(np.stack([np.ones(48000)*0.1, np.zeros(48000)], axis=1), 'R')
        self.assertEqual(len(missing_assets(self.root)), 2)
        report = check(self.root)
        self.assertEqual(report['status'], 'skipped')
        self.assertEqual(report['reason'], 'real assets missing')


if __name__ == '__main__':
    unittest.main()
