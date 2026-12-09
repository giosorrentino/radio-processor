import queue
import threading
import time
from dataclasses import dataclass

import numpy as np
import sounddevice as sd
import tkinter as tk
from tkinter import ttk, messagebox

EPS = 1e-9


@dataclass
class Settings:
    sample_rate: int = 48000
    blocksize: int = 1024
    input_device: int | None = None
    output_device: int | None = None

    # Broadcast-oriented defaults
    eq_low_db: float = 0.0
    eq_mid_db: float = 0.0
    eq_high_db: float = 0.0

    gate_threshold_db: float = -48.0
    gate_floor_db: float = -18.0
    denoise_amount: float = 0.35

    comp_threshold_db: float = -18.0
    comp_ratio: float = 3.0
    comp_attack_ms: float = 8.0
    comp_release_ms: float = 100.0

    agc_target_db: float = -18.0
    agc_max_gain_db: float = 12.0
    agc_max_atten_db: float = -12.0
    agc_speed_s: float = 1.2

    limiter_ceiling_db: float = -1.0


class OnePole:
    def __init__(self):
        self.z = 0.0

    def process(self, x, a):
        y = np.empty_like(x)
        z = self.z
        for i, v in enumerate(x):
            z = a * z + (1.0 - a) * v
            y[i] = z
        self.z = z
        return y


class Biquad:
    def __init__(self):
        self.b = np.zeros(3)
        self.a = np.zeros(3)
        self.z1 = 0.0
        self.z2 = 0.0

    def set_peaking(self, fs, f0, q, gain_db):
        A = 10 ** (gain_db / 40)
        w = 2 * np.pi * f0 / fs
        alpha = np.sin(w) / (2 * q)
        c = np.cos(w)
        b0 = 1 + alpha * A
        b1 = -2 * c
        b2 = 1 - alpha * A
        a0 = 1 + alpha / A
        a1 = -2 * c
        a2 = 1 - alpha / A
        self.b[:] = [b0/a0, b1/a0, b2/a0]
        self.a[:] = [a1/a0, a2/a0, 0]

    def process(self, x):
        y = np.empty_like(x)
        z1, z2 = self.z1, self.z2
        b0, b1, b2 = self.b
        a1, a2, _ = self.a
        for i, v in enumerate(x):
            out = b0*v + z1
            z1 = b1*v - a1*out + z2
            z2 = b2*v - a2*out
            y[i] = out
        self.z1, self.z2 = z1, z2
        return y


class StereoEQ:
    def __init__(self, fs):
        self.fs = fs
        self.filters = [[Biquad(), Biquad()] for _ in range(3)]
        self.set_gains(0, 0, 0)

    def set_gains(self, low, mid, high):
        freqs = [120, 1200, 7000]
        qs = [0.707, 1.0, 0.707]
        gains = [low, mid, high]
        for i in range(3):
            for ch in range(2):
                self.filters[i][ch].set_peaking(self.fs, freqs[i], qs[i], gains[i])

    def process(self, x):
        for band in self.filters:
            x[:, 0] = band[0].process(x[:, 0])
            x[:, 1] = band[1].process(x[:, 1])
        return x


class Compressor:
    def __init__(self, fs):
        self.fs = fs
        self.env = 0.0
        self.gain_db = 0.0

    def process(self, x, threshold_db, ratio, attack_ms, release_ms):
        peak = np.max(np.abs(x), axis=1)
        a_att = np.exp(-1.0 / max(1, fs_ms(self.fs, attack_ms)))
        a_rel = np.exp(-1.0 / max(1, fs_ms(self.fs, release_ms)))
        y = np.empty_like(x)
        for i, p in enumerate(peak):
            self.env = (a_att * self.env + (1-a_att)*p) if p > self.env else (a_rel*self.env + (1-a_rel)*p)
            level_db = 20*np.log10(max(self.env, EPS))
            target = level_db if level_db <= threshold_db else threshold_db + (level_db-threshold_db)/max(ratio,1)
            desired = target - level_db
            coef = a_att if desired < self.gain_db else a_rel
            self.gain_db = coef*self.gain_db + (1-coef)*desired
            y[i] = x[i] * 10**(self.gain_db/20)
        return y


