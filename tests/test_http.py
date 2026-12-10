"""Run a real HTTP server and ffmpeg encoder on generated audio, then fetch and decode HLS."""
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
import numpy as np
from tools.make_demo import generate
ROOT = Path(__file__).resolve().parents[1]

class HTTPTests(unittest.TestCase):

    def test_full_hls_session_and_reopen(self):
        output = ROOT / 'examples' / 'out'
        output.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='http-', dir=output) as folder:
            folder = Path(folder)
            catalog = generate(folder / 'audio')
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            config = folder / 'config.json'
            config.write_text(json.dumps({'server': {'catalog': str(catalog), 'state_dir': str(folder / 'state'), 'port': port, 'ready_timeout': 20, 'idle': 20, 'tts': 'fake'}, 'timing': {'OPENING_PAUSE_S': 0.2, 'CLOSE_TAIL_S': 0.2}}))
            base = 'http://127.0.0.1:%d' % port

            def request(path, body=None):
                req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, headers={'Content-Type': 'application/json'})
                with urllib.request.urlopen(req, timeout=12) as response:
                    return response.read()

            def state():
                return json.loads(request('/state'))

            def wait_for(fn, seconds=20):
                deadline = time.monotonic() + seconds
                while time.monotonic() < deadline:
                    value = fn()
                    if isinstance(value, np.ndarray) or value:
                        return value
                    time.sleep(0.15)
                self.fail('condition did not become true before deadline')
            stop, chunks, errors = (threading.Event(), [], [])
            thread = None
            with open(folder / 'server.log', 'w') as log:
                process = subprocess.Popen([sys.executable, '-m', 'asmr_as_code.server', '--config', str(config)], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                try:

                    def started():
                        if process.poll() is not None:
                            self.fail('server exited: ' + (folder / 'server.log').read_text())
                        try:
                            return state()
                        except (urllib.error.URLError, ConnectionError):
                            return False
                    initial = wait_for(started)
                    self.assertEqual(initial['session'], 'off')
                    tools = json.loads(request('/tools'))
                    self.assertIn('keyboard', [t['tool'] for t in tools])
                    self.assertIn(b'<audio', request('/'))
                    opened = json.loads(request('/cmd', {'op': 'open', 'tool': 'keyboard', 'side': 'L', 'say': {'text': 'hello'}}))
                    self.assertEqual(opened['state'], 'ready')

                    def listener():
                        seen = set()
                        while not stop.is_set():
                            try:
                                playlist = request('/hls/session/live.m3u8?e=' + initial['epoch']).decode()
                                self.assertIn('#EXTM3U', playlist)
                                for name in re.findall('^(seg\\S+\\.ts)$', playlist, re.M):
                                    if name not in seen:
                                        seen.add(name)
                                        chunks.append(request('/hls/session/' + name))
                            except urllib.error.HTTPError as error:
                                if error.code != 404:
                                    errors.append(str(error))
                            except Exception as error:
                                errors.append(str(error))
                            stop.wait(0.3)
                    thread = threading.Thread(target=listener, daemon=True)
                    thread.start()
                    wait_for(lambda: state()['session'] == 'live')
                    wait_for(lambda: state()['now_playing'] is not None and (not state()['queue']))
                    for body in ([], {'op': 'say', 'voice': 'unknown'}, {'op': 'seq', 'steps': [{'op': 'say', 'text': 'first'}, {'op': 'bed', 'tool': 'missing'}]}):
                        with self.assertRaises(urllib.error.HTTPError) as error:
                            request('/cmd', body)
                        self.assertEqual(error.exception.code, 400)
                        error.exception.close()
                    self.assertFalse(state()['queue'])
                    for cmd in ({'op': 'say', 'text': 'insert', 'mode': 'insert', 'then': {'shot': 'breath'}}, {'op': 'trim', 'db': -3}, {'op': 'side', 'side': 'R', 'say': {'text': 'move'}}):
                        self.assertTrue(json.loads(request('/cmd', cmd))['ok'])
                    self.assertTrue(json.loads(request('/cmd', {'op': 'listener', 'focus': True}))['done'])
                    def audible_hls():
                        if len(chunks) < 7:
                            return False
                        decoded = subprocess.run(['ffmpeg', '-v', 'error', '-i', 'pipe:0', '-ac', '2', '-ar', '48000', '-f', 'f32le', '-'], input=b''.join(chunks), capture_output=True, check=True).stdout
                        audio = np.frombuffer(decoded, dtype='<f4')
                        return audio if len(audio) > 48000 and np.isfinite(audio).all() and np.max(np.abs(audio)) > 0.001 else False
                    audio = wait_for(lambda: (value if isinstance(value := audible_hls(), np.ndarray) else None), seconds=25)
                    wait_for(lambda: (state()['now_playing'] or {}).get('side') == 'R')
                    self.assertEqual(state()['underruns'], 0)
                    sid = state()['session_id']
                    self.assertTrue(json.loads(request('/cmd', {'op': 'end'}))['ok'])
                    wait_for(lambda: state()['session'] == 'off', seconds=35)
                    wait_for(lambda: state()['stream'] == 'off')
                    self.assertFalse(list((folder / 'state' / 'hls').rglob('*.ts')))
                    events = json.loads(request('/events?after=0'))
                    self.assertTrue({'opened', 'listening', 'closed'} <= {e['event'] for e in events['events']})
                    self.assertEqual(len({e['id'] for e in events['events']}), len(events['events']))
                    self.assertIn('listener_present', next(e for e in events['events'] if e['event'] == 'opened'))
                    request('/cmd', {'op': 'open', 'tool': 'taps', 'side': 'R'})
                    wait_for(lambda: state()['session'] == 'live')
                    self.assertGreater(state()['session_id'], sid)
                    request('/cmd', {'op': 'end'})
                    wait_for(lambda: state()['session'] == 'off', seconds=35)
                    self.assertFalse(errors, errors)
                    print('HTTP evidence: %d HLS segments fetched; decoded %d samples; lifecycle reopened' % (len(chunks), len(audio)))
                finally:
                    stop.set()
                    if thread:
                        thread.join(15)
                    process.terminate()
                    try:
                        process.wait(12)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
                    text = (folder / 'server.log').read_text()
                    (output / 'http-server.log').write_text(text)
                    if process.returncode != 0:
                        print(text)
                    self.assertEqual(process.returncode, 0)
if __name__ == '__main__':
    unittest.main()
