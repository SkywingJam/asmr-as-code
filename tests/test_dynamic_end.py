"""Synthetic block-engine checks, no audio devices or external codecs."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from asmr_as_code import engine
from asmr_as_code.config import apply_engine

SR = engine.SR


class DynamicEndTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(apply_engine, copy.deepcopy(engine.CFG))
        apply_engine()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'catalog.json'
        sources = [dict(id=t, file=t, status='approved',
                        spans=[dict(tool=t, side='both', start=0, end=12)]) for t in ('a', 'b')]
        self.path.write_text(json.dumps(dict(sources=sources, tools={'a': {}, 'b': {}})))
        self.audio = np.random.default_rng(37).normal(0, .02, (12 * SR, 2)).astype(np.float32)
        self.audio[4*SR:4*SR+SR//4] = 0
        for stub in (patch.object(engine.Span, '_decode', return_value=self.audio),
                     patch.object(engine.mix, 'to_lufs', return_value=(None, -28))):
            stub.start()
            self.addCleanup(stub.stop)

    def playing(self):
        mixer = engine.Engine(self.path)
        span = engine.Span(mixer.sources[0], 0)
        clip = engine.BedClip(span, 0, 0, span.fade_in)
        mixer.clips.append(clip)
        mixer.t = SR
        return mixer, clip

    def test_default_and_off_use_legacy(self):
        self.assertFalse(engine.CFG['dynamic_stroke_end'])
        for settings in ({}, {'dynamic_stroke_end': False}):
            apply_engine(settings)
            mixer, clip = self.playing()
            expected = mixer._stop_point(clip)
            mixer.submit({'op': 'stop'})
            mixer.step(4800)
            self.assertEqual((clip.stop_at, clip.fade_out), (expected, SR//5))

    def test_long_stroke_and_position(self):
        apply_engine({'dynamic_stroke_end': True})
        mixer, clip = self.playing()
        mixer.submit({'op': 'stop'})
        audio = np.concatenate([mixer.step(4800) for _ in range(35)])
        self.assertEqual(clip.fade_out, 3840)
        self.assertTrue(4*SR <= clip.stop_at + clip.fade_out//2 < 4*SR + SR//4)
        self.assertEqual(mixer.positions[('a', 0)], clip.stop_at/SR)
        self.assertGreater(np.std(audio[2*SR:3*SR]), .01)
        self.assertFalse(np.any(audio[3*SR + mixer.LIM_LOOKAHEAD:]))
        self.assertFalse(mixer.clips)

    def test_queued_switch_measures_from_execution_and_keeps_onset(self):
        apply_engine({'dynamic_stroke_end': True})
        self.audio.fill(0)
        mixer, old = self.playing()
        mixer.busy_until = SR + 4800
        mixer.submit({'op': 'bed', 'tool': 'b'})
        mixer.step(4800)
        self.assertIsNone(old.stop_at)
        start = mixer.t
        mixer.step(4800)
        self.assertEqual((old.stop_at - start, old.fade_out), (9600, 10560))
        new = mixer._current()
        self.assertEqual(new.mix_start, old.stop_at + 28800)
        self.assertEqual(new.src_i0, 0)
        self.assertEqual(mixer.busy_until, new.mix_start)

    def test_now_overtakes_but_still_fades(self):
        apply_engine({'dynamic_stroke_end': True})
        mixer, old = self.playing()
        mixer.busy_until = 2*SR
        mixer.submit({'op': 'bed', 'tool': 'b'})
        mixer.submit({'op': 'stop', 'now': True})
        mixer.step(4800)
        self.assertTrue(mixer.paused)
        self.assertEqual(len(mixer.queue), 1)
        self.assertEqual(old.fade_out, 3840)
        self.assertGreater(old.stop_at, 3*SR)

    def test_superseded_switch_reuses_outgoing_fade(self):
        apply_engine({'dynamic_stroke_end': True})
        mixer, old = self.playing()
        mixer.submit({'op': 'bed', 'tool': 'b'})
        mixer.step(4800)
        pending = mixer._current()
        self.assertGreater(pending.mix_start, mixer.t)
        release = (old.stop_at, old.fade_out)
        self.assertEqual(release[1], 3840)
        mixer.submit({'op': 'stop', 'now': True})
        mixer.step(4800)
        self.assertNotIn(pending, mixer.clips)
        self.assertEqual((old.stop_at, old.fade_out), release)
        self.assertEqual(mixer.busy_until, old.stop_at)
        self.assertTrue(mixer.paused)

    def test_preserve_other_stop_paths(self):
        for setting in ({'search_s': 2}, {'bed_fade_out_ms': 150}):
            apply_engine({'dynamic_stroke_end': True, **setting})
            mixer, old = self.playing()
            expected = (mixer._stop_point(old), old.fade_out)
            mixer.submit({'op': 'stop'})
            mixer.step(4800)
            self.assertEqual((old.stop_at, old.fade_out), expected)
        apply_engine({'dynamic_stroke_end': True})
        for case in ('pair', 'auto', 'same', 'tail', 'mouth'):
            mixer, old = self.playing()
            cmd = {'op': 'stop'}
            if case == 'pair':
                with patch('threading.Thread.start'):
                    mixer.setup_pair('R', 'partner')
            elif case == 'auto':
                cmd = {'op': 'bed', 'tool': 'b', 'auto': True}
            elif case == 'same':
                cmd = {'op': 'bed', 'tool': 'a'}
            elif case == 'tail':
                mixer.t = 9 * SR
            else:
                mixer.catalog['tools']['a']['mouth'] = True
            expected = (mixer._stop_point(old), old.fade_out)
            mixer.submit(cmd)
            mixer.step(4800)
            self.assertEqual((old.stop_at, old.fade_out), expected, case)

    def test_resume_uses_saved_source_time_then_original_onset(self):
        apply_engine({'dynamic_stroke_end': True})
        mixer, old = self.playing()
        # Use a long catalog span to exercise the real >30 s resume rule.
        old.span.source['spans'][0].update(start=7, end=77)
        old.span.t0 = 7
        mixer._last = ('a', 'both')
        mixer.submit_seq([{'op': 'stop'}, {'op': 'resume'}])
        mixer.step(4800)
        saved = mixer.positions[('a', 0)]
        self.assertEqual(saved, 7 + old.src_index(old.stop_at)/SR)
        with patch.object(engine.Span, 'prefetch'):
            for _ in range(45):
                if not mixer.queue:
                    break
                mixer.step(4800)
        self.assertFalse(mixer.queue)
        resumed = mixer._current()
        self.assertEqual(resumed.span.base, int((saved - 7)*SR))
        self.assertEqual(resumed.src_i0, resumed.span.base + mixer._onset(resumed.span))
        self.assertEqual(resumed.fade_out, SR//5)

    def test_double_protection_uses_repeated_long_gaps(self):
        # A 100 ms dip within one stroke, then two 320 ms gaps between strokes.
        x = np.random.default_rng(503).normal(0, .03, (4 * SR, 2))
        for start, width in [(32, 10), (190, 32), (255, 25)]:
            x[start * 480:(start + width) * 480] *= .001
        first, _ = engine.stroke.dynamic_end(x)
        protected, _ = engine.stroke.dynamic_end(x, protect_double=True)
        self.assertLess(first, SR // 2)
        self.assertTrue(1.85 * SR < protected < 2.22 * SR)
