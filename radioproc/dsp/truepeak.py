import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy.signal import firwin

OVERSAMPLE = 4
TAPS_PER_PHASE = 24
DETECT_MARGIN_DB = 0.3


class TruePeakDetector:
    """4x polyphase oversampled true-peak detector (96-tap polyphase FIR)."""

    def __init__(self, channels=2):
        n = OVERSAMPLE * TAPS_PER_PHASE
        h = firwin(n, 0.99 / OVERSAMPLE) * OVERSAMPLE
        self.phases = [h[p::OVERSAMPLE] for p in range(OVERSAMPLE)]
        self.hist = np.zeros((TAPS_PER_PHASE - 1, channels))
        self.delay = int(round((n - 1) / 2 / OVERSAMPLE))

    def process(self, x):
        buf = np.concatenate([self.hist, x])
        self.hist = buf[-(TAPS_PER_PHASE - 1):]
        peak = np.abs(x).max(axis=1)
        for ch in range(x.shape[1]):
            col = np.ascontiguousarray(buf[:, ch])
            for ph in self.phases:
                np.maximum(peak, np.abs(np.convolve(col, ph, "valid")), out=peak)
        return peak


class TruePeakLimiter:
    """Look-ahead brickwall limiter driven by oversampled true-peak: min-hold -> release -> box smoothing."""

    def __init__(self, fs, channels=2, lookahead_ms=1.5):
        self.fs = fs
        self.det = TruePeakDetector(channels)
        self.L = max(4, int(round(fs * lookahead_ms / 1000)))
        self.D = self.L - 1 + self.det.delay
        self.req_hist = np.ones(self.L - 1)
        self.r_hist = np.ones(self.L - 1)
        self.r = 1.0
        self.delay = np.zeros((self.D, channels))
        self.gr_db = 0.0

    def process(self, x, ceiling_db, release_ms):
        n, L = x.shape[0], self.L
        c = 10 ** (ceiling_db / 20)
        c_det = 10 ** ((ceiling_db - DETECT_MARGIN_DB) / 20)
        req = np.minimum(1.0, c_det / np.maximum(self.det.process(x), 1e-9))
        buf = np.concatenate([self.req_hist, req])
        self.req_hist = buf[-(L - 1):]
        gmin = sliding_window_view(buf, L).min(axis=1)

        if self.r >= 0.999999 and gmin.min() >= 1.0:
            out = gmin
        else:
            a = float(np.exp(-1.0 / max(self.fs * release_ms / 1000, 1.0)))
            out = np.empty(n)
            r = self.r
            for i, g in enumerate(gmin):
                r = a * r + (1 - a)
                if g < r:
                    r = g
                out[i] = r
            self.r = r

        rb = np.concatenate([self.r_hist, out])
        self.r_hist = rb[-(L - 1):]
        cs = np.concatenate([[0.0], np.cumsum(rb)])
        gain = (cs[L:] - cs[:-L]) / L

        xb = np.concatenate([self.delay, x])
        self.delay = xb[-self.D:]
        y = xb[:n] * gain[:, None]
        self.gr_db = float(20 * np.log10(max(gain.min(), 1e-9)))
        return np.clip(y, -c, c)
