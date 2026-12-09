import numpy as np

from .dsp.crossover import LinkwitzRileyCrossover
from .dsp.dynamics import BandCompressor, WidebandAGC, gain_curve
from .dsp.filters import SosFilter, biquad
from .dsp.loudness import LoudnessMeter
from .dsp.truepeak import TruePeakDetector, TruePeakLimiter
from .settings import ProcessingSettings

NUM_BANDS = 5


class Meters:
    def __init__(self):
        self.in_peak = [0.0, 0.0]
        self.out_peak = [0.0, 0.0]
        self.out_tp_db = -120.0
        self.max_tp_db = -120.0
        self.agc_gain_db = 0.0
        self.band_gr_db = [0.0] * NUM_BANDS
        self.norm_gain_db = 0.0
        self.lim_gr_db = 0.0


class BroadcastProcessor:
    """Input -> HPF -> EQ -> Wideband AGC -> 5-band LR4 compressor -> LUFS normalizer -> True-peak limiter."""

    def __init__(self, s: ProcessingSettings, fs=48000, channels=2):
        self.s, self.fs, self.ch = s, fs, channels
        self.bypass = False
        self.meters = Meters()
        self.hpf = SosFilter(self._hpf_sos(), channels)
        self.eq = SosFilter(self._eq_sos(), channels)
        self.agc = WidebandAGC(fs)
        self.xover = LinkwitzRileyCrossover(fs, s.xover_hz, channels)
        self.comps = [BandCompressor(fs) for _ in range(NUM_BANDS)]
        self.limiter = TruePeakLimiter(fs, channels)
        self.out_tp = TruePeakDetector(channels)
        self.in_lufs = LoudnessMeter(fs, channels)
        self.out_lufs = LoudnessMeter(fs, channels)
        self.norm_db = 0.0
        self._dirty = False

    def _hpf_sos(self):
        row = biquad("highpass", self.fs, max(10.0, self.s.hpf_hz))
        return np.vstack([row, row])

    def _eq_sos(self):
        s = self.s
        return np.vstack([
            biquad("lowshelf", self.fs, 100, gain_db=s.eq_low_db),
            biquad("peaking", self.fs, 1200, q=1.0, gain_db=s.eq_mid_db),
            biquad("highshelf", self.fs, 8000, gain_db=s.eq_high_db),
        ])

    def mark_dirty(self):
        self._dirty = True

    def reset_meters(self):
        self.in_lufs.reset()
        self.out_lufs.reset()
        self.meters.max_tp_db = -120.0

    def _rebuild(self):
        self._dirty = False
        self.hpf.set_sos(self._hpf_sos())
        self.eq.set_sos(self._eq_sos())
        self.xover.set_freqs(self.s.xover_hz)

    def _update_normalizer(self, dt):
        s, m = self.s, self.out_lufs
        if not s.loud_enabled:
            self.norm_db = 0.0
            return
        if m.momentary < s.loud_target_lufs - 20 or m.short_term == float("-inf"):
            return
        err = s.loud_target_lufs - m.short_term
        if abs(err) < 0.3:
            return
        step = err * dt / max(s.loud_speed_s, 0.5)
        lim = 3.0 * dt
        self.norm_db = float(np.clip(self.norm_db + np.clip(step, -lim, lim), s.loud_max_atten_db, s.loud_max_gain_db))

    def process(self, block):
        if self._dirty:
            self._rebuild()
        s, mt = self.s, self.meters
        x = np.asarray(block, dtype=np.float64)
        n = x.shape[0]
        mt.in_peak = np.abs(x).max(axis=0).tolist()
        self.in_lufs.process(x)

        if self.bypass:
            y = x
        else:
            x = x * 10 ** (s.input_gain_db / 20)
            x = self.eq.process(self.hpf.process(x))
            x = self.agc.process(x, s)
            if s.mb_enabled:
                bands = self.xover.split(x)
                x = sum(c.process(b, bs) for c, b, bs in zip(self.comps, bands, s.bands))
            prev = self.norm_db
            self._update_normalizer(n / self.fs)
            x = x * gain_curve(prev, np.array([self.norm_db]), n, chunk=n)[:, None]
            y = self.limiter.process(x, s.tp_ceiling_db, s.lim_release_ms)

        self.out_lufs.process(y)
        tp = float(self.out_tp.process(y).max())
        tp_db = 20 * np.log10(max(tp, 1e-6))
        mt.out_tp_db = tp_db
        mt.max_tp_db = max(mt.max_tp_db, tp_db)
        mt.out_peak = np.abs(y).max(axis=0).tolist()
        mt.agc_gain_db = self.agc.gain_db
        mt.band_gr_db = [c.gr_db for c in self.comps] if s.mb_enabled else [0.0] * NUM_BANDS
        mt.norm_gain_db = self.norm_db
        mt.lim_gr_db = 0.0 if self.bypass else self.limiter.gr_db
        return y.astype(np.float32)
