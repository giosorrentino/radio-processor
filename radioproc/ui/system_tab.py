from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from .. import autostart
from ..settings import config_dir
from .widgets import label, panel


class SystemTab(QWidget):
    def __init__(self, cfg, on_change):
        super().__init__()
        self.cfg = cfg
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)

        audio = panel()
        g = QGridLayout(audio)
        g.addWidget(label("AUDIO ENGINE", "section"), 0, 0, 1, 2)
        self.sr = QComboBox()
        self.sr.setObjectName("system-samplerate-select")
        self.sr.addItems(["44100", "48000"])
        self.sr.setCurrentText(str(cfg.sample_rate))
        self.sr.currentTextChanged.connect(lambda v: (setattr(cfg, "sample_rate", int(v)), on_change()))
        self.bs = QComboBox()
        self.bs.setObjectName("system-blocksize-select")
        self.bs.addItems(["256", "512", "1024", "2048"])
        self.bs.setCurrentText(str(cfg.blocksize))
        self.bs.currentTextChanged.connect(lambda v: (setattr(cfg, "blocksize", int(v)), on_change()))
        g.addWidget(label("SAMPLE RATE"), 1, 0)
        g.addWidget(self.sr, 1, 1)
        g.addWidget(label("BLOCK SIZE (latenza)"), 2, 0)
        g.addWidget(self.bs, 2, 1)
        g.addWidget(label("Le modifiche si applicano al prossimo START. 1024 @ 48 kHz ≈ 21 ms: "
                          "stabile per 24/7 su PC di regia.", "help"), 3, 0, 1, 2)
        g.setRowStretch(4, 1)

        boot = panel()
        v = QVBoxLayout(boot)
        v.addWidget(label("AVVIO & 24/7", "section"))
        self.win = QCheckBox("Avvia RadioProc con Windows")
        self.win.setObjectName("system-windows-autostart-toggle")
        self.win.setEnabled(autostart.supported())
        self.win.setChecked(autostart.is_enabled())
        self.win.toggled.connect(autostart.set_enabled)
        v.addWidget(self.win)
        for text, attr, tid in (("Avvia il processore all'apertura (ultimi dispositivi)", "auto_start_processing",
                                 "system-autoprocess-toggle"),
                                ("Avvia ridotto a icona", "start_minimized", "system-start-minimized-toggle"),
                                ("Chiudendo la finestra resta nella tray", "minimize_to_tray", "system-tray-toggle")):
            cb = QCheckBox(text)
            cb.setObjectName(tid)
            cb.setChecked(getattr(cfg, attr))
            cb.toggled.connect(lambda val, a=attr: (setattr(cfg, a, bool(val)), on_change()))
            v.addWidget(cb)
        v.addWidget(label("Watchdog: se un dispositivo sparisce (driver, sleep, USB) il processore "
                          "riprova automaticamente ogni 3 s.", "help"))
        v.addWidget(label(f"Config & preset: {config_dir()}", "help"))
        for i in range(v.count()):
            w = v.itemAt(i).widget()
            if hasattr(w, "setWordWrap"):
                w.setWordWrap(True)
        v.addStretch()
        lay.addWidget(audio, 1)
        lay.addWidget(boot, 1)
