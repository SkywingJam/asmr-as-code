"""Integrated EBU R128 loudness measured by the external ffmpeg executable."""
import json
import subprocess
import numpy as np

class Meter:

    def __init__(self, rate):
        self.rate = rate

    def integrated_loudness(self, audio):
        x = np.asarray(audio, dtype='<f4')
        if x.ndim == 1:
            x = x[:, None]
        if x.ndim != 2 or x.shape[1] not in (1, 2):
            raise ValueError('loudness input must be mono or stereo')
        if not np.isfinite(x).all():
            raise ValueError('loudness input must be finite')
        if not len(x) or not np.any(x):
            return float('-inf')
        if len(x) < self.rate // 2:
            x = np.pad(x, ((0, self.rate // 2 - len(x)), (0, 0)))
        result = subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-threads', '1', '-filter_threads', '1', '-f', 'f32le', '-ar', str(self.rate), '-ac', str(x.shape[1]), '-i', 'pipe:0', '-af', 'loudnorm=I=-28:print_format=json', '-f', 'null', '-'], input=x.tobytes(), capture_output=True, check=True)
        message = result.stderr.decode('utf-8', 'replace')
        start, end = (message.rfind('{'), message.rfind('}'))
        if start < 0 or end < start:
            raise RuntimeError('ffmpeg did not return a loudness measurement')
        return float(json.loads(message[start:end + 1])['input_i'])