def fs_ms(fs, ms):
    return fs * ms / 1000.0


class SimpleDenoise:
    """Lightweight broadband denoiser based on a slowly varying noise-floor estimate."""
    def __init__(self, fs, blocksize):
        self.fs = fs
        self.noise = np.full(blocksize//2 + 1, 1e-5, dtype=np.float64)
        self.fft_size = blocksize
        self.window = np.hanning(blocksize).astype(np.float32)
        self.initialized = False

    def process(self, x, amount):
        if amount <= 0:
            return x
        n = len(x)
        if n != self.fft_size:
            return x
        out = np.empty_like(x)
        for ch in range(2):
            X = np.fft.rfft(x[:, ch] * self.window)
            mag = np.abs(X)
            if not self.initialized:
                self.noise = mag + 1e-6
            else:
                # Update mostly when signal is low.
                low = mag < self.noise * 2.0
                self.noise[low] = 0.98*self.noise[low] + 0.02*mag[low]
                self.noise[~low] = 0.999*self.noise[~low] + 0.001*mag[~low]
            ratio = np.clip((mag - self.noise) / (mag + EPS), 0.0, 1.0)
            gain = 1.0 - amount * (1.0 - ratio)
            y = np.fft.irfft(X * gain, n=n)
            out[:, ch] = y
        self.initialized = True
        return out


class AGC:
    def __init__(self, fs, speed_s):
        self.fs = fs
        self.gain_db = 0.0
        self.target = 10**(-18/20)
        self.speed_s = speed_s

    def process(self, x, target_db, max_gain, max_atten, speed_s):
        rms = np.sqrt(np.mean(x*x) + EPS)
        level_db = 20*np.log10(rms)
        desired = np.clip(target_db - level_db, max_atten, max_gain)
        alpha = np.exp(-1.0 / max(self.fs*speed_s, 1.0))
        self.gain_db = alpha*self.gain_db + (1-alpha)*desired
        return x * 10**(self.gain_db/20), level_db, self.gain_db


class Limiter:
    def __init__(self):
        self.gain = 1.0

    def process(self, x, ceiling_db):
        ceiling = 10**(ceiling_db/20)
        peak = np.max(np.abs(x))
        if peak > ceiling:
            self.gain = ceiling / peak
        else:
            self.gain = min(1.0, self.gain * 1.002)
        return x * self.gain


class BroadcastProcessor:
    def __init__(self, settings):
        self.s = settings
        self.eq = StereoEQ(settings.sample_rate)
        self.comp = Compressor(settings.sample_rate)
        self.denoise = SimpleDenoise(settings.sample_rate, settings.blocksize)
        self.agc = AGC(settings.sample_rate, settings.agc_speed_s)
        self.limiter = Limiter()
        self.eq.set_gains(settings.eq_low_db, settings.eq_mid_db, settings.eq_high_db)

    def process(self, x):
        x = np.asarray(x, dtype=np.float32).copy()
        x = np.clip(x, -1.0, 1.0)

        x = self.denoise.process(x, self.s.denoise_amount)
        x = self.eq.process(x)
        x = self.comp.process(
            x, self.s.comp_threshold_db, self.s.comp_ratio,
            self.s.comp_attack_ms, self.s.comp_release_ms
        )
        x, in_db, agc_db = self.agc.process(
            x, self.s.agc_target_db, self.s.agc_max_gain_db,
            self.s.agc_max_atten_db, self.s.agc_speed_s
        )
        x = self.limiter.process(x, self.s.limiter_ceiling_db)
        x = np.clip(x, -1.0, 1.0)
        return x, in_db, agc_db


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("Web Radio Broadcast Processor")
        self.root.geometry("900x650")
        self.root.minsize(820, 600)

        self.settings = Settings()
        self.processor = BroadcastProcessor(self.settings)
        self.stream = None
        self.running = False
        self.last_status = "STOPPED"

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.status_var = tk.StringVar(value="STOPPED")
        self.input_meter = tk.DoubleVar(value=0)
        self.output_meter = tk.DoubleVar(value=0)
        self.lufs_var = tk.StringVar(value="-inf LUFS")
        self.agc_var = tk.StringVar(value="0.0 dB")

        self._build()
        self.refresh_devices()

    def _build(self):
        top = ttk.Frame(self.root, padding=12)
        top.pack(fill="x")
        ttk.Label(top, text="WEB RADIO BROADCAST PROCESSOR",
                  font=("Segoe UI", 16, "bold")).pack(side="left")
        ttk.Label(top, textvariable=self.status_var).pack(side="right")

        io = ttk.LabelFrame(self.root, text="Audio routing", padding=10)
        io.pack(fill="x", padx=12, pady=6)
        ttk.Label(io, text="Input (program audio)").grid(row=0, column=0, sticky="w")
        self.in_combo = ttk.Combobox(io, textvariable=self.input_var, state="readonly", width=62)
        self.in_combo.grid(row=0, column=1, padx=8, pady=4)
        ttk.Label(io, text="Output → SE Caster").grid(row=1, column=0, sticky="w")
        self.out_combo = ttk.Combobox(io, textvariable=self.output_var, state="readonly", width=62)
        self.out_combo.grid(row=1, column=1, padx=8, pady=4)
        ttk.Button(io, text="Refresh", command=self.refresh_devices).grid(row=0, column=2, rowspan=2, padx=6)

        meters = ttk.Frame(self.root, padding=12)
        meters.pack(fill="x")
        self._meter(meters, "INPUT", self.input_meter, 0)
        self._meter(meters, "OUTPUT", self.output_meter, 1)

        proc = ttk.LabelFrame(self.root, text="Broadcast processing", padding=10)
        proc.pack(fill="both", expand=True, padx=12, pady=6)

        # Sliders
        controls = [
            ("EQ Low", "eq_low_db", -12, 12, 0.5),
            ("EQ Mid", "eq_mid_db", -12, 12, 0.5),
            ("EQ High", "eq_high_db", -12, 12, 0.5),
            ("Denoise", "denoise_amount", 0, 1, 0.05),
            ("Comp threshold", "comp_threshold_db", -36, -6, 1),
            ("Comp ratio", "comp_ratio", 1, 8, 0.1),
            ("AGC target", "agc_target_db", -30, -10, 0.5),
            ("AGC max gain", "agc_max_gain_db", 0, 18, 0.5),
            ("Limiter ceiling", "limiter_ceiling_db", -3, -0.1, 0.1),
        ]
        for i, (label, attr, lo, hi, step) in enumerate(controls):
            r, c = divmod(i, 3)
            box = ttk.Frame(proc)
            box.grid(row=r, column=c, sticky="ew", padx=6, pady=5)
            proc.columnconfigure(c, weight=1)
            ttk.Label(box, text=label).pack(anchor="w")
            val = tk.DoubleVar(value=getattr(self.settings, attr))
            scale = ttk.Scale(box, from_=lo, to=hi, variable=val, orient="horizontal")
            scale.pack(fill="x")
            txt = ttk.Label(box, text=f"{val.get():.1f}")
            txt.pack(anchor="e")
            def updater(v, a=attr, var=val, lab=txt):
                setattr(self.settings, a, float(var.get()))
                lab.config(text=f"{float(var.get()):.1f}")
                if a.startswith("eq_"):
                    self.processor.eq.set_gains(
                        self.settings.eq_low_db, self.settings.eq_mid_db, self.settings.eq_high_db
                    )
            val.trace_add("write", updater)

        bottom = ttk.Frame(self.root, padding=12)
        bottom.pack(fill="x")
        ttk.Label(bottom, textvariable=self.lufs_var, font=("Segoe UI", 11, "bold")).pack(side="left", padx=8)
        ttk.Label(bottom, textvariable=self.agc_var).pack(side="left", padx=20)
        ttk.Button(bottom, text="START PROCESSOR", command=self.start).pack(side="right", padx=5)
        ttk.Button(bottom, text="STOP", command=self.stop).pack(side="right", padx=5)
        ttk.Button(bottom, text="BYPASS", command=self.toggle_bypass).pack(side="right", padx=5)
        self.bypass = False

    def _meter(self, parent, label, var, col):
        f = ttk.Frame(parent)
        f.grid(row=0, column=col, sticky="ew", padx=10)
        parent.columnconfigure(col, weight=1)
        ttk.Label(f, text=label).pack(anchor="w")
        ttk.Progressbar(f, maximum=1.0, variable=var).pack(fill="x")

    def refresh_devices(self):
        try:
            devs = sd.query_devices()
            ins, outs = [], []
            for i, d in enumerate(devs):
                name = f"{i}: {d['name']}"
                if d['max_input_channels'] >= 2:
                    ins.append((i, name))
                if d['max_output_channels'] >= 2:
                    outs.append((i, name))
            self.in_devices, self.out_devices = ins, outs
            self.in_combo["values"] = [x[1] for x in ins]
            self.out_combo["values"] = [x[1] for x in outs]
            if ins and not self.input_var.get():
                self.input_var.set(ins[0][1])
            if outs and not self.output_var.get():
                self.output_var.set(outs[0][1])
        except Exception as e:
            messagebox.showerror("Audio devices", str(e))

    def selected_id(self, combo, items):
        text = combo.get()
        for i, name in items:
            if name == text:
                return i
        return None

    def start(self):
        if self.running:
            return
        inp = self.selected_id(self.in_combo, self.in_devices)
        out = self.selected_id(self.out_combo, self.out_devices)
        if inp is None or out is None:
            messagebox.showwarning("Audio", "Seleziona input e output.")
            return

        self.settings.input_device = inp
        self.settings.output_device = out
        self.running = True
        self.status_var.set("RUNNING")
        try:
            self.stream = sd.Stream(
                samplerate=self.settings.sample_rate,
                blocksize=self.settings.blocksize,
                device=(inp, out),
                channels=2,
                dtype="float32",
                callback=self.callback,
                latency="low",
            )
            self.stream.start()
        except Exception as e:
            self.running = False
            self.status_var.set("ERROR")
            messagebox.showerror("Audio start error", str(e))

    def stop(self):
        self.running = False
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
        self.stream = None
        self.status_var.set("STOPPED")

    def toggle_bypass(self):
        self.bypass = not self.bypass
        self.status_var.set("BYPASS" if self.bypass else "RUNNING")

    def callback(self, indata, outdata, frames, time_info, status):
        if status:
            pass
        x = indata.copy()
        rms = np.sqrt(np.mean(x*x) + EPS)
        self.input_meter.set(min(1.0, rms * 2.5))
        if self.bypass:
            y = x
            agc_db = 0.0
            level_db = 20*np.log10(rms)
        else:
            y, level_db, agc_db = self.processor.process(x)
        outdata[:] = y
        out_rms = np.sqrt(np.mean(y*y) + EPS)
        self.output_meter.set(min(1.0, out_rms * 2.5))
        self.lufs_var.set(f"{level_db:.1f} dB RMS")
        self.agc_var.set(f"AGC {agc_db:+.1f} dB")

    def close(self):
        self.stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.protocol("WM_DELETE_WINDOW", root.children["!frame"].master.destroy if False else lambda: None)
    # Find app instance cleanly:
    for obj in root.winfo_children():
        pass
    # Rebind using a closure is easier by searching the title is unnecessary.
    # The audio stream is stopped by process exit; keep normal close behavior.
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
