"""Command rejection must happen before queuing or starting voice preparation."""
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from asmr_as_code import engine
from asmr_as_code.server import Server, arguments
from tests.test_core import OUT, run, settle
from tools.make_demo import generate


INVALID_COMMANDS = [
    ({'op': 'say'}, 'text'),
    ({'op': 'say', 'text': 42}, 'text'),
    ({'op': 'say', 'clip': []}, 'clip'),
    ({'op': 'say', 'text': 'valid', 'clip': False}, 'clip'),
    ({'op': 'say', 'text': '   '}, 'text'),
    ({'op': 'say', 'text': 'valid', 'side': 'wrong'}, 'side'),
    ({'op': 'say', 'text': 'valid', 'mode': 'wrong'}, 'mode'),
    ({'op': 'say', 'text': 'valid', 'voice': []}, 'voice'),
    ({'op': 'say', 'text': 'valid', 'pan': []}, 'pan'),
    ({'op': 'say', 'text': 'valid', 'fade_in_ms': 'bad'}, 'fade_in_ms'),
    ({'op': 'say', 'text': 'valid', 'then': 'bad'}, 'then'),
    ({'op': 'say', 'text': 'valid', 'then': {'side': 'wrong'}}, 'side'),
    ({'op': 'side', 'side': 'both'}, 'side'),
    ({'op': 'side', 'side': 'C'}, '正前方'),
    ({'op': 'bed', 'tool': 'keyboard', 'side': 'C'}, '正前方'),
    ({'op': 'stop', 'side': 'C'}, '正前方'),
    ({'op': 'say', 'text': 'valid', 'side': 'c'}, 'side'),
    ({'op': 'say', 'text': 'valid', 'side': 'C', 'then': {'shot': 'breath'}}, 'then.side'),
    ({'op': 'say', 'text': 'valid', 'then': {'side': 'C'}}, 'then.side'),
    ({'op': 'side', 'say': {'text': 'valid', 'side': 'C', 'then': {'side': 'same'}}}, 'then.side'),
    ({'op': 'bed', 'tool': 'missing'}, '音效'),
    ({'op': 'bed', 'tool': []}, 'tool'),
    ({'op': 'bed', 'tool': 'keyboard', 'side': []}, 'side'),
    ({'op': 'stop', 'say': 'bad'}, 'say'),
    ({'op': 'stop', 'say': {}}, 'text'),
    ({'op': 'stop', 'say': {'clip': 42}}, 'clip'),
    ({'op': 'stop', 'who': []}, 'who'),
]


class CommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUT.mkdir(exist_ok=True)
        cls.folder = tempfile.TemporaryDirectory(prefix='commands-', dir=OUT)
        cls.root = Path(cls.folder.name)
        cls.catalog = generate(cls.root / 'audio')

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        self.server = Server(arguments([
            '--catalog', str(self.catalog), '--state-dir',
            str(self.root / self._testMethodName), '--bind', '127.0.0.1', '--port', '0',
        ]))
        self.mixer = self.server.engine = engine.Engine(str(self.catalog), tts=self.server.tts)
        self.server.state = 'live'
        self.server.live_since = time.time()

    def assert_empty(self):
        self.assertFalse(self.mixer.queue)
        self.assertFalse(self.mixer.pqueue)
        self.assertFalse(self.mixer.inserts)
        self.assertFalse(self.mixer.talk)
        self.assertFalse(self.mixer.recent_lines)

    def test_pair_sequence_rejects_before_any_step_is_queued(self):
        self.mixer.setup_pair('L', 'partner')
        bad_steps = [
            {'op': 'stop', 'who': 'partner', 'say': 'bad'},
            {'op': 'stop', 'who': [], 'say': {'text': 'valid'}},
            {'op': 'stop', 'who': 'partner', 'say': {'text': 42}},
            {'op': 'stop', 'who': 'partner', 'say': {'text': 'valid', 'voice': []}},
        ]
        for bad in bad_steps:
            with self.subTest(step=bad):
                self.mixer = engine.Engine(str(self.catalog), tts=self.server.tts)
                self.mixer.setup_pair('L', 'partner')
                with patch.object(self.mixer, '_prepare_voice') as prepare:
                    try:
                        self.mixer.submit_seq([{'op': 'stop'}, bad])
                    except Exception as error:
                        rejected = error
                    else:
                        self.fail('invalid sequence accepted')
                    self.assert_empty()
                    prepare.assert_not_called()
                    self.assertIsInstance(rejected, ValueError)
                    self.assertIn('第 2 步', str(rejected))
        run(self.mixer, 1)
        self.assertFalse(self.mixer.paused)
        self.assertFalse(self.mixer.plane['paused'])

    def test_second_voice_may_speak_in_front_before_pairing(self):
        commands = [
            {'op': 'say', 'text': 'front', 'voice': 'partner', 'side': 'C'},
            {'op': 'talk', 'lines': ['front talk'], 'voice': 'partner', 'side': 'C'},
            {'op': 'side', 'side': 'R', 'say': {'text': 'front switch', 'voice': 'partner', 'side': 'C'}},
            {'op': 'seq', 'steps': [{'op': 'stop'}, {'op': 'say', 'text': 'front in a sequence', 'voice': 'partner', 'side': 'C'}]},
        ]
        for cmd in commands:
            with self.subTest(cmd=cmd):
                self.server.command(cmd)
        items = settle(self.mixer)
        self.assertEqual(len(items), 5)
        for item in items:
            if item['line']:
                self.assertEqual(item['line']['side'], 'C')
                self.assertTrue(item['fixed_ear'], 'a second voice stays where it is written')
        with self.assertRaisesRegex(ValueError, 'L、R 或 C'):
            self.server.command({'op': 'say', 'text': 'nowhere', 'voice': 'partner'})

    def test_hold_allows_explicit_say_and_following_stop(self):
        for pair in (False, True):
            with self.subTest(pair=pair):
                self.setUp()
                if pair:
                    self.mixer.setup_pair('L', 'partner')
                self.server.command({'op': 'hold', 's': 90})
                self.server.command({'op': 'talk', 'lines': ['idle line']})
                settle(self.mixer)
                run(self.mixer, 1)
                self.assertEqual(len(self.mixer.talk), 1)
                self.assertFalse(self.mixer.spoken)
                self.server.command({'op': 'say', 'text': 'explicit response'})
                self.server.command({'op': 'stop'})
                settle(self.mixer)
                run(self.mixer, 2)
                self.assertFalse(self.mixer.queue, 'hold must not block say or the following stop')
                self.assertTrue(self.mixer.spoken)
                self.assertTrue(self.mixer.paused)
                self.assertTrue(self.mixer.state()['held'])
                self.assertEqual(self.mixer.talk_said, 0)

    def test_http_rejects_invalid_commands_and_sequences_without_side_effects(self):
        bound = threading.Event()
        servers = []

        def bind(address, handler):
            httpd = ThreadingHTTPServer(address, handler)
            servers.append(httpd)
            bound.set()
            return httpd

        with patch('asmr_as_code.server.ThreadingHTTPServer', side_effect=bind):
            thread = threading.Thread(target=self.server.serve, daemon=True)
            thread.start()
            self.assertTrue(bound.wait(5))
            httpd = servers[0]
            try:
                url = 'http://127.0.0.1:%d/cmd' % httpd.server_port
                for command, reason in INVALID_COMMANDS:
                    for sequence in (False, True):
                        body = {'op': 'seq', 'steps': [{'op': 'stop'}, command]} if sequence else command
                        with self.subTest(body=body):
                            self.mixer = self.server.engine = engine.Engine(str(self.catalog), tts=self.server.tts)
                            before = self.mixer.n_actions
                            request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
                            try:
                                with urllib.request.urlopen(request, timeout=5) as response:
                                    status, result = response.status, json.load(response)
                            except urllib.error.HTTPError as error:
                                with error:
                                    status, result = error.code, json.load(error)
                            self.assertEqual(status, 400, result)
                            self.assertFalse(result['ok'])
                            self.assertIn(reason, result['error'])
                            self.assertIn('ValueError', result['error'])
                            self.assert_empty()
                            self.assertEqual(self.mixer.n_actions, before)
            finally:
                httpd.shutdown()
                thread.join(5)
                httpd.server_close()
                self.assertFalse(thread.is_alive())
                # Also drain buggy pre-fix preparations before deleting fixtures.
                with self.mixer.qlock:
                    pending = list(self.mixer.queue) + list(self.mixer.inserts) + list(self.mixer.talk) + list(self.mixer.pqueue)
                for item in pending:
                    self.assertTrue(item['ready'].wait(10))


class SingleVoiceTests(unittest.TestCase):
    """With only the main voice configured, the server starts and refuses just the two-voice commands."""

    @classmethod
    def setUpClass(cls):
        OUT.mkdir(exist_ok=True)
        cls.folder = tempfile.TemporaryDirectory(prefix='single-voice-', dir=OUT)
        cls.root = Path(cls.folder.name)
        cls.catalog = generate(cls.root / 'audio')

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        from asmr_as_code.config import validate_server
        args = arguments(['--catalog', str(self.catalog), '--state-dir', str(self.root / self._testMethodName), '--port', '0'])
        args.voices = {'main': {}}
        validate_server(vars(args))
        self.server = Server(args)

    def test_two_voice_commands_are_refused(self):
        with self.assertRaisesRegex(ValueError, '第二个声音'):
            self.server.command({'op': 'open', 'tool': 'keyboard', 'side': 'L', 'duo': True})
        self.assertEqual(self.server.state, 'off')
        self.server.engine = engine.Engine(str(self.catalog), tts=self.server.tts)
        self.server.state, self.server.live_since = 'live', time.time()
        for cmd in ({'op': 'say', 'text': 'hi', 'voice': 'partner', 'side': 'R'},
                    {'op': 'stop', 'who': 'partner'},
                    {'op': 'seq', 'steps': [{'op': 'stop'}, {'op': 'say', 'text': 'hi', 'voice': 'partner', 'side': 'R'}]}):
            with self.subTest(cmd=cmd):
                with self.assertRaisesRegex(ValueError, 'partner'):
                    self.server.command(cmd)
        self.assertFalse(self.server.engine.queue)

    def test_one_voice_session_still_runs(self):
        self.server.engine = engine.Engine(str(self.catalog), tts=self.server.tts)
        self.server.state, self.server.live_since = 'live', time.time()
        out = self.server.command({'op': 'say', 'text': 'hi', 'mode': 'insert'})
        self.assertTrue(out.get('ok', True))


if __name__ == '__main__':
    unittest.main()
