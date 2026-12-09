import time

import numpy as np
import pytest
from scipy.signal import lfilter, resample_poly

from radioproc.dsp.crossover import LinkwitzRileyCrossover
from radioproc.dsp.loudness import LoudnessMeter
from radioproc.dsp.truepeak import TruePeakLimiter
from radioproc.processor import BroadcastProcessor
from radioproc.settings import (BUILTIN_PRESETS, ProcessingSettings, apply_processing)

FS = 48000
BLOCK = 1024


def stream(fn, x, block=BLOCK):
    return np.concatenate([fn(x[i:i + block]) for i in range(0, len(x), block)])


def true_peak_db(y):
    return 20 * np.log10(np.abs(resample_poly(y, 8, 1, axis=0)).max())


def test_crossover_sums_flat():
    xo = LinkwitzRileyCrossover(FS, [150, 420, 1400, 5500])
    imp = np.zeros((8192, 2))
    imp[0] = 1.0
    y = stream(lambda b: sum(xo.split(b)), imp)
    mag = 20 * np.log10(np.abs(np.fft.rfft(y[:, 0])) + 1e-12)
    assert np.max(np.abs(mag[5:-5])) < 0.05


def test_lufs_sine_reference():
    t = np.arange(FS * 10) / FS
    a = 10 ** (-20 / 20)
    x = np.column_stack([a * np.sin(2 * np.pi * 997 * t)] * 2)
    m = LoudnessMeter(FS)
    stream(lambda b: (m.process(b), b)[1], x)
    assert abs(m.integrated() - (-20.0)) < 0.15
    assert abs(m.short_term - (-20.0)) < 0.15


def test_lufs_gating_ignores_silence():
    t = np.arange(FS * 5) / FS
    tone = np.column_stack([0.1 * np.sin(2 * np.pi * 997 * t)] * 2)
    x = np.concatenate([tone, np.zeros((FS * 10, 2))])
    m = LoudnessMeter(FS)
    stream(lambda b: (m.process(b), b)[1], x)
    assert abs(m.integrated() - (-20.0)) < 0.3


def test_true_peak_limiter_respects_ceiling():
    rng = np.random.default_rng(1)
    t = np.arange(FS * 3) / FS
    s = np.sin(2 * np.pi * (FS / 4) * t + np.pi / 4)
    x = np.column_stack([s, s]) * 2.0 + rng.normal(0, 0.5, (len(t), 2))
    lim = TruePeakLimiter(FS)
    y = stream(lambda b: lim.process(b, -1.0, 80.0), x)
    assert true_peak_db(y[FS // 10:]) <= -1.0 + 0.25


@pytest.mark.parametrize("preset", list(BUILTIN_PRESETS))
def test_full_chain_hits_target(preset):
    s = ProcessingSettings()
    apply_processing(s, BUILTIN_PRESETS[preset])
    rng = np.random.default_rng(7)
    n = FS * 40
    white = rng.normal(0, 1, (n, 2))
    pink = lfilter([1.0], [1.0, -0.97], white, axis=0) * 0.2 + white
    env = 0.5 + 0.5 * np.abs(np.sin(2 * np.pi * 0.3 * np.arange(n) / FS))[:, None]
    x = pink / np.abs(pink).max() * 0.3 * env
    p = BroadcastProcessor(s, FS)
    t0 = time.perf_counter()
    y = stream(p.process, x)
    per_block_ms = (time.perf_counter() - t0) / (n / BLOCK) * 1000
    m = LoudnessMeter(FS)
    stream(lambda b: (m.process(b), b)[1], y[FS * 20:].astype(np.float64))
    assert abs(m.integrated() - s.loud_target_lufs) < 1.5, (preset, m.integrated())
    assert true_peak_db(y[FS:]) <= s.tp_ceiling_db + 0.3
    assert per_block_ms < 21.3, per_block_ms  # realtime budget of a 1024 block @48k


def test_bypass_is_transparent():
    p = BroadcastProcessor(ProcessingSettings(), FS)
    p.bypass = True
    x = np.random.default_rng(0).normal(0, 0.1, (BLOCK, 2)).astype(np.float32)
    assert np.allclose(p.process(x), x)


def test_live_parameter_change_rebuilds():
    s = ProcessingSettings()
    p = BroadcastProcessor(s, FS)
    s.xover_hz[:] = [100, 300, 1000, 4000]
    s.eq_high_db = 4.0
    p.mark_dirty()
    p.process(np.zeros((BLOCK, 2), dtype=np.float32))
    assert p.xover.freqs == [100, 300, 1000, 4000]
