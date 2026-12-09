"""Edge-case tests for DSP correctness and robustness.

Covers:
- 44100 Hz sample rate (non-default)
- blocksize 256 and 2048
- silence input doesn't produce NaN/inf
- bypass is a true pass-through of input
- extreme slider-range parameter values don't crash or NaN
"""
import numpy as np
import pytest

from radioproc.processor import BroadcastProcessor, NUM_BANDS
from radioproc.settings import BUILTIN_PRESETS, ProcessingSettings, apply_processing


def _sine(fs, n, f=1000.0, amp=0.1, ch=2):
    t = np.arange(n) / fs
    s = (amp * np.sin(2 * np.pi * f * t)).astype(np.float64)
    return np.stack([s] * ch, axis=1)


def _run(proc, x, blocksize):
    out = []
    for i in range(0, len(x), blocksize):
        out.append(proc.process(x[i:i + blocksize]))
    return np.concatenate(out, axis=0)


# ---- 44100 Hz sample rate ----
def test_runs_at_44100():
    s = ProcessingSettings()
    proc = BroadcastProcessor(s, fs=44100, channels=2)
    x = _sine(44100, 44100, 440, 0.2)
    y = _run(proc, x, 1024)
    assert y.shape == x.shape
    assert np.isfinite(y).all()
    assert np.abs(y).max() <= 10 ** (s.tp_ceiling_db / 20) + 0.05  # within ceiling (+small margin)


# ---- Non-default blocksizes ----
@pytest.mark.parametrize("blocksize", [256, 2048])
def test_blocksize_variants(blocksize):
    s = ProcessingSettings()
    proc = BroadcastProcessor(s, fs=48000, channels=2)
    x = _sine(48000, 48000, 1000, 0.15)
    y = _run(proc, x, blocksize)
    assert y.shape == x.shape
    assert np.isfinite(y).all()


# ---- Silence doesn't produce NaN/Inf ----
def test_silence_no_nan():
    s = ProcessingSettings()
    proc = BroadcastProcessor(s, fs=48000, channels=2)
    x = np.zeros((48000, 2), dtype=np.float64)
    y = _run(proc, x, 1024)
    assert y.shape == x.shape
    assert np.isfinite(y).all()
    # Output should remain near silence (no feedback-loop blow-up; normalizer gated off at silence)
    assert np.abs(y).max() < 1e-3
    # Normalizer must not drift on silence
    assert abs(proc.norm_db) < 0.5


def test_silence_all_presets_no_nan():
    for name, data in BUILTIN_PRESETS.items():
        s = ProcessingSettings()
        apply_processing(s, data)
        proc = BroadcastProcessor(s, fs=48000, channels=2)
        y = _run(proc, np.zeros((12000, 2)), 1024)
        assert np.isfinite(y).all(), f"NaN/Inf on silence in preset {name}"
        assert np.abs(y).max() < 1e-3


# ---- Bypass pass-through ----
def test_bypass_passthrough():
    s = ProcessingSettings()
    proc = BroadcastProcessor(s, fs=48000, channels=2)
    proc.bypass = True
    x = _sine(48000, 4096, 1000, 0.25)
    y = _run(proc, x, 1024)
    # Pass-through: output equals input (float32 cast tolerance)
    np.testing.assert_allclose(y, x.astype(np.float32), atol=1e-6)
    # Limiter GR should be 0 in bypass
    assert proc.meters.lim_gr_db == 0.0


# ---- Extreme parameter values from slider ranges ----
def test_extreme_input_gain_and_eq():
    s = ProcessingSettings()
    # Very hot input gain + extreme EQ
    s.input_gain_db = 24.0
    s.eq_low_db = 12.0
    s.eq_mid_db = 12.0
    s.eq_high_db = 12.0
    s.hpf_hz = 200.0
    proc = BroadcastProcessor(s, fs=48000, channels=2)
    x = _sine(48000, 24000, 1000, 0.5)
    y = _run(proc, x, 1024)
    assert np.isfinite(y).all()
    # True-peak limiter must still hold the ceiling
    ceiling = 10 ** (s.tp_ceiling_db / 20)
    assert np.abs(y).max() <= ceiling + 0.05


def test_extreme_crossovers():
    s = ProcessingSettings()
    # Push crossovers to extremes (but keep ascending as the xover requires)
    s.xover_hz = [60.0, 300.0, 3000.0, 12000.0]
    proc = BroadcastProcessor(s, fs=48000, channels=2)
    x = _sine(48000, 24000, 1000, 0.2)
    y = _run(proc, x, 1024)
    assert np.isfinite(y).all()
    assert y.shape == x.shape


def test_extreme_band_compression():
    s = ProcessingSettings()
    # Very aggressive multiband: low threshold, high ratio, fast times
    for b in s.bands:
        b.threshold_db = -40.0
        b.ratio = 10.0
        b.attack_ms = 1.0
        b.release_ms = 50.0
        b.gain_db = 6.0
    proc = BroadcastProcessor(s, fs=48000, channels=2)
    x = _sine(48000, 24000, 1000, 0.3)
    y = _run(proc, x, 1024)
    assert np.isfinite(y).all()
    ceiling = 10 ** (s.tp_ceiling_db / 20)
    assert np.abs(y).max() <= ceiling + 0.05


def test_disabled_multiband():
    s = ProcessingSettings()
    s.mb_enabled = False
    proc = BroadcastProcessor(s, fs=48000, channels=2)
    x = _sine(48000, 24000, 1000, 0.2)
    y = _run(proc, x, 1024)
    assert np.isfinite(y).all()
    # Band GR meters should be zeroed when MB disabled
    assert proc.meters.band_gr_db == [0.0] * NUM_BANDS


def test_dirty_rebuild_live_param_change():
    s = ProcessingSettings()
    proc = BroadcastProcessor(s, fs=48000, channels=2)
    x = _sine(48000, 4096, 1000, 0.15)
    _ = proc.process(x[:1024])
    # Mutate live, mark dirty, continue -> no crash / NaN
    s.xover_hz = [120.0, 500.0, 2000.0, 8000.0]
    s.hpf_hz = 80.0
    s.eq_low_db = -6.0
    proc.mark_dirty()
    y = proc.process(x[1024:2048])
    assert np.isfinite(y).all()


def test_mono_channel():
    # channels=1 path
    s = ProcessingSettings()
    proc = BroadcastProcessor(s, fs=48000, channels=1)
    t = np.arange(24000) / 48000
    x = (0.2 * np.sin(2 * np.pi * 1000 * t)).reshape(-1, 1)
    y = _run(proc, x, 512)
    assert y.shape == x.shape
    assert np.isfinite(y).all()
