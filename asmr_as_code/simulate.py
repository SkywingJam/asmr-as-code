"""Render JSON commands through the same block engine used by the HLS server.
Usage: python -m asmr_as_code.simulate examples/scene.json examples/out/demo.wav
"""
import argparse
import copy
import json
import math
import os
from pathlib import Path
import random
import numpy as np
from . import engine
from .config import apply_engine, merge, read_config
from .timeline import TimelineEngine
from .tts import FakeTTS, write_wav

def render(scene_path, output, catalog=None, config=None, stems=None, timeline=None):
    data, settings, base = read_config(config)
    with open(scene_path, encoding='utf-8') as source:
        scene = json.load(source)
    root = Path(scene_path).resolve().parent
    scene_engine = copy.deepcopy(scene.get('engine', {}))
    if scene_engine.get('peq'):
        scene_engine['peq'] = str(root / scene_engine['peq'])
    config_engine = copy.deepcopy(data.get('engine', {}))
    if config_engine.get('peq'):
        config_engine['peq'] = str(base / config_engine['peq'])
    apply_engine(scene_engine, root)
    apply_engine(merge(copy.deepcopy(engine.CFG), config_engine), base)
    duration = float(scene['duration'])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError('duration must be finite and positive')
    catalog = str(catalog or root / scene.get('catalog', 'catalog.json'))
    if scene.get('voice_dir'):
        voice_root = root / scene['voice_dir']
        voice_manifest = json.loads((voice_root / 'manifest.json').read_text(encoding='utf-8'))
        utterances = {Path(row['file']).stem: row for row in voice_manifest['files']}
        def resolve(cmd):
            if cmd.get('op') == 'seq':
                for step in cmd['steps']:
                    resolve(step)
            line = engine.Engine._line_of(cmd)
            if line and line.get('utterance'):
                row = utterances[line['utterance']]
                if row['text'] != line.get('text'):
                    raise ValueError('voice manifest text does not match utterance ' + line['utterance'])
                line['clip'] = os.path.relpath(voice_root / row['file'], Path(catalog).resolve().parent)
        for event in scene['events']:
            if 'cmd' in event:
                resolve(event['cmd'])
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tts = FakeTTS(str(output.parent / 'tts-cache'))
    random.seed(scene.get('seed', 1))
    mixer_class = TimelineEngine if timeline else engine.Engine
    mixer = mixer_class(catalog, tts=tts, duo=bool(scene.get('pair')))
    if scene.get('pair'):
        pair = scene['pair']
        mixer.setup_pair(pair.get('ear', 'R'), pair.get('partner', settings['partner_voice']))
        mixer.set_pace(pair.get('pace', 'easy'))
    if stems:
        mixer.stems = {'bed': [], 'voice': []}
    events = sorted(scene['events'], key=lambda event: event['t'])
    blocks, marks = ([], [])
    total, block = (int(round(duration * engine.SR)), engine.SR // 10)
    for offset in range(0, total, block):
        now = offset / engine.SR
        while events and events[0]['t'] <= now + 1e-09:
            event = events.pop(0)
            if timeline:
                mixer.submitting = len(marks)
            if 'pace' in event:
                mixer.set_pace(event['pace'])
            else:
                cmd = event['cmd']
                if cmd.get('op') == 'seq':
                    mixer.submit_seq(cmd['steps'])
                else:
                    mixer.submit(cmd)
                with mixer.qlock:
                    pending = list(mixer.queue) + list(mixer.inserts) + list(mixer.talk) + list(mixer.pqueue)
                for item in pending:
                    if not item['ready'].wait(30):
                        raise RuntimeError('voice preparation timed out')
                    if item.get('error'):
                        raise RuntimeError(item['error'])
            marks.append(event)
            if timeline:
                mixer.submitting = None
        blocks.append(mixer.step(min(block, total - offset)))
    audio = np.concatenate(blocks)
    if not np.isfinite(audio).all():
        raise RuntimeError('render contains non-finite samples')
    write_wav(output, engine.SR, audio)
    if stems:
        np.savez_compressed(stems, **{k: np.concatenate(v).astype(np.float32) for k, v in mixer.stems.items()})
    if timeline:
        Path(timeline).parent.mkdir(parents=True, exist_ok=True)
        Path(timeline).write_text(json.dumps(mixer.timeline(duration, marks), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return audio

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scene')
    parser.add_argument('out')
    parser.add_argument('--catalog')
    parser.add_argument('--config')
    parser.add_argument('--stems')
    parser.add_argument('--timeline')
    args = parser.parse_args(argv)
    audio = render(args.scene, args.out, args.catalog, args.config, args.stems, args.timeline)
    print('%s: %.2f s, stereo, peak %.4f' % (args.out, len(audio) / engine.SR, np.abs(audio).max()))
if __name__ == '__main__':
    main()
