from PySide6.QtWidgets import (QCheckBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from .widgets import LevelMeter, ParamSlider, label, panel

BAND_NAMES = ["BASS", "LOW-MID", "MID", "PRESENCE", "AIR"]


def _fhz(f):
    return f"{f / 1000:.1f}k" if f >= 1000 else f"{int(f)}"


class _Tab(QWidget):
    """Base tab keeping a registry of bound sliders so presets can resync the UI."""

    def __init__(self, on_change):
        super().__init__()
        self.on_change = on_change
        self.sliders, self.checks = [], []

    def slider(self, *args, **kw):
        s = ParamSlider(*args, on_change=self.on_change, **kw)
        self.sliders.append(s)
        return s

    def check(self, text, obj, attr, test_id):
        cb = QCheckBox(text)
        cb.setObjectName(test_id)
        cb.setChecked(bool(getattr(obj, attr)))
        cb.toggled.connect(lambda v: (setattr(obj, attr, bool(v)), self.on_change()))
        self.checks.append((cb, obj, attr))
        return cb

    def sync(self):
        for s in self.sliders:
            s.sync()
        for cb, obj, attr in self.checks:
            cb.blockSignals(True)
            cb.setChecked(bool(getattr(obj, attr)))
            cb.blockSignals(False)


class MultibandTab(_Tab):
    def __init__(self, ps, on_change):
        super().__init__(on_change)
        self.ps = ps
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        top = QHBoxLayout()
        top.addWidget(label("COMPRESSORE MULTIBANDA · 5 BANDE LINKWITZ-RILEY 24 dB/oct", "section"))
        top.addStretch()
        top.addWidget(self.check("Multibanda attivo", ps, "mb_enabled", "mb-enabled-toggle"))
        lay.addLayout(top)

        xo = QHBoxLayout()
        xo.addWidget(label("CROSSOVER (Hz)"))
        self.spins = []
        limits = [(60, 300), (250, 900), (800, 3000), (2500, 10000)]
        for i, (lo, hi) in enumerate(limits):
            sp = QDoubleSpinBox()
            sp.setObjectName(f"xover-{i + 1}-input")
            sp.setRange(lo, hi)
            sp.setDecimals(0)
            sp.setSingleStep(10)
            sp.setValue(ps.xover_hz[i])
            sp.valueChanged.connect(lambda v, k=i: self._xover(k, v))
            self.spins.append(sp)
            xo.addWidget(sp)
        xo.addStretch()
        lay.addLayout(xo)

        strips = QHBoxLayout()
        strips.setSpacing(10)
        self.gr, self.titles = [], []
        for i, b in enumerate(ps.bands):
            f = panel()
            v = QVBoxLayout(f)
            v.setContentsMargins(10, 10, 10, 10)
            t = label("", "section")
            self.titles.append(t)
            v.addWidget(t)
            row = QHBoxLayout()
            gr = LevelMeter("GR", lo=-15, hi=0, gr=True, width=20)
            gr.setMinimumHeight(150)
            self.gr.append(gr)
            row.addWidget(gr)
            col = QVBoxLayout()
            col.addWidget(self.check("ON", b, "enabled", f"band-{i + 1}-enabled-toggle"))
            col.addStretch()
            row.addLayout(col)
            v.addLayout(row)
            v.addWidget(self.slider("DRIVE / OUT", b, "gain_db", -12, 12, 0.5, "dB"))
            v.addWidget(self.slider("THRESHOLD", b, "threshold_db", -48, 0, 0.5, "dB"))
            v.addWidget(self.slider("RATIO", b, "ratio", 1, 10, 0.1, ":1"))
            v.addWidget(self.slider("ATTACK", b, "attack_ms", 0.5, 100, 0.5, "ms"))
            v.addWidget(self.slider("RELEASE", b, "release_ms", 20, 2000, 10, "ms"))
            v.addWidget(self.slider("GATE (freeze)", b, "gate_db", -80, -20, 1, "dB",
                                    tip="Sotto questa soglia il recupero si congela: niente pompaggio del rumore."))
            strips.addWidget(f)
        lay.addLayout(strips)
        lay.addStretch()
        self._titles()

    def _xover(self, k, v):
        self.ps.xover_hz[k] = float(v)
        self._titles()
        self.on_change(rebuild=True)

    def _titles(self):
        e = [0] + self.ps.xover_hz + [None]
        for i, t in enumerate(self.titles):
            rng = f"<{_fhz(e[1])}" if i == 0 else f">{_fhz(e[i])}" if i == 4 else f"{_fhz(e[i])}–{_fhz(e[i + 1])}"
            t.setText(f"{BAND_NAMES[i]}  {rng}")

    def sync(self):
        super().sync()
        for sp, f in zip(self.spins, self.ps.xover_hz):
            sp.blockSignals(True)
            sp.setValue(f)
            sp.blockSignals(False)
        self._titles()

    def update_meters(self, grs):
        for m, g in zip(self.gr, grs):
            m.set_db(g)


class DynamicsTab(_Tab):
    def __init__(self, ps, on_change, on_target):
        super().__init__(on_change)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(14)

        agc = panel()
        a = QVBoxLayout(agc)
        a.addWidget(label("AGC WIDEBAND (gated)", "section"))
        a.addWidget(self.check("AGC attivo", ps, "agc_enabled", "agc-enabled-toggle"))
        a.addWidget(self.slider("TARGET RMS", ps, "agc_target_db", -30, -10, 0.5, "dBFS"))
        a.addWidget(self.slider("MAX GAIN", ps, "agc_max_gain_db", 0, 18, 0.5, "dB"))
        a.addWidget(self.slider("MAX ATTEN", ps, "agc_max_atten_db", -18, 0, 0.5, "dB"))
        a.addWidget(self.slider("VELOCITÀ", ps, "agc_speed_s", 0.5, 15, 0.1, "s"))
        a.addWidget(self.slider("GATE", ps, "agc_gate_db", -70, -25, 1, "dBFS"))
        a.addWidget(self.slider("FINESTRA", ps, "agc_window_db", 0, 4, 0.1, "dB"))
        a.addStretch()

        loud = panel()
        lv = QVBoxLayout(loud)
        lv.addWidget(label("LOUDNESS CONTROL · LUFS", "section"))
        lv.addWidget(self.check("Normalizzatore LUFS attivo", ps, "loud_enabled", "loud-enabled-toggle"))
        quick = QHBoxLayout()
        for t in (-14, -16, -18, -23):
            b = QPushButton(f"{t}")
            b.setObjectName(f"target-{abs(t)}-btn")
            b.clicked.connect(lambda _=False, v=t: on_target(v))
            quick.addWidget(b)
        lv.addLayout(quick)
        lv.addWidget(self.slider("TARGET", ps, "loud_target_lufs", -28, -9, 0.5, "LUFS"))
        lv.addWidget(self.slider("MAX GAIN", ps, "loud_max_gain_db", 0, 12, 0.5, "dB"))
        lv.addWidget(self.slider("MAX ATTEN", ps, "loud_max_atten_db", -18, 0, 0.5, "dB"))
        lv.addWidget(self.slider("TEMPO DI REGOLAZIONE", ps, "loud_speed_s", 1, 20, 0.5, "s"))
        lv.addStretch()

        lim = panel()
        lm = QVBoxLayout(lim)
        lm.addWidget(label("TRUE-PEAK LIMITER · 4x OVERSAMPLED", "section"))
        lm.addWidget(self.slider("CEILING", ps, "tp_ceiling_db", -3, -0.1, 0.1, "dBTP"))
        lm.addWidget(self.slider("RELEASE", ps, "lim_release_ms", 10, 500, 5, "ms"))
        lm.addWidget(label("Look-ahead 1.5 ms · rilevamento inter-sample a 4x. Per MP3/AAC a basso bitrate "
                           "usa -1.5 / -2 dBTP.", "help"))
        lm.itemAt(lm.count() - 1).widget().setWordWrap(True)
        lm.addStretch()
        for w in (agc, loud, lim):
            lay.addWidget(w, 1)


class InputTab(_Tab):
    def __init__(self, ps, on_change):
        super().__init__(on_change)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        inp = panel()
        v = QVBoxLayout(inp)
        v.addWidget(label("INGRESSO", "section"))
        v.addWidget(self.slider("INPUT TRIM", ps, "input_gain_db", -18, 18, 0.5, "dB"))
        v.addWidget(self.slider("HIGH-PASS SUBSONICO", ps, "hpf_hz", 10, 120, 1, "Hz", ))
        v.addStretch()
        eq = panel()
        e = QVBoxLayout(eq)
        e.addWidget(label("EQ DI PRE-ENFASI", "section"))
        e.addWidget(self.slider("LOW SHELF 100 Hz", ps, "eq_low_db", -12, 12, 0.5, "dB"))
        e.addWidget(self.slider("MID 1.2 kHz", ps, "eq_mid_db", -12, 12, 0.5, "dB"))
        e.addWidget(self.slider("HIGH SHELF 8 kHz", ps, "eq_high_db", -12, 12, 0.5, "dB"))
        e.addStretch()
        lay.addWidget(inp, 1)
        lay.addWidget(eq, 1)
        for s in self.sliders:
            if s.attr.startswith(("eq_", "hpf")):
                s.on_change = lambda: on_change(rebuild=True)


def scroll(w):
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    w.setObjectName("scrollcontent")
    sa.setWidget(w)
    return sa
