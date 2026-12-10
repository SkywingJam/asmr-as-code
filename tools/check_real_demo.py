"""Opt-in checks of recordings and both rendered demos; missing assets skip cleanly."""
import argparse
import hashlib
import json
from pathlib import Path
import wave
import numpy as np
from asmr_as_code import mix
from asmr_as_code.simulate import render
from .sides import features

ROOT = Path(__file__).resolve().parents[1]


def missing_assets(root=ROOT):
    missing = []
    for kind, key in (('mtokn', 'clips'), ('voice', 'files')):
        folder = root / 'assets' / kind
        manifest = folder / 'manifest.json'
        if not manifest.is_file():
            missing.append(str(manifest.relative_to(root)))
            continue
        for row in json.loads(manifest.read_text(encoding='utf-8'))[key]:
            path = folder / row['file']
            if not path.is_file():
                missing.append(str(path.relative_to(root)))
            if kind == 'voice' and not (path.parent / 'manifest.json').is_file():
                missing.append(str((path.parent / 'manifest.json').relative_to(root)))
    return sorted(set(missing))


def check_audio(audio, duration):
    if audio.ndim != 2 or audio.shape[1] != 2 or not len(audio) or not np.isfinite(audio).all():
        raise AssertionError('audio must be nonempty, finite stereo')
    if abs(len(audio) / mix.SR - duration) > 1 / mix.SR:
        raise AssertionError('unexpected duration')
    peak = float(np.max(np.abs(audio)))
    if peak >= 0.95:
        raise AssertionError('peak must leave headroom below 0.95')
    lufs = mix.meter.integrated_loudness(audio)
    if not -40 <= lufs <= -20:
        raise AssertionError('integrated loudness outside demo range [-40, -20] LUFS')
    return {'duration_s': len(audio) / mix.SR, 'sample_peak': peak, 'integrated_lufs': lufs}


def check_side(audio, side):
    left, right, _, _ = features(audio, 0.1)
    active = np.maximum(left, right) > np.max(np.maximum(left, right)) - 35
    if not active.any():
        raise AssertionError('ear check has no active frames')
    power = np.mean(audio * audio, axis=0) + 1e-20
    balance = float(10 * np.log10(power[0] / power[1]))
    if side == 'L' and balance < 8 or side == 'R' and balance > -8:
        raise AssertionError('ear mismatch: %s, balance %.2f dB' % (side, balance))
    if side == 'both':
        # Both can mean simultaneous or alternating ears within one recording.
        if min(float(np.mean((left[active] - right[active]) > -12)),
               float(np.mean((right[active] - left[active]) > -12))) < 0.1:
            raise AssertionError('both-ear recording does not exercise both ears')
    return balance


