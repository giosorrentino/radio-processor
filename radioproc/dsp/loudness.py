from collections import deque

import numpy as np

from .filters import SosFilter

NEG_INF = float("-inf")


def k_weighting_sos(fs):
    """ITU-R BS.1770-4 K-weighting (pre-filter shelf + RLB high-pass) for any sample rate."""
    G, Q, fc = 3.99984385397, 0.7071752369554193, 1681.9744509555319
    K = np.tan(np.pi * fc / fs)
    Vh = 10 ** (G / 20)
    Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    shelf = [(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0,
             1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    Q, fc = 0.5003270373253953, 38.13547087613982
    K = np.tan(np.pi * fc / fs)
    a0 = 1 + K / Q + K * K
    hp = [1.0, -2.0, 1.0, 1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    return np.array([shelf, hp])


def to_lufs(z):
    return -0.691 + 10 * np.log10(z) if z > 0 else NEG_INF


class LoudnessMeter:
    """Streaming BS.1770-4 / EBU R128 meter: momentary (400 ms), short-term (3 s), gated integrated."""

    def __init__(self, fs, channels=2, max_hours=2):
        self.fs = fs
        self.filt = SosFilter(k_weighting_sos(fs), channels)
        self.step = int(round(fs * 0.1))
        self.sub = deque(maxlen=30)
        self.blocks = deque(maxlen=int(max_hours * 36000))
        self.reset()

    def reset(self):
        self.acc, self.cnt = 0.0, 0
        self.sub.clear()
        self.blocks.clear()
        self.momentary = NEG_INF
        self.short_term = NEG_INF

    def process(self, x):
        e = (self.filt.process(x) ** 2).sum(axis=1)
        i, n = 0, len(e)
        while i < n:
            take = min(self.step - self.cnt, n - i)
            self.acc += float(e[i:i + take].sum())
            self.cnt += take
            i += take
            if self.cnt == self.step:
                self.sub.append(self.acc / self.step)
                self.acc, self.cnt = 0.0, 0
                self._update()

    def _update(self):
        s = list(self.sub)
        if len(s) >= 4:
            z = sum(s[-4:]) / 4
            self.momentary = to_lufs(z)
            self.blocks.append(z)
        self.short_term = to_lufs(sum(s) / len(s))

    def integrated(self):
        if not self.blocks:
            return NEG_INF
        z = np.fromiter(self.blocks, dtype=np.float64)
        z = z[z > 10 ** ((-70 + 0.691) / 10)]
        if z.size == 0:
            return NEG_INF
        rel = to_lufs(z.mean()) - 10
        z = z[z > 10 ** ((rel + 0.691) / 10)]
        return to_lufs(z.mean()) if z.size else NEG_INF
