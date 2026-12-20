"""Opt-in timing for a four-second stereo window starting at command execution."""
import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d

HOP = 480  # 10 ms at 48 kHz


def _smooth(x, size):
    return uniform_filter1d(x, size, axis=0, mode='nearest')


def dynamic_end(x, *, protect_double=False):
    """Return samples to fade start and fade duration, including the minimum lead."""
    frames = x.reshape(400, HOP, 2)
    squares = frames * frames
    power = squares.mean(axis=(1, 2))
    raw = 10 * np.log10(1e-12 + power)
    db = 10 * np.log10(1e-12 + np.convolve(np.pad(power, 1, mode='edge'),
                                          [.25, .5, .25], 'valid'))
    db = np.maximum(db, -100)
    ears = _smooth(squares.mean(axis=1), 5)
    pan = (ears[:, 1] - ears[:, 0]) / (ears.sum(axis=1) + 1e-10)

    # Require both broadband and high-frequency contact noise to subside.
    diff = np.diff(frames, axis=1)
    high = 10 * np.log10(_smooth((diff * diff).mean(axis=(1, 2)), 3).clip(min=1e-10))
    db = np.maximum(db - np.percentile(db, 85), high - np.percentile(high, 85))
    i = np.arange(7, len(db) - 14)
    floor = _smooth(db, 4)[i]
    top = np.percentile(db, 85)
    depth = (top - floor).clip(0, 20)
    fall = (maximum_filter1d(db, 20)[i - 7] - floor).clip(0, 18)
    wide = (top - _smooth(db, 12)[i]).clip(0, 14)
    left, right = pan[i - 7], pan[i + 7]
    turn = abs(right - left) * np.minimum(abs(left), abs(right)) * (left * right < 0)
    quality = .47 * depth + .26 * wide + .27 * fall + 6 * turn

    # A brief dip between two louder parts may belong to the same stroke.
    edges = np.diff(np.r_[0, db < top - 10, 0])
    a, b = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
    if np.any((b - a >= 16) & (a > 0) & (b < len(db))):
        widths = np.zeros(len(db))
        for start, end in zip(a, b):
            widths[start:end] = end - start
        quality -= np.clip((16 - widths[i]) / 6, 0, 1) * 9 * (depth > 7)

        # An internal valley is more likely when long gaps repeat in the window.
        if protect_double and np.count_nonzero((b - a >= 17) & (a > 0) & (b < len(db))) >= 2:
            quality -= 6 * ((widths[i] >= 4) & (widths[i] < 16)) * (depth > 7)

    peaks = (quality == maximum_filter1d(quality, 13)) & (i >= 24) & (quality >= 4)
    early = peaks & (i <= 210)
    # Only wait longer if there is no strong early boundary and a clear late release.
    if not np.any(early & (quality >= 8)):
        quiet = np.convolve((raw < np.percentile(raw, 85) - 12).astype(float), np.ones(10), 'same')
        late = peaks & (i > 210) & (i <= 380) & (quality >= 12) & (quiet[i] >= 8)
        if late.any():
            k = np.argmax(np.where(late, quality.clip(max=16) - .02 * i, -np.inf))
            return _fade(i[k], turn[k])
    if not early.any():
        return 20 * HOP, 22 * HOP
    k = np.argmax(np.where(early, quality.clip(max=16) - .045 * i, -np.inf))
    return _fade(i[k], turn[k])


def _fade(center, turn):
    half = 3 if turn > .65 else 4
    return (int(center) - half) * HOP, 2 * half * HOP
