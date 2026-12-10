"""TTS providers implement callable(text, voice=None) returning a local WAV path."""
import hashlib
import importlib
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request
import wave
from typing import Optional, Protocol
import numpy as np

class TTS(Protocol):

    def __call__(self, text: str, voice: Optional[str]=None) -> str:
        ...

def write_wav(path, rate, audio):
    x = np.asarray(audio)
    if x.ndim == 1:
        x = x[:, None]
    if not len(x) or not np.isfinite(x).all():
        raise ValueError('TTS returned empty or non-finite audio')
    with wave.open(str(path), 'wb') as out:
        out.setnchannels(x.shape[1])
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())

class FakeTTS:
    """A deterministic silent WAV, useful without a model, recordings or a key."""

    def __init__(self, cache_dir, seconds=0.6):
        self.cache_dir = os.path.abspath(cache_dir)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.path = os.path.join(self.cache_dir, 'silence.wav')
        write_wav(self.path, 48000, np.zeros((int(48000 * seconds), 1)))

    def __call__(self, text, voice=None):
        return self.path

class Usage:
    """Persist daily character accounting, reserving before a paid request."""

    def __init__(self, path, cap=6000):
        self.path, self.cap = (os.fspath(path), cap)
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self.lock = threading.Lock()

    def _load(self):
        try:
            with open(self.path, encoding='utf-8') as source:
                return json.load(source)
        except FileNotFoundError:
            return {}

    def today(self):
        with self.lock:
            return self._load().get(time.strftime('%Y-%m-%d'), 0)

    def _change(self, n):
        with self.lock:
            records = self._load()
            day = time.strftime('%Y-%m-%d')
            value = max(0, records.get(day, 0) + n)
            if value > self.cap:
                raise RuntimeError('daily TTS character allowance exhausted')
            records[day] = value
            records = {k: records[k] for k in sorted(records)[-14:]}
            temporary = self.path + '.part'
            with open(temporary, 'w', encoding='utf-8') as out:
                json.dump(records, out)
            os.replace(temporary, self.path)

    def charge(self, n):
        self._change(n)

    def refund(self, n):
        self._change(-n)

class FishTTS:
    """Fish Audio WAV synthesis with per-content locking and atomic caching."""

    def __init__(self, cache_dir, usage, profiles, model='drama-3'):
        self.key = os.environ.get('FISH_API_KEY')
        if not self.key:
            raise RuntimeError('Fish TTS requires environment variable FISH_API_KEY')
        if not profiles or any((not p.get('reference_id') for p in profiles.values())):
            raise ValueError('Fish voices require a reference_id in configuration')
        self.cache = os.path.abspath(cache_dir)
        os.makedirs(self.cache, exist_ok=True)
        self.usage, self.profiles, self.model = (usage, profiles, model)
        self.locks, self.guard = ({}, threading.Lock())

    def __call__(self, text, voice=None):
        from . import engine
        from .server import fish_text
        profile = self.profiles.get(voice or engine.CFG['main_voice'])
        if profile is None:
            raise ValueError('unknown voice')
        body = {'text': fish_text(text, profile), 'reference_id': profile['reference_id'], 'format': 'wav', 'sample_rate': 44100}
        if profile.get('speed'):
            body['prosody'] = {'speed': profile['speed']}
        identity = json.dumps({'request': body, 'model': self.model, 'dry': bool(profile.get('dry'))}, sort_keys=True)
        name = hashlib.sha256(identity.encode()).hexdigest()[:16] + '.wav'
        path = os.path.join(self.cache, name)
        with self.guard:
            lock = self.locks.setdefault(name, threading.Lock())
        with lock:
            if os.path.isfile(path):
                return path
            count = len(body['text'])
            self.usage.charge(count)
            request = urllib.request.Request('https://api.fish.audio/v1/tts', data=json.dumps(body).encode(), headers={'Authorization': 'Bearer ' + self.key, 'Content-Type': 'application/json', 'model': self.model})
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    audio = response.read()
            except urllib.error.HTTPError:
                self.usage.refund(count)
                raise
            except urllib.error.URLError as error:
                if not isinstance(error.reason, (TimeoutError, socket.timeout)) and 'timed out' not in str(error):
                    self.usage.refund(count)
                raise
            if audio[:4] != b'RIFF' or audio[8:12] != b'WAVE':
                raise RuntimeError('Fish returned invalid WAV data')
            part = path + '.part'
            with open(part, 'wb') as out:
                out.write(audio)
            if profile.get('dry'):
                from .mix import load
                write_wav(part, engine.SR, engine.dry_voice(load(part), engine.SR))
            os.replace(part, path)
            return path

def fish_tts(cache_dir, usage, profiles):
    return FishTTS(cache_dir, usage, profiles)

class KokoroTTS:
    """Optional local Kokoro adapter; weights and runtime must be provisioned separately."""

    def __init__(self, cache_dir, profiles):
        try:
            module = importlib.import_module('kokoro')
        except ImportError as error:
            raise RuntimeError('Kokoro is optional. Install asmr-as-code[kokoro] and provision its model first.') from error
        self.pipeline_class = module.KPipeline
        self.cache, self.profiles = (os.path.abspath(cache_dir), profiles)
        os.makedirs(self.cache, exist_ok=True)
        self.pipelines, self.lock = ({}, threading.Lock())

    def __call__(self, text, voice=None):
        from .engine import CFG
        profile = self.profiles.get(voice or CFG['main_voice'])
        if not profile or not profile.get('kokoro_voice'):
            raise ValueError('Kokoro voice requires kokoro_voice in configuration')
        lang = profile.get('lang_code', 'a')
        identity = json.dumps([text, profile], sort_keys=True)
        path = os.path.join(self.cache, hashlib.sha256(identity.encode()).hexdigest()[:16] + '.wav')
        with self.lock:
            if not os.path.exists(path):
                if lang not in self.pipelines:
                    self.pipelines[lang] = self.pipeline_class(lang_code=lang, repo_id=profile.get('kokoro_repo', 'hexgrad/Kokoro-82M'))
                chunks = [np.asarray(audio) for _, _, audio in self.pipelines[lang](text, voice=profile['kokoro_voice'], speed=profile.get('speed', 1.0))]
                if not chunks:
                    raise RuntimeError('Kokoro returned no audio')
                write_wav(path + '.part', 24000, np.concatenate(chunks))
                os.replace(path + '.part', path)
        return path
