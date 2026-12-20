"""Controlled completion order, synthetic sources only. No audio device."""
import copy
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from asmr_as_code import engine as e, config


class StageTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(config.apply_engine, copy.deepcopy(e.CFG))
        config.apply_engine(dict(stage_transitions=True, async_bed=True, yield_auto=True))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = d = Path(tmp.name)
        sources = []
        for tool in 'abc':
            for side in 'LR':
                key = tool + side
                (d/key).write_bytes(b'1')
                sources.append(dict(id=key, file=key, status='approved',
                                    spans=[dict(start=0, end=16, tool=tool, side=side)]))
        (d/'cat').write_text(json.dumps(dict(tools={t:{} for t in 'abc'}, sources=sources)))
        self.enter = threading.Event()
        self.go = threading.Event()
        self.fail = False
        self.calls = []
        def decode(span, i, n):
            key = span.source['id']
            self.calls.append((key, threading.current_thread().name))
            if key == 'bR':
                self.enter.set()
                if not self.go.wait(5):
                    raise RuntimeError('mixer blocked')
                if self.fail:
                    raise ValueError('second ear failed')
            return np.full((16*48000, 2), .015, dtype='f')
        for p in (patch.object(e.Span,'_decode',decode),patch.object(e.mix,'to_lufs',return_value=(None,-28)),
                  patch.object(e.Engine,'_warm_envelopes',lambda s:None),patch.object(e,'log',lambda s:None)):
            p.start()
            self.addCleanup(p.stop)
        self.m = m = e.Engine(d/'cat')
        self.addCleanup(m.loader.shutdown)
        self.addCleanup(self.go.set)

    def start(self, duo=True):
        m = self.m
        if duo:
            m.setup_pair('L','other')
        cmd = dict(op='bed',tool='a',side='L')
        m.reserve_opening(cmd)
        m.reserved['loading'].result(timeout=4)
        for j in range(3):
            self.assertFalse(m.step(4800).any())
        self.assertFalse(m.clips or m.voices or m.queue)
        m.submit(cmd)
        for j in range(12):
            m.step(4800)
        self.old = list(m.clips)
        self.assertEqual(len(self.old),1+duo)

    def begin(self):
        self.start()
        self.m.submit(dict(op='bed',tool='b'))
        self.m.step(4800)
        self.assertTrue(self.enter.wait(2))
        self.assertEqual(self.old,self.m.clips)
        self.assertFalse(any(c.stop_at for c in self.old))
        self.assertFalse(self.m.positions)
        self.assertFalse(any(name=='MainThread' for key,name in self.calls))
        return self.m.queue[0]['loading']

    def finish(self, future):
        self.go.set()
        future.result(timeout=4)
        self.m.step(4800)

    def test_pair_late_atomic(self):
        f = self.begin()
        m = self.m
        with patch.object(m,'_stop_point',side_effect=lambda c:m.t+9600):
            while m.t <= max(m.queue[0]['cuts'].values()):
                m.step(4800)
            self.assertFalse(any(c.stop_at for c in self.old))
            now = m.t
            self.finish(f)
            self.assertEqual([c.stop_at for c in self.old],[now+9600]*2)
        self.assertEqual(m._lane_clip().mix_start-m._current().mix_start,14400)

    def test_second_ear_failure(self):
        f = self.begin()
        self.fail = True
        self.go.set()
        with self.assertRaises(ValueError):
            f.result(timeout=3)
        self.m.step(4800)
        self.assertEqual(self.old,self.m.clips)
        self.assertFalse(self.m.queue or self.m.positions)

    def test_changed_while_loading(self):
        f = self.begin()
        (self.root/'bL').write_bytes(b'changed')
        self.finish(f)
        self.assertEqual(self.old,self.m.clips)
        self.assertFalse(self.m.positions)

    def test_partner_stop(self):
        f = self.begin()
        m = self.m
        m.submit(dict(op='stop',who='other'))
        m.step(4800)
        self.finish(f)
        self.assertTrue(m.plane['paused'])
        self.assertIsNone(m._lane_clip())
        self.assertEqual(m._current().span.tool,'b')

    def test_main_stop(self):
        f = self.begin()
        m = self.m
        m.submit(dict(op='stop',now=True))
        m.step(4800)
        self.go.set()
        f.result(timeout=3)
        for i in range(55):
            m.step(4800)
        self.assertTrue(m.paused)
        self.assertIsNone(m._current())
        self.assertEqual(m._lane_clip().span.tool,'b')

    def test_replace(self):
        f = self.begin()
        m = self.m
        m.submit(dict(op='bed',tool='c'))
        m.step(4800)
        self.finish(m.queue[0]['loading'])
        self.assertTrue(f.done())
        self.assertEqual([m._current().span.tool,m._lane_clip().span.tool],['c','c'])
        self.assertNotIn('b',[c.span.tool for c in m.clips])

    def test_delayed_line(self):
        self.start(False)
        m = self.m
        with patch.object(m,'_prepare_voice',return_value=None):
            it = m._submit(dict(op='bed',tool='b',side='R',say=dict(text='test')))
        m.step(4800)
        self.finish(it['loading'])
        self.assertFalse(m.spoken or self.old[0].stop_at)
        it['voice'] = np.full((48000,2),.02)
        it['ready'].set()
        m.step(4800)
        self.assertEqual(len(m.spoken),1)
        self.assertGreaterEqual(m._current().mix_start,m.spoken[0][1]+28800)

    def test_stop_before_line(self):
        self.start(False)
        m = self.m
        with patch.object(m,'_prepare_voice',return_value=None):
            it = m._submit(dict(op='bed',tool='b',side='R',say=dict(text='cancel')))
        m.step(4800)
        self.assertTrue(self.enter.wait(2))
        m.submit(dict(op='stop',now=True))
        m.step(4800)
        it['voice'] = np.full((48000,2),.02)
        it['ready'].set()
        self.finish(it['loading'])
        self.assertFalse(m.queue or m.spoken or m._current())
        self.assertTrue(m.paused)

    def test_discard_opening(self):
        m = self.m
        m.reserve_opening(dict(op='bed',tool='b',side='R'))
        self.assertTrue(self.enter.wait(2))
        f = m.reserved['loading']
        m.discard()
        self.finish(f)
        self.assertFalse(m.reserved or m.clips or m.queue)

    def test_split_uses_new_main(self):
        m = self.m
        m.catalog['tools']['a']['pair'] = 'split'
        m.sources = m.sources[:1]
        m.sources[0]['spans'][0].update(side='both',end=16)
        with patch.object(m,'_stagger',return_value=2.) as stagger:
            self.start()
            stagger.assert_called_once()
            self.assertEqual(stagger.call_args.args[-1],0)
        self.assertTrue(m._lane_clip().span.staggered)
        self.assertEqual([c.span.side for c in m.clips],['L','R'])

    def test_both_stopped_no_old_line(self):
        self.start()
        m = self.m
        with patch.object(m,'_prepare_voice',return_value=None):
            it = m._submit(dict(op='bed',tool='b',say=dict(text='cancel')))
        m.step(4800)
        self.assertTrue(self.enter.wait(2))
        m.submit(dict(op='stop',now=True))
        m.submit(dict(op='stop',who='other'))
        m.step(4800)
        it['voice'] = np.full((48000,2),.02)
        it['ready'].set()
        self.finish(it['loading'])
        for j in range(50):
            m.step(4800)
        self.assertFalse(m.queue or m.spoken or m._current() or m._lane_clip())

    def test_reserved_server_end_reopen(self):
        from types import SimpleNamespace
        from asmr_as_code import server
        d = str(self.root)
        srv = server.Server(SimpleNamespace(hls=d+'/hls',state_dir=d,daily_chars=1000,
                            voices={'main':{}},partner_voice='other',tts='fake',catalog=self.root/'cat',
                            public_url='offline',ready_timeout=120,notify_url=None))
        srv._sync_stream = lambda *a:None
        srv.open(dict(tool='b',side='R'))
        self.assertTrue(self.enter.wait(2))
        old = srv.engine
        f = old.reserved['loading']
        srv.end({})
        self.assertIsNone(old.reserved)
        srv.open(dict(tool='a',side='L'))
        self.addCleanup(srv.engine.loader.shutdown)
        self.go.set()
        f.result(timeout=4)
        srv.engine.reserved['loading'].result(timeout=4)
        self.assertFalse(old.queue or old.clips or srv.engine.step(4800).any())
        srv._listening = lambda now:True
        for delay in (0,2):
            if delay:
                srv.open_seen -= delay
            with patch.object(srv.stopping,'wait',side_effect=[False,True]):
                srv.watch()
        srv.engine.step(4800)
        self.assertEqual(srv.engine._current().span.tool,'a')
        self.assertEqual(srv.state,'live')

    def test_priority_stop_before_first_poll(self):
        self.start(False)
        m = self.m
        m.submit(dict(op='bed', tool='c', side='R'))
        m.submit(dict(op='stop', now=True))
        m.step(4800)
        self.assertTrue(m.paused)
        self.assertFalse(m.queue, 'the unstarted switch would resume after stop')

    def test_partner_stop_before_first_poll(self):
        self.start()
        m = self.m
        m.submit(dict(op='bed', tool='c'))
        m.submit(dict(op='stop', who='other', now=True))
        m.step(4800)
        if m.queue:
            m.queue[0]['loading'].result(timeout=3)
            m.step(4800)
        self.assertTrue(m.plane['paused'])
        self.assertIsNone(m._lane_clip())
        self.assertEqual(m._current().span.tool, 'c')
