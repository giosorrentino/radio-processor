import queue

import numpy as np
import sounddevice as sd


def _wasapi_extra(hostapi):
    if hostapi != "Windows WASAPI":
        return None
    try:
        return sd.WasapiSettings(auto_convert=True)
    except (TypeError, AttributeError):
        return None


class AudioEngine:
    """Duplex realtime stream (program in -> processor -> program out) + optional monitor output."""

    def __init__(self, processor):
        self.processor = processor
        self.stream = None
        self.monitor = None
        self.mon_q = queue.Queue(maxsize=16)
        self.xruns = 0
        self.last_error = ""
        self.cpu_load = 0.0

    @property
    def active(self):
        return bool(self.stream is not None and self.stream.active)

    def start(self, in_idx, out_idx, sr, block, hostapi, monitor_idx=None):
        self.stop()
        extra = _wasapi_extra(hostapi)
        try:
            self.stream = sd.Stream(
                samplerate=sr, blocksize=block, device=(in_idx, out_idx), channels=2,
                dtype="float32", callback=self._callback, latency="low",
                extra_settings=(extra, extra) if extra else None,
            )
            self.stream.start()
            if monitor_idx is not None:
                self.monitor = sd.OutputStream(
                    samplerate=sr, blocksize=block, device=monitor_idx, channels=2,
                    dtype="float32", callback=self._mon_callback, latency="high",
                    extra_settings=extra,
                )
                self.monitor.start()
            self.last_error = ""
            return True
        except Exception as e:  # PortAudio raises various error types
            self.last_error = str(e)
            self.stop()
            return False

    def stop(self):
        for s in (self.stream, self.monitor):
            if s is not None:
                try:
                    s.stop()
                    s.close()
                except Exception:
                    pass
        self.stream = self.monitor = None

    def _callback(self, indata, outdata, frames, time_info, status):
        if status:
            self.xruns += 1
        y = self.processor.process(indata)
        outdata[:] = y
        if self.stream is not None:
            self.cpu_load = self.stream.cpu_load
        if self.monitor is not None:
            try:
                self.mon_q.put_nowait(y.copy())
            except queue.Full:
                pass

    def _mon_callback(self, outdata, frames, time_info, status):
        try:
            y = self.mon_q.get_nowait()
            outdata[:] = y if len(y) == frames else np.zeros_like(outdata)
        except queue.Empty:
            outdata.fill(0)
