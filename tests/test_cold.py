"""A real single worker, synthetic stereo and a deterministic gate, no device I/O."""
import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np

from asmr_as_code import engine as e, config, levels


class ColdTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(config.apply_engine, copy.deepcopy(e.CFG))
        config.apply_engine(dict(dynamic_stroke_end=True, async_bed=True, span_cache='pcm', yield_auto=True))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = d = Path(tmp.name)
        sources = []
        for tool in 'abc':
            (d/tool).write_bytes(b'1')
            sp = dict(start=0, end=12, tool=tool, side='both')
            sources.append(dict(id=tool, file=tool, status='approved', spans=[sp]))
        (d/'cat').write_text(json.dumps(dict(sources=sources, tools={t:{} for t in 'abc'})))
        self.gate, self.entered = threading.Event(), threading.Event()
        audio = np.random.default_rng(42).normal(0, .03, (12*48000,2)).astype('f')
        audio[2*48000:2*48000+10000] = 0
        self.calls = []
        def decode(span,i,n):
            self.calls.append((span.tool,threading.current_thread().name))
            if span.tool=='b':
                self.entered.set()
                if not self.gate.wait(3):
                    raise RuntimeError('blocked mixer')
            return audio.copy()
        for x in (patch.object(e.Span,'_decode',decode),patch.object(e.mix,'to_lufs',return_value=(None,-28))):
            x.start()
            self.addCleanup(x.stop)
        self.p = p = e.Engine(d/'cat')
        self.addCleanup(p.loader.shutdown)
        self.addCleanup(self.gate.set)
        p.submit(dict(op='bed',tool='a'))
        for i in range(10):
            p.step(4800)
        self.old=p._current()

    def begin(self):
        self.p.submit(dict(op='bed',tool='b'))
        self.p.step(4800)
        self.assertTrue(self.entered.wait(1))
        self.assertIsNone(self.old.stop_at)
        self.assertEqual(self.old.fade_out,9600)
        self.assertFalse(self.p.positions)
        self.assertNotEqual(self.calls[-1][1],threading.current_thread().name)
        return self.p.queue[0]['loading']

    def release(self,f):
        self.gate.set()
        f.result(timeout=3)

    def test_exact_early_and_hot(self):
        f=self.begin()
        at=self.p.queue[0]['release'][1]
        self.release(f)
        self.p.step(4800)
        self.assertEqual(self.old.stop_at,at)
        self.assertEqual(self.p._current().mix_start,at+28800)
        self.assertEqual(self.p.positions[('a',0)],self.old.src_index(at)/48000)
        self.p._pick_span('b','both')
        self.assertEqual(len(self.calls),2)

    def test_late_does_not_fade_in_past(self):
        f=self.begin()
        at=self.p.queue[0]['release'][1]
        while self.p.t<=at+24000:
            self.p.step(4800)
        self.assertIsNone(self.old.stop_at)
        now=self.p.t
        self.release(f)
        self.p.step(4800)
        self.assertGreaterEqual(self.old.stop_at,now+9600)

    def test_stop_while_loading(self):
        f=self.begin()
        self.p.submit(dict(op='stop',now=True))
        self.p.step(4800)
        self.assertTrue(self.p.paused and not self.p.queue)
        self.release(f)
        for i in range(50):
            y=self.p.step(4800)
        self.assertFalse(y.any() or self.p.clips)

    def test_supersede_in_flight(self):
        f=self.begin()
        self.p.submit(dict(op='bed',tool='c'))
        self.p.step(4800)
        self.release(f)
        self.p.queue[0]['loading'].result(timeout=2)
        self.p.step(4800)
        self.assertEqual(self.p._current().span.tool,'c')
        self.assertFalse(any(c.span.tool=='b' for c in self.p.clips))

    def test_replaced_before_commit(self):
        f=self.begin()
        self.release(f)
        (self.dir/'b').write_bytes(b'new')
        self.p.step(4800)
        self.assertIs(self.p._current(),self.old)
        self.assertIsNone(self.old.stop_at)
        self.assertTrue(any('file changed' in x for x in self.p.history))
        self.p.submit(dict(op='bed',tool='b'))
        self.p.step(4800)
        if self.p.queue:self.p.queue[0]['loading'].result(timeout=2)
        self.p.step(4800)
        self.assertEqual(self.p._current().span.tool,'b')
        self.assertEqual(len(self.calls),3)

    def test_failed_load_leaves_old_playing(self):
        (self.dir/'b').unlink()
        self.p.submit(dict(op='bed',tool='b'))
        self.p.step(4800)
        self.p.loader.shutdown()
        self.p.step(4800)
        self.assertFalse(self.p.queue or self.old.stop_at or self.p.positions)
        self.assertTrue(any('preparation dropped' in x for x in self.p.history))

    def test_sequence_is_not_superseded(self):
        self.p.submit_seq([dict(op='bed',tool='b'),dict(op='stop')])
        self.p.step(4800)
        self.assertEqual(len(self.p.queue),2)
        self.release(self.p.queue[0]['loading'])
        self.p.step(4800)
        self.assertEqual(self.p._current().span.tool,'b')
        for i in range(85):
            self.p.step(4800)
        self.assertFalse(self.p.queue or self.p.clips)
        self.assertTrue(self.p.paused)

    def test_stale_curve_is_ignored(self):
        src=self.p.sources[0]
        key=levels.key(src,0)
        row=dict(sig=levels.signature(src,0,e.CFG),points=[[0,-30],[48000,-29]])
        def lookup():return levels.lookup({key:row},src,0,24000,e.CFG)
        self.assertEqual(lookup(),-29.5)
        row['points']=[[0,-30],[48000,float('nan')]]
        self.assertIsNone(lookup())
        row['points']=[[0,-30],[48000,-29]]
        e.CFG['far_cap_db']=-17
        self.assertIsNone(lookup())

    def test_auto_not_lost_when_source_finishes_during_decode(self):
        # Short clip is about to finish. No manual command supersedes it.
        p=self.p
        self.old.span.n_total=self.old.src_index(p.t)+24000
        self.old.span.tool='b'
        p.step(4800)
        p.step(4800)
        self.assertTrue(self.entered.wait(1))
        f=p.queue[0]['loading']
        for _ in range(6):
            p.step(4800)
        self.assertNotIn(self.old,p.clips)
        self.release(f)
        p.step(4800)
        self.assertIsNotNone(p._current())
        self.assertEqual(p._current().span.tool,'b')

    def test_natural_stop_keeps_ready_manual_bed(self):
        self.release(self.begin())
        self.p.submit(dict(op='stop'))
        self.p.step(4800)
        self.assertEqual(self.p._current().span.tool,'b')
        self.assertEqual(len(self.p.queue),1)

    def test_ordinary_stop_does_not_wait_for_unready_bed(self):
        f=self.begin()
        self.p.submit(dict(op='stop'))
        self.p.step(4800)
        self.assertTrue(self.p.paused and not self.p.queue)
        self.release(f)
        self.assertFalse(self.p._current())