def check(root=ROOT, existing=False):
    missing = missing_assets(root)
    if missing:
        return {'status': 'skipped', 'reason': 'real assets missing', 'missing': missing}
    manifest = json.loads((root / 'assets/mtokn/manifest.json').read_text())
    catalog = json.loads((root / 'examples/catalog.mtokn.json').read_text())
    shots = json.loads((root / 'examples/shots.mtokn.json').read_text())['breath']
    sources = {Path(s['file']).name: s for s in catalog['sources']}
    assert 'breath' not in catalog['tools']
    assert len(sources) == 16 and len(shots) == 4
    recording_rows = []
    for clip in manifest['clips']:
        path = root / 'assets/mtokn' / clip['file']
        audio = mix.load(str(path))
        assert abs(len(audio) / mix.SR - clip['duration_s']) < 0.03, clip['file']
        assert np.isfinite(audio).all() and np.any(audio), clip['file']
        balance = check_side(audio, clip['ear'])
        if clip['tool'] == 'breath':
            entry = next(row for row in shots if Path(row['file']).name == clip['file'])
            assert entry['side'] == clip['ear'] and entry['pair'] is False
        else:
            source = sources[clip['file']]
            assert source['status'] == clip['catalog_status']
            assert source['bed_db'] == clip.get('catalog_bed_db', 0)
            assert source['spans'] == [{'tool': clip['tool'], 'side': clip['ear'],
                                        'start': 0, 'end': clip['duration_s']}]
        row = {'file': clip['file'], 'side': clip['ear'], 'balance_db': balance}
        if clip['ear'] in ('L', 'R') and clip['tool'] != 'breath':
            processed = mix.far_cap(audio, clip['ear'], -30)
            near = 0 if clip['ear'] == 'L' else 1
            np.testing.assert_array_equal(processed[:, near], audio[:, near])
            assert np.all(np.abs(processed[:, 1-near]) <= np.abs(audio[:, 1-near]) + 1e-12)
            row['far_cap_balance_db'] = check_side(processed, clip['ear'])
        recording_rows.append(row)
    voice = json.loads((root / 'assets/voice/manifest.json').read_text())
    assert len(voice['files']) == 13
    for row in voice['files']:
        path = root / 'assets/voice' / row['file']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row['sha256'], row['file']
        with wave.open(str(path)) as wav:
            assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (24000, 1, 2)
            assert abs(wav.getnframes() / 24000 - row['duration_s']) < 1 / 24000
        local = json.loads((path.parent / 'manifest.json').read_text())
        assert any(f['file'] == path.name and f['sha256'] == row['sha256'] for f in local['files'])
    demos = []
    for lang in ('zh', 'en'):
        output = root / 'examples/out' / ('demo.' + lang + '.wav')
        timeline = output.with_name('timeline.' + lang + '.json')
        if existing:
            audio = mix.load(str(output))
        else:
            audio = render(root / 'examples' / ('scene.' + lang + '.json'), output, timeline=timeline)
        row = dict(language=lang, path=str(output.relative_to(root)), **check_audio(audio, 90))
        data = json.loads(timeline.read_text())
        lines = [i for i in data['intervals'] if i['kind'] == 'voice']
        assert [i['utterance'] for i in lines] == ['%02d' % n for n in range(1, 7)]
        assert all(i['end'] < 90 and i['end'] > i['start'] for i in data['intervals'])
        assert all(i['model'] == 'ir:ku100-D-near' for i in lines)
        assert lines[2]['mode'] == 'insert'
        assert lines[3]['side'] == 'moving' and lines[3]['from_side'] == 'L' and lines[3]['to_side'] == 'R'
        assert data['commands'][1]['executed_at'] > data['commands'][1]['requested_at']
        assert data['far_cap_db'] == -30
        breath = [i for i in data['intervals'] if i['kind'] == 'shot']
        assert len(breath) == 1 and breath[0]['tool'] == 'breath' and breath[0]['side'] == 'R'
        assert len([i for i in data['intervals'] if i['kind'] == 'insert']) == 1
        bed_rows = []
        for bed in (i for i in data['intervals'] if i['kind'] == 'bed'):
            assert bed['tool'] != 'breath'
            source = next(s for s in catalog['sources'] if s['id'] == bed['source'])
            assert (bed['tool'], bed['side']) == (source['spans'][0]['tool'], source['spans'][0]['side'])
            a, b = int((bed['start'] + 0.25) * mix.SR), int((bed['end'] - 0.25) * mix.SR)
            clean = np.ones(max(0, b-a), dtype=bool)
            for speech in lines + breath:
                lo, hi = max(a, int((speech['start'] - 0.25) * mix.SR)), min(b, int((speech['end'] + 0.5) * mix.SR))
                if hi > lo:
                    clean[lo-a:hi-a] = False
            if clean.sum() < 0.1 * mix.SR:
                raise AssertionError('bed interval has no independently measurable audio')
            balance = check_side(audio[a:b][clean], bed['side'])
            bed_rows.append(dict(source=bed['source'], side=bed['side'], balance_db=balance))
        assert {'L', 'R', 'both'} == {r['side'] for r in bed_rows}
        row['beds'] = bed_rows
        row['voice_count'], row['shot_count'] = len(lines), len(breath)
        demos.append(row)
    return {'status': 'passed', 'recordings': recording_rows, 'voice_files_checked': len(voice['files']), 'demos': demos}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--existing', action='store_true', help='inspect existing demos instead of rendering')
    parser.add_argument('--report', default='examples/out/real-demo-check.json')
    args = parser.parse_args()
    report = check(existing=args.existing)
    path = Path(args.report)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
