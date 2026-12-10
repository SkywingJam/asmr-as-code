"""Drive a real local server through the agent skill script skills/asmr/asmr.py."""
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

from tools.make_demo import generate

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills' / 'asmr' / 'asmr.py'


class SkillScriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        output = ROOT / 'examples' / 'out'
        output.mkdir(exist_ok=True)
        cls.folder = tempfile.TemporaryDirectory(prefix='skill-', dir=output)
        folder = Path(cls.folder.name)
        catalog = generate(folder / 'audio')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        config = folder / 'config.json'
        config.write_text(json.dumps({
            'server': {'catalog': str(catalog), 'state_dir': str(folder / 'state'), 'port': port, 'bind': '127.0.0.1',
                       'ready_timeout': 30, 'idle': 30, 'tts': 'fake', 'voices': {'main': {}, 'partner': {}},
                       'action_reminder_median': 0.03, 'action_reminder_again_median': 0.03},
            'timing': {'OPENING_PAUSE_S': 0.2, 'CLOSE_TAIL_S': 0.2}}))
        cls.base = 'http://127.0.0.1:%d' % port
        cls.log = open(folder / 'server.log', 'w')
        cls.process = subprocess.Popen([sys.executable, '-m', 'asmr_as_code.server', '--config', str(config)], cwd=ROOT,
                                       stdout=cls.log, stderr=subprocess.STDOUT, start_new_session=True)
        deadline = time.monotonic() + 20
        while True:
            try:
                cls.epoch = cls.get('/state')['epoch']
                break
            except (urllib.error.URLError, ConnectionError):
                if cls.process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError('server did not start: ' + (folder / 'server.log').read_text())
                time.sleep(0.2)
        cls.stop = threading.Event()
        cls.listener = threading.Thread(target=cls.listen, daemon=True)
        cls.listener.start()

    @classmethod
    def tearDownClass(cls):
        cls.stop.set()
        cls.listener.join(10)
        cls.process.terminate()
        try:
            cls.process.wait(12)
        except subprocess.TimeoutExpired:
            os.killpg(cls.process.pid, signal.SIGKILL)
            cls.process.wait()
        cls.log.close()
        cls.folder.cleanup()

    @classmethod
    def get(cls, path):
        with urllib.request.urlopen(cls.base + path, timeout=12) as response:
            return json.loads(response.read())

    @classmethod
    def listen(cls):
        """A listener pulling the playlist while a session is open, like the browser page."""
        while not cls.stop.wait(0.5):
            try:
                if cls.get('/state')['session'] in ('ready', 'opening', 'live', 'closing'):
                    with urllib.request.urlopen(cls.base + '/hls/session/live.m3u8?e=' + cls.epoch, timeout=12) as r:
                        r.read()
            except Exception:
                pass

    def asmr(self, *args, ok=True):
        env = dict(os.environ, ASMR_URL=self.base)
        env.pop('ASMR_WHO', None)
        run = subprocess.run([sys.executable, '-I', str(SCRIPT), *args], capture_output=True, text=True, env=env, timeout=30)
        if ok:
            self.assertEqual(run.returncode, 0, 'asmr %s failed: %s%s' % (' '.join(args), run.stdout, run.stderr))
        return run

    def wait_for(self, fn, seconds=25):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            value = fn()
            if value:
                return value
            time.sleep(0.2)
        self.fail('condition did not become true before deadline; state: %s' % json.dumps(self.get('/state'), ensure_ascii=False)[:800])

    def setUp(self):
        # A failed test may leave its session open; each test starts with none.
        if self.get('/state')['session'] != 'off':
            urllib.request.urlopen(urllib.request.Request(self.base + '/cmd', data=b'{"op":"end"}'), timeout=12).read()
            self.wait_for(lambda: self.get('/state')['session'] == 'off', seconds=60)

    def settled(self):
        s = self.get('/state')
        return s['session'] == 'live' and not s['queue'] and s['now_playing'] is not None and s['idle']

    def test_1_solo_session(self):
        out = self.asmr('tools').stdout
        self.assertIn('keyboard', out)
        self.assertIn('合成键盘', out)
        self.assertIn('左耳/右耳', out)
        events_before = self.get('/events?after=0')['next']

        out = self.asmr('open', 'keyboard', 'L', 'hello, keyboard on the left').stdout
        self.assertIn(self.base, out)
        state = self.get('/state')
        self.assertEqual(state['session'] in ('ready', 'opening', 'live'), True)
        self.wait_for(self.settled)
        state = self.get('/state')
        self.assertEqual(state['now_playing']['tool'], 'keyboard')
        self.assertEqual(state['now_playing']['side'], 'L')

        self.asmr('say', 'a line right now', '--insert', '--breath')
        run = self.asmr('swap', ok=False)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('双', run.stderr)
        self.asmr('side', 'moving over')
        self.wait_for(lambda: (self.get('/state')['now_playing'] or {}).get('side') == 'R' and self.settled())

        self.asmr('stop', 'pausing here', 'then', 'bed', 'taps', 'L', 'taps on the left')
        self.wait_for(lambda: (self.get('/state')['now_playing'] or {}).get('tool') == 'taps' and self.settled())
        self.assertEqual(self.get('/state')['now_playing']['side'], 'L')

        out = self.asmr('talk', 'first part', 'second part', 'R').stdout
        self.assertIn('2 段', out)
        self.assertGreaterEqual(self.get('/state')['talk'] + self.get('/state')['talk_said'], 2)
        self.asmr('say', 'straight in front', 'C')
        run = self.asmr('say', 'front with a breath', 'C', '--breath', ok=False)
        self.assertIn('then.side', run.stderr)
        run = self.asmr('bed', 'keyboard', 'C', ok=False)
        self.assertIn('正前方', run.stderr)
        self.asmr('hold', '30')
        self.assertTrue(self.get('/state')['held'])
        self.asmr('say', 'answering the listener', '--insert', '--fresh')
        self.asmr('release')
        self.assertFalse(self.get('/state')['held'])

        out = self.asmr('quieter').stdout
        self.assertIn('小 3 dB', out)
        self.asmr('louder')

        out = self.asmr('status').stdout
        self.assertIn('进行中', out)
        self.assertIn('听众在听', out)
        self.assertIn('taps', out)

        def reminded():
            return any(e['event'] == 'action_reminder' for e in self.get('/events?after=%d' % events_before)['events'])
        self.wait_for(reminded, seconds=30)
        out = self.asmr('events', '--after', str(events_before)).stdout
        self.assertIn('opened', out)
        self.assertIn('听众开始听了', out)
        self.assertIn('action_reminder', out)
        self.assertIn('没用过', out)
        nxt = int(re.search(r'下次用 --after (\d+)', out).group(1))
        self.assertEqual(nxt, self.get('/events?after=0')['next'])

        out = self.asmr('end', 'goodnight', '--breath').stdout
        self.assertIn('收尾', out)
        self.wait_for(lambda: self.get('/state')['session'] == 'off', seconds=40)
        out = self.asmr('events', '--after', str(nxt)).stdout
        self.assertIn('这一场结束了', out)

    def test_2_errors(self):
        run = self.asmr('bed', 'no_such_tool', ok=False)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('现在没有在进行的 ASMR', run.stderr)
        run = self.asmr('open', 'no_such_tool', 'L', 'hi', ok=False)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('no_such_tool', run.stderr)
        self.assertIn('没有这个音效', run.stderr)
        run = self.asmr('say', 'hi', '--loud', ok=False)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('--loud', run.stderr)
        run = self.asmr('events', '--after', 'x', ok=False)
        self.assertNotEqual(run.returncode, 0)
        env = dict(os.environ, ASMR_URL='http://127.0.0.1:9')
        run = subprocess.run([sys.executable, '-I', str(SCRIPT), 'status'], capture_output=True, text=True, env=env, timeout=30)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('连不上推流服务', run.stderr)
        self.assertEqual(self.get('/state')['session'], 'off')

    def test_3_duo_session(self):
        out = self.asmr('tools', '--duo').stdout
        self.assertIn('keyboard', out)
        out = self.asmr('open', 'keyboard', 'L', 'two of us tonight', '--duo', '--day').stdout
        self.assertIn('双人场次（白天）', out)
        self.assertIn('main 在左耳', out)
        self.assertIn('partner 在右耳', out)
        self.wait_for(lambda: self.get('/state')['session'] == 'live')
        self.wait_for(lambda: self.get('/state')['idle'])
        ears = self.get('/state')['pair']['ears']
        self.assertEqual(ears, {'main': 'L', 'partner': 'R'})
        self.asmr('swap', 'changing places')
        self.wait_for(lambda: self.get('/state')['pair']['swaps'] == 1 and self.get('/state')['idle'])
        self.assertEqual(self.get('/state')['pair']['ears'], {'main': 'R', 'partner': 'L'})
        out = self.asmr('status').stdout
        self.assertIn('双人场次：main 在右耳', out)
        self.assertIn('换过 1 次边', out)
        self.asmr('end', 'bye')
        self.wait_for(lambda: self.get('/state')['session'] == 'off', seconds=60)


if __name__ == '__main__':
    unittest.main()
