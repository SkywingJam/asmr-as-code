"""Offline observation of scheduled audio without changing mixer decisions."""
from pathlib import Path
from . import engine


class TimelineEngine(engine.Engine):
    def __init__(self, *args, **kwargs):
        self.submitting = None
        self.command_times = {}
        self.recorded_lines = []
        self.recorded_clips = {}
        super().__init__(*args, **kwargs)

    def _submit(self, cmd, **kwargs):
        item = super()._submit(cmd, **kwargs)
        if isinstance(item, dict):
            item['event_id'] = self.submitting
        return item

    def _finish(self, y, line, side, item):
        speech_n = len(y)
        result = super()._finish(y, line, side, item)
        parts = {'speech_n': speech_n, 'side': side or 'both'}
        if line.get('then'):
            then = line['then']
            shot = item['shot']
            pick = next(p for pool in self.shots.values() for p in pool if p['file'] == shot)
            parts.update(shot=shot, shot_side=pick['side'],
                         shot_start=speech_n + int(float(then.get('gap', 0.25)) * engine.SR))
        item.setdefault('audio_parts', {})[id(result)] = parts
        return result

    def _spoke(self, start, voice, item):
        super()._spoke(start, voice, item)
        if item is not None and item.get('line'):
            current = self._current()
            self.recorded_lines.append({'start': start, 'audio': voice, 'item': item,
                                        'tool': item['cmd'].get('tool') or (current.span.tool if current else None)})
            self._executed(item)

    def _executed(self, item):
        key = item.get('event_id')
        if key is not None:
            self.command_times.setdefault(key, self.t / engine.SR)

    def _capture_clips(self, item=None):
        for clip in self.clips:
            self.recorded_clips.setdefault(clip, {'event_id': (item or {}).get('event_id')})
        for clip, record in self.recorded_clips.items():
            if clip.mix_start >= self.t and clip not in self.clips:
                record['cancelled'] = True

    def _run(self, item):
        before = len(self.recorded_lines)
        super()._run(item)
        self._executed(item)
        # A bed/side command can replace its line with a moving HRIR variant.
        placed = dict(self.voices)
        for row in self.recorded_lines[before:]:
            row['audio'] = placed.get(row['start'], row['audio'])
        self._capture_clips(item)

    def _process(self):
        super()._process()
        self._capture_clips()

    def timeline(self, duration, marks):
        rate = engine.SR
        delay = self.LIM_LOOKAHEAD / rate
        intervals = []

        def append(kind, start, end, **fields):
            start, end = max(0.0, start / rate + delay), min(duration, end / rate + delay)
            if end > start:
                intervals.append(dict(kind=kind, start=round(start, 6), end=round(end, 6), **fields))

        for clip, record in self.recorded_clips.items():
            if record.get('cancelled'):
                continue
            natural_end = clip.mix_start + clip.span.n_total - clip.src_i0 + clip.lag
            end = min(natural_end, clip.stop_at + clip.fade_out) if clip.stop_at is not None else natural_end
            append('bed', clip.mix_start, end, event_id=record['event_id'],
                   tool=clip.span.tool, side=clip.span.side, source=clip.span.source['id'],
                   source_start=round(clip.span.t0 + clip.src_i0 / rate, 6))
        legacy_lines = []
        for row in self.recorded_lines:
            start, audio, item = row['start'], row['audio'], row['item']
            line, cmd = item['line'], item['cmd']
            parts = item.get('audio_parts', {}).get(id(audio), {'speech_n': len(audio)})
            side = parts.get('side', line.get('side') or 'both')
            fields = dict(event_id=item.get('event_id'), mode=cmd.get('mode', 'queue'),
                          op=cmd['op'], text=line.get('text', ''),
                          utterance=line.get('utterance'), voice=line.get('voice', engine.CFG['main_voice']),
                          side=side, tool=row['tool'], clip=line.get('clip'),
                          model=engine.CFG['voice_model'])
            variant = next((key for key, value in item.get('variants', {}).items() if value is audio), None)
            if isinstance(variant, tuple):
                fields.update(side='moving', from_side=variant[0], to_side=variant[1],
                              move_s=engine.CFG['switch_move_s'])
            append('voice', start, start + parts['speech_n'], **fields)
            if 'shot' in parts:
                append('shot', start + parts['shot_start'], start + len(audio),
                       event_id=item.get('event_id'), mode=cmd.get('mode', 'queue'),
                       side=parts['shot_side'], tool=line['then'].get('shot', 'breath'),
                       source=Path(parts['shot']).name)
            if cmd.get('mode') == 'insert':
                append('insert', start, start + len(audio), event_id=item.get('event_id'),
                       side=side, tool=row['tool'])
            legacy_lines.append({'t': start / rate, 's': len(audio) / rate})
        return {'version': 1, 'duration': duration, 'sample_rate': rate,
                'limiter_delay_s': delay, 'far_cap_db': engine.CFG['far_cap_db'],
                'marks': marks, 'commands': [dict(event_id=i, requested_at=m['t'],
                    executed_at=self.command_times.get(i), cmd=m.get('cmd'), pace=m.get('pace'))
                    for i, m in enumerate(marks)],
                'intervals': sorted(intervals, key=lambda r: (r['start'], r['kind'])),
                'lines': legacy_lines}
