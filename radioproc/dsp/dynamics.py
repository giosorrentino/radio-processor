import numpy as np

CHUNK = 32
KNEE_DB = 6.0


def time_coef(fs, ms, chunk=CHUNK):
    return float(np.exp(-chunk / max(fs * ms / 1000.0, 1e-3)))


def chunk_power(x, chunk=CHUNK):
    """Stereo-linked mean-square per chunk."""
    n = x.shape[0]
    m = -(-n // chunk)
    pad = m * chunk - n
    p = x if pad == 0 else np.pad(x, ((0, pad), (0, 0)))
    return (p.reshape(m, chunk, -1) ** 2).mean(axis=1).max(axis=1)


def chunk_db(x, chunk=CHUNK):
    return 10 * np.log10(chunk_power(x, chunk) + 1e-12)


def gain_curve(prev_db, chunk_gains_db, n, chunk=CHUNK):
    m = len(chunk_gains_db)
    xp = np.concatenate([[-1.0], np.minimum(np.arange(1, m + 1) * chunk - 1, n - 1)])
    fp = np.concatenate([[prev_db], chunk_gains_db])
    return 10 ** (np.interp(np.arange(n), xp, fp) / 20)


def static_gr(level_db, threshold_db, ratio):
    over = level_db - threshold_db
    slope = 1.0 - 1.0 / max(ratio, 1.0)
    if over <= -KNEE_DB / 2:
        return 0.0
    if over >= KNEE_DB / 2:
        return -over * slope
    return -slope * (over + KNEE_DB / 2) ** 2 / (2 * KNEE_DB)


class WidebandAGC:
    """Slow gated broadcast AGC with dead-band window: rides average level, freezes on silence."""

    def __init__(self, fs):
        self.fs = fs
        self.power = 1e-6
        self.gain_db = 0.0

    def process(self, x, s):
        if not s.agc_enabled:
            self.gain_db = 0.0
            return x
        lv = chunk_power(x)
        a_lvl = time_coef(self.fs, 400)
        a_up = time_coef(self.fs, s.agc_speed_s * 1000)
        a_dn = time_coef(self.fs, s.agc_speed_s * 1000 / 3)
        out = np.empty(len(lv))
        g, p = self.gain_db, self.power
        for k, v in enumerate(lv):
            p = a_lvl * p + (1 - a_lvl) * v
            level = 10 * np.log10(p + 1e-12)
            if level > s.agc_gate_db:
                desired = min(max(s.agc_target_db - level, s.agc_max_atten_db), s.agc_max_gain_db)
                if abs(desired - g) > s.agc_window_db:
                    a = a_dn if desired < g else a_up
                    g = a * g + (1 - a) * desired
            out[k] = g
        y = x * gain_curve(self.gain_db, out, x.shape[0])[:, None]
        self.gain_db, self.power = g, p
        return y


class BandCompressor:
    """Per-band soft-knee compressor with gated release (freeze) and make-up drive."""

    def __init__(self, fs):
        self.fs = fs
        self.gr_db = 0.0
        self.prev_total = 0.0

    def process(self, x, b):
        n = x.shape[0]
        if not b.enabled:
            self.gr_db = 0.0
            total = np.full(-(-n // CHUNK), b.gain_db)
        else:
            lv = chunk_db(x)
            a_att = time_coef(self.fs, b.attack_ms)
            a_rel = time_coef(self.fs, b.release_ms)
            gr = self.gr_db
            out = np.empty(len(lv))
            for k, v in enumerate(lv):
                d = static_gr(v, b.threshold_db, b.ratio)
                if d < gr:
                    gr = a_att * gr + (1 - a_att) * d
                elif v > b.gate_db:
                    gr = a_rel * gr + (1 - a_rel) * d
                out[k] = gr
            self.gr_db = gr
            total = out + b.gain_db
        y = x * gain_curve(self.prev_total, total, n)[:, None]
        self.prev_total = float(total[-1])
        return y
