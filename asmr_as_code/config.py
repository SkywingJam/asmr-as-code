"""One mixer configuration per process, loaded before creating engines or workers."""
import copy
import json
import math
import os
from pathlib import Path
from . import engine
ENGINE_DEFAULTS = copy.deepcopy(engine.CFG)
SERVER_DEFAULTS = {'bind': '127.0.0.1', 'port': 8000, 'catalog': 'examples/catalog.json', 'state_dir': '.state', 'hls': None, 'public_url': None, 'tts': 'fake', 'daily_chars': 6000, 'idle': 180, 'ready_timeout': 600, 'action_reminder_median': 4.0, 'action_reminder_again_median': 3.0, 'max_session_min': 120.0, 'partner_voice': 'partner', 'voices': {'main': {}, 'partner': {}}, 'notify_url': None}

def merge(base, patch):
    for key, value in patch.items():
        if key not in base:
            raise ValueError('unknown configuration key: ' + key)
        if isinstance(base[key], dict) and isinstance(value, dict):
            merge(base[key], value)
        else:
            base[key] = value
    return base

def apply_engine(settings=None, base=None):
    cfg = merge(copy.deepcopy(ENGINE_DEFAULTS), settings or {})
    for key in ('async_bed', 'stage_transitions', 'dynamic_stroke_end', 'protect_double', 'yield_auto'):
        if not isinstance(cfg[key], bool):
            raise ValueError(key + ' must be true or false')
    if cfg['span_cache'] not in ('off', 'pcm', 'lufs'):
        raise ValueError('span_cache must be off, pcm or lufs')
    for key in ('peq', 'bed_levels'):
        if cfg[key] is not None:
            if not isinstance(cfg[key], str) or not cfg[key]:
                raise ValueError(key + ' must be a path or null')
            cfg[key] = str(Path(base or '.').resolve() / cfg[key])
    engine.CFG.clear()
    engine.CFG.update(cfg)
    return engine.CFG

def read_config(path=None):
    if path:
        with open(path, encoding='utf-8') as source:
            data = json.load(source)
        base = Path(path).resolve().parent
    else:
        data, base = ({}, Path.cwd())
    if set(data) - {'server', 'engine', 'timing'}:
        raise ValueError('configuration sections must be server, engine or timing')
    server = copy.deepcopy(SERVER_DEFAULTS)
    patch = dict(data.get('server', {}))
    voices = patch.pop('voices', None)
    merge(server, patch)
    if voices is not None:
        if not isinstance(voices, dict) or not voices or any((not isinstance(v, dict) for v in voices.values())):
            raise ValueError('voices must map names to profile objects')
        server['voices'] = voices
    for key in ('catalog', 'state_dir', 'hls'):
        if server[key] is not None:
            server[key] = str(base / server[key])
    return (data, server, base)

def validate_server(settings):
    if settings['tts'] not in ('fake', 'fish', 'kokoro'):
        raise ValueError('tts must be fake, fish or kokoro')
    if not isinstance(settings['port'], int) or not 0 <= settings['port'] <= 65535:
        raise ValueError('invalid port')
    for key in ('idle', 'ready_timeout', 'action_reminder_median', 'action_reminder_again_median', 'max_session_min'):
        if not isinstance(settings[key], (float, int)) or not math.isfinite(settings[key]) or settings[key] <= 0:
            raise ValueError(key + ' must be finite and positive')
    if settings['daily_chars'] < 0:
        raise ValueError('daily_chars cannot be negative')
    # The second voice is optional: without it, only its two-voice commands are refused.
    if engine.CFG['main_voice'] not in settings['voices']:
        raise ValueError('main_voice must name a configured voice')
    state = Path(settings['state_dir']).resolve()
    hls = Path(settings['hls']).resolve()
    catalog = Path(settings['catalog']).resolve()
    if hls == state or hls in state.parents or hls == catalog or (hls in catalog.parents):
        raise ValueError('hls must be a dedicated disposable directory separate from catalog and state')
    if hls == Path(hls.anchor) or hls == Path.cwd().resolve():
        raise ValueError('hls cannot be filesystem or working-directory root')
