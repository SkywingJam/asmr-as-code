"""Synthetic mixer, spatial audio, queue and TTS accounting regression tests."""
import ast
import copy
import importlib
import json
import os
from pathlib import Path
import random
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.error
import numpy as np
from scipy.signal import sosfilt
from asmr_as_code import engine, mix, peq
from asmr_as_code.config import apply_engine
from asmr_as_code.server import Server, arguments
from asmr_as_code.tts import FakeTTS, FishTTS, KokoroTTS, Usage, write_wav
from tools.make_demo import generate
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'examples' / 'out'

def settle(mixer):
    with mixer.qlock:
        pending = list(mixer.queue) + list(mixer.inserts) + list(mixer.talk) + list(mixer.pqueue)
    for item in pending:
        if not item['ready'].wait(10):
            raise AssertionError('voice preparation did not finish')
        if item.get('error'):
            raise AssertionError(item['error'])
    return pending

def run(mixer, seconds):
    return np.concatenate([mixer.step(4800) for _ in range(round(seconds * 10))])

def placed(mixer, item, seconds=12):
    """Run the mixer until one of the item's prepared voices is placed; return which one ('voice' or a variant key)."""
    options = list((item.get('variants') or {}).items()) + [('voice', item['voice'])]   # a variant may be the voice itself
    for _ in range(round(seconds * 10)):
        mixer.step(4800)
        for _, audio in mixer.voices:
            for key, value in options:
                if audio is value:
                    return key
    raise AssertionError('the line was not placed')

class CoreTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        OUT.mkdir(exist_ok=True)
        cls.folder = tempfile.TemporaryDirectory(prefix='core-', dir=OUT)
        cls.root = Path(cls.folder.name)
        cls.catalog = generate(cls.root)
        cls.fake = FakeTTS(cls.root / 'cache')
        t = np.arange(48000) / 48000
        signal = np.sin(2 * np.pi * 220 * t) * np.hanning(len(t)) * 0.1
        cls.clip = str(cls.root / 'voice.wav')
        write_wav(cls.clip, 48000, signal)
        data = json.loads(cls.catalog.read_text())
        data['tools']['duo_taps'] = {'zh': '双声线合成轻敲'}
        restricted = copy.deepcopy(data['sources'][2])
        restricted.update(id='duo', status='duo_only')
        restricted['spans'][0]['tool'] = 'duo_taps'
        data['sources'].append(restricted)
        cls.catalog.write_text(json.dumps(data))

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        apply_engine()
        random.seed(7)
        self.mixer = engine.Engine(str(self.catalog), tts=self.fake)

    def test_duo_only_is_rejected_in_solo(self):
        self.assertEqual(self.mixer._spans_for('duo_taps', None), [])
        with self.assertRaises(ValueError):
            self.mixer.submit({'op': 'bed', 'tool': 'duo_taps'})

    def test_duo_only_is_offered_in_duo(self):
        mixer = engine.Engine(str(self.catalog), duo=True)
        self.assertTrue(mixer._spans_for('duo_taps', None))

    def test_guest_tts_unlocks_only_when_ready(self):
        gate = threading.Event()

        def gated(text, voice=None):
            gate.wait(5)
            return self.clip
        self.mixer.tts = gated
        self.mixer.submit({'op': 'say', 'text': 'hello', 'voice': 'partner', 'side': 'L'})
        self.assertFalse(self.mixer.duo)
        self.assertTrue(self.mixer.duo_ahead())
        gate.set()
        settle(self.mixer)
        self.assertTrue(self.mixer.duo)

    def test_failed_guest_tts_keeps_solo(self):

        def failure(text, voice=None):
            raise RuntimeError('synthetic failure')
        self.mixer.tts = failure
        self.mixer.submit({'op': 'say', 'text': 'hello', 'voice': 'partner', 'side': 'L'})
        with self.assertRaises(AssertionError):
            settle(self.mixer)
        self.assertFalse(self.mixer.duo)

    def test_sequence_rejects_all_steps_atomically(self):
        with self.assertRaises(ValueError):
            self.mixer.submit_seq([{'op': 'say', 'clip': self.clip}, {'op': 'bed', 'tool': 'missing'}])
        self.assertFalse(self.mixer.queue)
        self.assertFalse(self.mixer.inserts)

    def test_insert_bypasses_waiting_queue(self):
        gate = threading.Event()

        def gated(text, voice=None):
            gate.wait(5)
            return self.clip
        self.mixer.tts = gated
        self.mixer.submit({'op': 'say', 'text': 'waiting'})
        self.mixer.submit({'op': 'say', 'clip': self.clip, 'mode': 'insert'})
        with self.mixer.qlock:
            item = self.mixer.inserts[0]
        self.assertTrue(item['ready'].wait(10))
        run(self.mixer, 0.1)
        self.assertTrue(self.mixer.voices)
        self.assertTrue(self.mixer.queue)
        gate.set()
        settle(self.mixer)

    def test_pair_starts_both_ears_and_swaps(self):
        self.mixer.setup_pair('R', 'partner')
        self.mixer.submit({'op': 'bed', 'tool': 'keyboard', 'side': 'R'})
        audio = run(self.mixer, 2)
        self.assertTrue(np.any(audio[:, 0]))
        self.assertTrue(np.any(audio[:, 1]))
        self.mixer.submit({'op': 'swap'})
        run(self.mixer, 6)
        self.assertEqual(self.mixer.pair['ears'], {'main': 'L', 'partner': 'R'})
        self.assertEqual(self.mixer.pair['swaps'], 1)

    def test_swap_line_prepares_voice(self):
        self.mixer.setup_pair('R', 'partner')
        self.mixer.submit({'op': 'swap', 'say': {'clip': self.clip}})
        pending = settle(self.mixer)
        self.assertIsNotNone(pending[0]['voice'])

    def test_solo_swap_rejected(self):
        with self.assertRaises(ValueError):
            self.mixer.submit({'op': 'swap'})

    def test_silent_moving_tts_is_finite(self):
        self.mixer.submit({'op': 'side', 'side': 'R', 'say': {'text': 'silent switch'}})
        item = settle(self.mixer)[0]
        self.assertTrue(item['variants'])
        for value in item['variants'].values():
            self.assertTrue(np.isfinite(value).all())
            self.assertEqual(np.max(np.abs(value)), 0)

    def test_breath_after_line_uses_synthetic_shot(self):
        self.mixer.submit({'op': 'say', 'text': 'silent', 'side': 'L', 'then': {'shot': 'breath'}})
        item = settle(self.mixer)[0]
        self.assertTrue(item['shot'].endswith('breath-L.wav'))
        self.assertGreater(len(item['voice']), 3 * engine.SR)
        self.assertGreater(np.max(np.abs(item['voice'])), 0)

    def test_silent_loudness_keeps_zero(self):
        audio, loudness = mix.to_lufs(np.zeros((48000, 2)), -28)
        self.assertTrue(np.isneginf(loudness))
        self.assertEqual(np.max(np.abs(audio)), 0)

    def test_loudness_matches_known_tone(self):
        x = mix.load(self.clip)
        y, before = mix.to_lufs(x, -28)
        after = mix.meter.integrated_loudness(y)
        self.assertTrue(np.isfinite(before))
        self.assertAlmostEqual(after, -28, delta=0.1)

    def test_nonfinite_audio_rejected_by_meter(self):
        with self.assertRaises(ValueError):
            mix.to_lufs(np.full((24000, 2), np.nan), -28)

    def test_limiter_catches_first_sample(self):
        x = np.zeros((4800, 2))
        x[0] = 4
        result = self.mixer._limit(x)
        self.assertLess(np.max(np.abs(result)), 0.9)
        self.assertGreater(np.max(np.abs(result)), 0.5)

    def test_hrir_matches_direct_convolution(self):
        x = np.zeros((480, 2))
        x[0] = 1
        h = np.load(Path(mix.IR_DIR) / 'ku100-D-near-L.npy')
        result = mix.ir_voice(x, 'L', 'ku100-D-near')
        expected = np.stack([np.convolve(x[:, 0], h[:, c]) for c in range(2)], axis=1)
        np.testing.assert_allclose(result, expected, atol=1e-12)

    def test_centre_voice_is_balanced_and_hrir_processed(self):
        rng = np.random.default_rng(3)
        mono = rng.standard_normal(48000) * 0.05
        x = np.stack([mono, mono], axis=1)
        y = mix.place_voice(x, {'side': 'C', 'pan': 0, 'model': 'ir:ku100-D-near'})
        self.assertLess(abs(10 * np.log10(np.mean(y[:, 0] ** 2) / np.mean(y[:, 1] ** 2))), 1.0)
        us, H = mix._ARC['ku100-D-arc']
        h = H[int(np.argmin(np.abs(us)))]
        self.assertEqual(us[int(np.argmin(np.abs(us)))], 0)
        expected = np.stack([np.convolve(mono, h[:, c]) for c in range(2)], axis=1)
        np.testing.assert_allclose(y, expected, atol=1e-9)
        # Not the plain mono line: the ears differ a little, and the head colours the sound.
        self.assertGreater(np.mean((y[:, 0] - y[:, 1]) ** 2) / np.mean(y[:, 0] ** 2), 0.01)
        spectrum = 20 * np.log10(np.abs(np.fft.rfft(h, 4800, axis=0)) + 1e-12)
        band = spectrum[30:1200]  # 300 Hz to 12 kHz
        self.assertGreater(np.min(band.max(axis=0) - band.min(axis=0)), 6)
        raw = mix.place_voice(x, {'side': 'C', 'model': 'raw'})
        np.testing.assert_array_equal(raw[:, 0], raw[:, 1])

    def test_centre_line_through_the_engine(self):
        self.mixer.submit({'op': 'say', 'clip': self.clip, 'side': 'C'})
        item = settle(self.mixer)[0]
        voice = item['voice']
        self.assertLess(abs(10 * np.log10(np.mean(voice[:, 0] ** 2) / np.mean(voice[:, 1] ** 2))), 1.0)
        self.assertNotIn('ears', item)
        _, loudness = mix.to_lufs(voice, -28)
        ear = engine.Engine(str(self.catalog), tts=self.fake)
        ear.submit({'op': 'say', 'clip': self.clip, 'side': 'L'})
        _, ear_loudness = mix.to_lufs(settle(ear)[0]['voice'], -28)
        self.assertAlmostEqual(loudness, ear_loudness, delta=0.5)
        run(self.mixer, 4)
        self.assertEqual(self.mixer.voice_at, 'C')

    def test_switching_into_and_out_of_centre(self):
        rng = np.random.default_rng(5)
        long_clip = str(self.root / 'long-voice.wav')
        write_wav(long_clip, 48000, rng.standard_normal(4 * 48000) * 0.05)
        def db(part):
            return 10 * np.log10(np.mean(part[:, 0] ** 2) / np.mean(part[:, 1] ** 2))
        self.mixer.submit({'op': 'bed', 'tool': 'keyboard', 'side': 'R'})
        run(self.mixer, 2)
        self.mixer.voice_at = 'R'
        # Into C: the line said from the front while the hands go to the other ear.
        self.mixer.submit({'op': 'side', 'side': 'L', 'say': {'clip': long_clip, 'side': 'C'}})
        item = settle(self.mixer)[0]
        self.assertEqual(set(item['variants']), {'C', ('L', 'C'), ('R', 'C')})
        moving = item['variants']['R', 'C']
        self.assertLess(db(moving[:9600]), -6)
        self.assertLess(abs(db(moving[-48000:])), 1.0)
        run(self.mixer, 8)
        self.assertEqual(self.mixer.voice_at, 'C')
        self.assertTrue(any('moving to C' in h for h in self.mixer.history))
        self.assertEqual(self.mixer.now_playing['side'], 'L')
        # Out of C: the next switch line starts in front and ends at the new ear.
        self.mixer.submit({'op': 'side', 'side': 'R', 'say': {'clip': long_clip}})
        item = settle(self.mixer)[0]
        self.assertIn(('C', 'R'), item['variants'])
        moving = item['variants']['C', 'R']
        self.assertLess(abs(db(moving[:2400])), 1.5)
        self.assertLess(db(moving[-48000:]), -6)
        run(self.mixer, 8)
        self.assertEqual(self.mixer.voice_at, 'R')
        self.assertTrue(any('moving to R' in h for h in self.mixer.history))

    def test_two_centre_lines_in_a_row_stay_in_front(self):
        self.mixer.submit({'op': 'bed', 'tool': 'keyboard', 'side': 'L'})
        run(self.mixer, 2)
        self.mixer.submit({'op': 'say', 'clip': self.clip, 'side': 'C'})
        settle(self.mixer)
        run(self.mixer, 4)
        self.assertEqual(self.mixer.voice_at, 'C')
        self.mixer.submit({'op': 'side', 'side': 'R', 'say': {'clip': self.clip, 'side': 'C'}})
        item = settle(self.mixer)[0]
        self.assertEqual(placed(self.mixer, item), 'C')
        # a line last heard at the right ear goes from there to the front, whichever ear the bed was on
        self.mixer.submit({'op': 'say', 'clip': self.clip, 'side': 'R'})
        placed(self.mixer, settle(self.mixer)[0], seconds=20)
        self.assertEqual(self.mixer.voice_at, 'R')
        self.mixer.submit({'op': 'side', 'side': 'L', 'say': {'clip': self.clip, 'side': 'C'}})
        item = settle(self.mixer)[0]
        self.assertEqual(self.mixer.now_playing['side'], 'R')
        self.assertEqual(placed(self.mixer, item), ('R', 'C'))

    def test_prepared_switch_line_moves_from_a_later_centre_insert(self):
        self.mixer.submit({'op': 'bed', 'tool': 'keyboard', 'side': 'L'})
        run(self.mixer, 2)
        self.mixer.submit({'op': 'side', 'side': 'R', 'say': {'clip': self.clip}})
        switch = settle(self.mixer)[0]
        self.mixer.submit({'op': 'say', 'clip': self.clip, 'side': 'C', 'mode': 'insert'})
        settle(self.mixer)
        self.assertEqual(placed(self.mixer, switch), ('C', 'R'))

    def test_pair_swap_moves_the_main_voice_through_the_front(self):
        self.mixer.setup_pair('R', 'partner')
        self.mixer.submit({'op': 'bed', 'tool': 'keyboard', 'side': 'R'})
        run(self.mixer, 2)
        main_ear = self.mixer.pair['ears']['main']
        self.mixer.submit({'op': 'swap', 'say': {'clip': self.clip, 'side': 'C'}})
        item = settle(self.mixer)[0]
        self.assertEqual(placed(self.mixer, item), (main_ear, 'C'))
        run(self.mixer, 6)
        self.assertEqual(self.mixer.voice_at, 'C')
        # the next swap line without a side starts in front, where the main voice was last heard
        new_main = self.mixer.pair['ears']['main']
        self.mixer.submit({'op': 'swap', 'say': {'clip': self.clip}})
        item = settle(self.mixer)[0]
        self.assertEqual(placed(self.mixer, item), ('C', 'L' if new_main == 'R' else 'R'))

    def test_moving_voice_changes_dominant_ear(self):
        rng = np.random.default_rng(2)
        audio = np.repeat((rng.standard_normal(96000) * 0.02)[:, None], 2, axis=1)
        result = mix.move_voice(audio, -90, 90, 1)
        self.assertGreater(np.mean(result[:12000, 0] ** 2), np.mean(result[:12000, 1] ** 2))
        self.assertGreater(np.mean(result[-12000:, 1] ** 2), np.mean(result[-12000:, 0] ** 2))

    def test_far_cap_preserves_near_and_reduces_leak(self):
        rng = np.random.default_rng(4)
        x = rng.standard_normal((96000, 2)) * 0.005
        x[24000:72000] *= 20
        y = mix.far_cap(x, 'L', floor_margin_db=-200)
        np.testing.assert_array_equal(y[:, 0], x[:, 0])
        ratio = np.mean(y[30000:60000, 1] ** 2) / np.mean(y[30000:60000, 0] ** 2)
        self.assertLess(10 * np.log10(ratio), -29)

    def test_peq_streaming_matches_continuous(self):
        profile = (ROOT / 'examples' / 'peq.txt').read_text()
        pre, filters = peq.parse(profile)
        sos = np.array([np.r_[b, a] for b, a in (peq.coeffs(*f) for f in filters)])
        x = np.random.default_rng(2).normal(0, 0.01, (19200, 2))
        state = np.zeros((len(sos), 2, 2))
        chunks = []
        for chunk in np.split(x, 4):
            y, state = sosfilt(sos, chunk * 10 ** (pre / 20), axis=0, zi=state)
            chunks.append(y)
        np.testing.assert_allclose(np.concatenate(chunks), peq.apply(x, profile), atol=1e-12)

    def test_preamp_only_peq_and_invalid_filters(self):
        profile = self.root / 'preamp.txt'
        profile.write_text('Preamp: -3 dB')
        apply_engine({'peq': str(profile), 'peq_makeup_db': 0})
        mixer = engine.Engine(str(self.catalog), tts=self.fake)
        result = run(mixer, 0.1)
        self.assertTrue(np.isfinite(result).all())
        for invalid in ('Filter 1: ON PK Fc 8000 Hz Gain -2 dB',
                        'Filter 1: ON PK Fc 8000 Hz Gain -2 dB Q 0',
                        'Filter 1: ON PK Fc 24000 Hz Gain -2 dB Q 1'):
            with self.assertRaises(ValueError): peq.parse(invalid)

    def test_stop_side_resume_uses_selected_ear(self):
        self.mixer.submit({'op': 'bed', 'tool': 'keyboard', 'side': 'L'})
        run(self.mixer, 2)
        self.mixer.submit({'op': 'stop', 'now': True})
        run(self.mixer, 5)
        self.mixer.submit({'op': 'side', 'side': 'R'})
        audio = run(self.mixer, 5)
        self.assertTrue(self.mixer.paused, 'side must wait for resume')
        self.assertIsNone(self.mixer.now_playing)
        self.assertEqual(self.mixer._last, ('keyboard', 'R'))
        self.assertFalse(np.any(audio), 'stopped bed must stay silent')
        self.mixer.submit({'op': 'resume'})
        audio = run(self.mixer, 4)
        self.assertEqual(self.mixer.now_playing['side'], 'R')
        self.assertGreater(np.mean(audio[:, 1] ** 2), 100 * np.mean(audio[:, 0] ** 2))

    def test_usage_reservation_refund_and_cap(self):
        usage = Usage(self.root / 'usage-test.json', 7)
        usage.charge(5)
        with self.assertRaises(RuntimeError):
            usage.charge(3)
        usage.refund(2)
        self.assertEqual(usage.today(), 3)
        usage.charge(4)
        self.assertEqual(usage.today(), 7)

    def test_fake_tts_is_silent_and_reusable(self):
        self.assertEqual(self.fake('one'), self.fake('two', voice='partner'))
        self.assertEqual(np.max(np.abs(mix.load(self.fake('one')))), 0)

    def test_fish_requires_environment_key(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, 'FISH_API_KEY'):
                FishTTS(self.root / 'fish', Usage(self.root / 'fish-usage.json'), {'main': {}})

    def test_fish_cache_and_refund_with_stubbed_http(self):
        usage = Usage(self.root / 'fish-stub-usage.json', 6000)
        audio = Path(self.clip).read_bytes()

        class Response:

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self):
                return audio
        with patch.dict(os.environ, {'FISH_API_KEY': 'unit-test-placeholder'}):
            tts = FishTTS(self.root / 'fish-stub', usage, {'main': {'reference_id': 'configured-test-voice'}})
        with patch('urllib.request.urlopen', return_value=Response()) as call:
            first = tts('hello')
            self.assertEqual(first, tts('hello'))
            self.assertEqual(call.call_count, 1)
        used = usage.today()
        with patch('urllib.request.urlopen', side_effect=urllib.error.HTTPError('test', 500, 'test', {}, None)):
            with self.assertRaises(urllib.error.HTTPError):
                tts('new line')
        self.assertEqual(usage.today(), used)
        self.assertTrue(Path(first).exists())

    def test_kokoro_missing_dependency_is_clear(self):
        with patch('importlib.import_module', side_effect=ImportError('missing')):
            with self.assertRaisesRegex(RuntimeError, 'optional'):
                KokoroTTS(self.root / 'kokoro', {'main': {}})

    def test_configuration_and_server_validation(self):
        with self.assertRaises(ValueError):
            apply_engine({'unknown': 1})
        config = self.root / 'config.json'
        config.write_text(json.dumps({'server': {'catalog': str(self.catalog), 'state_dir': str(self.root / 'server-state'), 'daily_chars': 77}}))
        args = arguments(['--config', str(config), '--port', '0'])
        server = Server(args)
        self.assertEqual(server.usage.cap, 77)
        with self.assertRaises(ValueError):
            server.command([])
        with self.assertRaises(ValueError):
            server.command({'op': 'say', 'voice': 'unknown'})
        with self.assertRaises(ValueError):
            server.command({'op': 'trim', 'db': float('nan')})

    def test_event_recovery_preserves_cursor(self):
        config = self.root / 'event-config.json'
        config.write_text(json.dumps({'server': {'catalog': str(self.catalog), 'state_dir': str(self.root / 'events-state')}}))
        args = arguments(['--config', str(config)])
        first = Server(args)
        first._event('test')
        with open(first.events, 'a') as out:
            out.write('{broken')
        second = Server(args)
        self.assertEqual(second.ev_seq, first.ev_seq)
        self.assertEqual(second.recent[-1]['event'], 'test')
if __name__ == '__main__':
    unittest.main()
