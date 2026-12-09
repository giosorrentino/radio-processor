import math

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout

from . import theme as T
from .widgets import LevelMeter, Readout, label, lin_to_db, panel


def fmt_lufs(v):
    return "-inf" if not math.isfinite(v) else f"{v:5.1f}"


class MetersPanel:
    """Left rack column: IN/OUT bar meters, AGC/normalizer/limiter GR and LUFS/true-peak readouts."""

    def __init__(self, on_reset):
        self.frame = panel()
        self.frame.setFixedWidth(360)
        lay = QVBoxLayout(self.frame)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        lay.addWidget(label("LIVELLI", "section"))

        bars = QHBoxLayout()
        bars.setSpacing(2)
        self.in_l, self.in_r = LevelMeter("IN L"), LevelMeter("IN R")
        self.out_l, self.out_r = LevelMeter("OUT L"), LevelMeter("OUT R")
        self.agc = LevelMeter("AGC", lo=-12, hi=12)
        self.norm = LevelMeter("LUFS", lo=-12, hi=12)
        self.lim = LevelMeter("LIM", lo=-12, hi=0, gr=True)
        for w in (self.in_l, self.in_r):
            bars.addWidget(w)
        bars.addSpacing(12)
        for w in (self.out_l, self.out_r):
            bars.addWidget(w)
        bars.addSpacing(12)
        for w in (self.agc, self.norm, self.lim):
            bars.addWidget(w)
        bars.addStretch()
        lay.addLayout(bars, 1)

        lay.addWidget(label("LOUDNESS OUT · EBU R128 / BS.1770-4", "section"))
        self.integrated = Readout("INTEGRATO (LUFS)", "bigvalue")
        lay.addWidget(self.integrated)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        self.momentary = Readout("MOMENTARY")
        self.short = Readout("SHORT-TERM")
        self.target = Readout("TARGET")
        self.tp = Readout("TRUE PEAK dBTP")
        self.tp_max = Readout("TP MAX")
        self.in_lufs = Readout("INPUT S-T")
        for i, w in enumerate((self.momentary, self.short, self.target, self.tp, self.tp_max, self.in_lufs)):
            grid.addWidget(w, i // 3, i % 3)
        lay.addLayout(grid)

        gains = QGridLayout()
        self.agc_val, self.norm_val, self.lim_val = Readout("AGC"), Readout("NORMALIZER"), Readout("LIMITER GR")
        for i, w in enumerate((self.agc_val, self.norm_val, self.lim_val)):
            gains.addWidget(w, 0, i)
        lay.addLayout(gains)
        reset = QPushButton("RESET LOUDNESS")
        reset.setObjectName("reset-loudness-btn")
        reset.clicked.connect(on_reset)
        lay.addWidget(reset)

    def update(self, proc, target_lufs, ceiling_db, integrated=None):
        m = proc.meters
        self.in_l.set_db(lin_to_db(m.in_peak[0]))
        self.in_r.set_db(lin_to_db(m.in_peak[1]))
        self.out_l.set_db(lin_to_db(m.out_peak[0]))
        self.out_r.set_db(lin_to_db(m.out_peak[1]))
        self.agc.set_db(m.agc_gain_db)
        self.norm.set_db(m.norm_gain_db)
        self.lim.set_db(m.lim_gr_db)
        st = proc.out_lufs.short_term
        self.momentary.set(fmt_lufs(proc.out_lufs.momentary))
        self.short.set(fmt_lufs(st), T.GREEN if math.isfinite(st) and abs(st - target_lufs) <= 1 else T.AMBER)
        self.target.set(f"{target_lufs:.1f}")
        self.tp.set(f"{max(m.out_tp_db, -60):5.1f}", T.RED if m.out_tp_db > ceiling_db + 0.1 else None)
        self.tp_max.set(f"{max(m.max_tp_db, -60):5.1f}", T.RED if m.max_tp_db > ceiling_db + 0.1 else T.TEXT)
        self.in_lufs.set(fmt_lufs(proc.in_lufs.short_term))
        self.agc_val.set(f"{m.agc_gain_db:+.1f} dB")
        self.norm_val.set(f"{m.norm_gain_db:+.1f} dB")
        self.lim_val.set(f"{m.lim_gr_db:.1f} dB", T.AMBER if m.lim_gr_db < -3 else None)
        if integrated is not None:
            ok = math.isfinite(integrated) and abs(integrated - target_lufs) <= 1
            self.integrated.set(fmt_lufs(integrated), T.GREEN if ok else T.AMBER)
