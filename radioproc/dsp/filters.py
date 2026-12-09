import numpy as np
from scipy.signal import sosfilt

try:  # fast path: skip per-call validation/moveaxis overhead of the public wrapper
    from scipy.signal._sosfilt import _sosfilt
except ImportError:  # pragma: no cover
    _sosfilt = None

BUTTER_Q = 0.7071067811865476


def biquad(kind, fs, f0, q=BUTTER_Q, gain_db=0.0):
    """RBJ cookbook biquad as a single SOS row [b0 b1 b2 1 a1 a2]."""
    w = 2 * np.pi * f0 / fs
    c, s = np.cos(w), np.sin(w)
    alpha = s / (2 * q)
    A = 10 ** (gain_db / 40)
    sa = 2 * np.sqrt(A) * alpha
    if kind == "lowpass":
        b = [(1 - c) / 2, 1 - c, (1 - c) / 2]
        a = [1 + alpha, -2 * c, 1 - alpha]
    elif kind == "highpass":
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
        a = [1 + alpha, -2 * c, 1 - alpha]
    elif kind == "allpass":
        b = [1 - alpha, -2 * c, 1 + alpha]
        a = [1 + alpha, -2 * c, 1 - alpha]
    elif kind == "peaking":
        b = [1 + alpha * A, -2 * c, 1 - alpha * A]
        a = [1 + alpha / A, -2 * c, 1 - alpha / A]
    elif kind == "lowshelf":
        b = [A * ((A + 1) - (A - 1) * c + sa), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sa)]
        a = [(A + 1) + (A - 1) * c + sa, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sa]
    elif kind == "highshelf":
        b = [A * ((A + 1) + (A - 1) * c + sa), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sa)]
        a = [(A + 1) - (A - 1) * c + sa, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sa]
    else:
        raise ValueError(kind)
    b = np.asarray(b, dtype=np.float64) / a[0]
    a = np.asarray(a, dtype=np.float64) / a[0]
    return np.concatenate([b, a])


class SosFilter:
    """Stateful multichannel SOS filter operating on (frames, channels) blocks."""

    def __init__(self, sos, channels=2):
        self.channels = channels
        self.sos = np.atleast_2d(np.asarray(sos, dtype=np.float64))
        self.zi = np.zeros((channels, self.sos.shape[0], 2))

    def set_sos(self, sos):
        sos = np.atleast_2d(np.asarray(sos, dtype=np.float64))
        if sos.shape != self.sos.shape:
            self.zi = np.zeros((self.channels, sos.shape[0], 2))
        self.sos = sos

    def process(self, x):
        if _sosfilt is None:
            y, zi = sosfilt(self.sos, x, axis=0, zi=self.zi.transpose(1, 2, 0))
            self.zi = np.ascontiguousarray(zi.transpose(2, 0, 1))
            return y
        y = np.array(x.T, dtype=np.float64, order="C")
        _sosfilt(self.sos, y, self.zi)
        return y.T
