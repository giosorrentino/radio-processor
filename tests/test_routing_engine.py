import numpy as np

from radioproc import audio_engine, routing
from radioproc.processor import BroadcastProcessor
from radioproc.settings import ProcessingSettings

APIS = [{"name": "MME"}, {"name": "Windows WASAPI"}]
DEVS = [
    {"name": "Speakers (Realtek)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2},
    {"name": "CABLE-A Output (VB-Audio Cable A)", "hostapi": 1, "max_input_channels": 2, "max_output_channels": 0},
    {"name": "CABLE-B Output (VB-Audio Cable B)", "hostapi": 1, "max_input_channels": 2, "max_output_channels": 0},
    {"name": "CABLE-A Input (VB-Audio Cable A)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2},
    {"name": "CABLE-B Input (VB-Audio Cable B)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2},
    {"name": "Microfono (USB)", "hostapi": 0, "max_input_channels": 2, "max_output_channels": 0},
]


def _mock_sd(monkeypatch):
    monkeypatch.setattr(routing.sd, "query_hostapis", lambda: APIS)
    monkeypatch.setattr(routing.sd, "query_devices", lambda: DEVS)


def test_suggest_routing_picks_cable_a_to_cable_b(monkeypatch):
    _mock_sd(monkeypatch)
    assert routing.default_hostapi() == "Windows WASAPI"
    i, o = routing.suggest_routing("Windows WASAPI")
    assert i.startswith("CABLE-A Output") and o.startswith("CABLE-B Input")
    assert routing.find_device(o, "Windows WASAPI", "output") == 4


def test_feedback_loop_detected():
    assert routing.same_cable("CABLE-A Output (VB-Audio Cable A)", "CABLE-A Input (VB-Audio Cable A)")
    assert not routing.same_cable("CABLE-A Output (VB-Audio Cable A)", "CABLE-B Input (VB-Audio Cable B)")
    w = routing.routing_warnings("CABLE-A Output (VB-Audio Cable A)", "CABLE-A Input (VB-Audio Cable A)")
    assert any("STESSO" in x for x in w)


class FakeStream:
    def __init__(self, callback=None, **kw):
        self.kw, self.cb, self.active, self.cpu_load = kw, callback, False, 0.1

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def close(self):
        pass


def test_engine_runs_processor_and_monitor(monkeypatch):
    monkeypatch.setattr(audio_engine.sd, "Stream", FakeStream)
    monkeypatch.setattr(audio_engine.sd, "OutputStream", FakeStream)
    eng = audio_engine.AudioEngine(BroadcastProcessor(ProcessingSettings(), 48000))
    assert eng.start(1, 4, 48000, 1024, "Windows WASAPI", monitor_idx=0)
    assert eng.active and eng.stream.kw["device"] == (1, 4)
    x = (np.random.default_rng(0).normal(0, 0.2, (1024, 2))).astype(np.float32)
    out = np.zeros_like(x)
    eng.stream.cb(x, out, 1024, None, None)
    assert np.abs(out).max() > 0
    mon = np.zeros_like(x)
    eng.monitor.cb(mon, 1024, None, None)
    assert np.allclose(mon, out)
    eng.stop()
    assert not eng.active


def test_engine_reports_start_error(monkeypatch):
    def boom(**kw):
        raise RuntimeError("Invalid sample rate")
    monkeypatch.setattr(audio_engine.sd, "Stream", boom)
    eng = audio_engine.AudioEngine(BroadcastProcessor(ProcessingSettings(), 48000))
    assert not eng.start(1, 4, 48000, 1024, "MME")
    assert "Invalid sample rate" in eng.last_error
