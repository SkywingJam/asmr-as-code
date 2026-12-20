"""Live defaults and offline compatibility, without an audio device."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from asmr_as_code import config, engine, levels, server, simulate


class LiveConfigTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(config.apply_engine, copy.deepcopy(engine.CFG))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.catalog = self.root / 'sounds.json'
        self.catalog.write_text(json.dumps(dict(sources=[], tools={})))

    def test_server_uses_catalog_index_and_live_defaults(self):
        path = self.root / 'sounds.levels.json'
        path.write_text(json.dumps(dict(schema=1, rows={'test': {}})))
        args = server.arguments(['--catalog', str(self.catalog)])
        m = engine.Engine(args.catalog)
        self.addCleanup(m.discard)
        self.assertTrue(m.stage)
        self.assertTrue(engine.CFG['dynamic_stroke_end'] and engine.CFG['yield_auto'])
        self.assertEqual(engine.CFG['span_cache'], 'pcm')
        self.assertEqual(m.levels, {'test': {}})

    def test_explicit_overrides_and_relative_index(self):
        cfg = self.root / 'config.json'
        cfg.write_text(json.dumps({'engine': dict(async_bed=False, bed_levels='relative.json',
                                                  dynamic_stroke_end=False, span_cache='off')}))
        server.arguments(['--config', str(cfg)])
        self.assertEqual(engine.CFG['bed_levels'], str(self.root.resolve() / 'relative.json'))
        self.assertFalse(engine.CFG['async_bed'] or engine.CFG['dynamic_stroke_end'])
        self.assertEqual(engine.CFG['span_cache'], 'off')

    def test_invalid_settings_are_rejected(self):
        for key, value in [('async_bed', 1), ('dynamic_stroke_end', 'false'), ('stage_transitions', 'false'),
                           ('span_cache', 'unlimited'), ('bed_levels', [1])]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                config.apply_engine({key: value})

    def test_malformed_index_falls_back(self):
        path = self.root / 'bad.json'
        for doc in ([], None, {'schema': 1}, {'schema': 1, 'rows': []}):
            path.write_text(json.dumps(doc))
            self.assertEqual(levels.read(path), {})

    def test_offline_render_does_not_race_a_live_loader(self):
        scene = self.root / 'scene.json'
        scene.write_text(json.dumps(dict(duration=0.1, catalog=self.catalog.name, events=[],
                                         engine=dict(async_bed=True, stage_transitions=True))))
        with patch.object(engine, 'ThreadPoolExecutor', side_effect=AssertionError('async render')):
            y = simulate.render(scene, self.root / 'out.wav')
        self.assertEqual(y.shape, (4800, 2))
        self.assertFalse(np.any(y))

    def test_index_builder_matches_the_server_and_respects_file_changes(self):
        from asmr_as_code import index_beds

        config.apply_engine()
        audio = self.root / 'clip'
        audio.write_bytes(b'a')
        span = dict(start=0, end=10, tool='brush', side='L')
        src = dict(id='one', file=audio.name, status='approved', spans=[span])
        catalog = json.dumps(dict(sources=[src], tools={'brush': {}}))
        self.catalog.write_text(catalog)
        with self.assertRaises(ValueError):
            index_beds.build(self.catalog, self.catalog)
        self.assertEqual(self.catalog.read_text(), catalog)
        data = np.full((4 * engine.SR, 2), .01, dtype='f')
        with patch.object(engine.Span, '_decode', return_value=data), \
                patch.object(engine.mix, 'to_lufs', return_value=(None, -23)) as meter:
            index_beds.build(self.catalog)
            args = server.arguments(['--catalog', str(self.catalog)])
            m = engine.Engine(args.catalog)
            self.addCleanup(m.discard)
            got, _, _ = m._load_bed(m.sources[0], 0, 0)
            self.assertAlmostEqual(got[2].gain, 10 ** (-5 / 20))
            self.assertEqual(meter.call_count, 1)
            audio.write_bytes(b'changed')
            m._load_bed(m.sources[0], 0, 0)
            self.assertEqual(meter.call_count, 2)
