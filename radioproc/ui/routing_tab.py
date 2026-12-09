from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget)

from .. import routing
from . import theme as T
from .widgets import label

NONE = "— nessuno —"


class RoutingDiagram(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(130)
        self.inp, self.out, self.ok = "CABLE-A", "CABLE-B", True

    def set_names(self, inp, out, ok):
        self.inp, self.out, self.ok = inp or "?", out or "?", ok
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        nodes = [("RadioDJ", "Player / automazione", T.DIM), (self.inp, "cavo virtuale A", T.CYAN),
                 ("RADIOPROC", "5-band · LUFS · TP", T.AMBER), (self.out, "cavo virtuale B", T.CYAN),
                 ("SECaster", "encoder MP3/AAC", T.DIM), ("Icecast / Shoutcast", "ascoltatori", T.DIM)]
        n, gap = len(nodes), 22
        w = (self.width() - gap * (n - 1) - 4) / n
        h, y = 74, (self.height() - 74) / 2
        for i, (title, sub, col) in enumerate(nodes):
            x = 2 + i * (w + gap)
            c = QColor(T.RED if (i in (1, 3) and not self.ok) else col)
            p.setPen(QPen(c, 2 if i == 2 else 1))
            p.setBrush(QColor(T.PANEL_2 if i != 2 else "#2A2210"))
            p.drawRoundedRect(QRectF(x, y, w, h), 4, 4)
            p.setPen(QColor(T.TEXT))
            p.setFont(QFont(T.FONT_UI, 9, QFont.Bold))
            p.drawText(QRectF(x + 6, y + 10, w - 12, 34), Qt.AlignCenter | Qt.TextWordWrap, title[:40])
            p.setPen(QColor(T.DIM))
            p.setFont(QFont(T.FONT_UI, 7))
            p.drawText(QRectF(x + 4, y + 46, w - 8, 20), Qt.AlignCenter, sub)
            if i < n - 1:
                p.setPen(QPen(QColor(T.AMBER), 2))
                ax = x + w + 3
                p.drawLine(int(ax), int(y + h / 2), int(ax + gap - 6), int(y + h / 2))
                p.drawLine(int(ax + gap - 10), int(y + h / 2 - 4), int(ax + gap - 6), int(y + h / 2))
                p.drawLine(int(ax + gap - 10), int(y + h / 2 + 4), int(ax + gap - 6), int(y + h / 2))


HELP = """<b style='color:#FFB000'>CONFIGURAZIONE CONSIGLIATA (2 cavi virtuali, es. VB-Audio Cable A+B)</b><br><br>
<b>1 · RadioDJ</b> → Options → Sound Card: imposta l'uscita <i>Main Player</i> (e cart/jingle/assisted)
su <b>{a_in}</b>. Nessun altro software deve usare quel cavo.<br>
<b>2 · RadioProc</b> (questa finestra): <b>Ingresso</b> = {a_out} · <b>Uscita</b> = {b_in}.
Host API consigliata: <b>Windows WASAPI</b>. Sample rate 48000 Hz su tutti i dispositivi
(Pannello audio Windows → Proprietà → Avanzate).<br>
<b>3 · Sound Empire Caster</b>: dispositivo di ingresso/cattura = <b>{b_out}</b>, 48 kHz stereo,
nessun AGC/normalizzazione interna attiva (la fa RadioProc).<br>
<b>4 · Monitor</b> (opzionale): cuffie/casse di regia per ascoltare il segnale processato.<br><br>
<span style='color:#7C8794'>Non usare mai lo stesso cavo come ingresso e uscita: crea un loop di feedback.
Il bitrate dell'encoder può creare overshoot: il true-peak a -1 dBTP (o -1.5 per MP3 ≤128k) lascia margine.</span>"""


class RoutingTab(QWidget):
    changed = Signal()

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)
        lay.addWidget(label("CATENA DI ROUTING · RADIODJ → PROCESSORE → SOUND EMPIRE CASTER", "section"))
        self.diagram = RoutingDiagram()
        lay.addWidget(self.diagram)

        g = QGridLayout()
        g.setHorizontalSpacing(12)
        self.api = QComboBox()
        self.inp, self.out, self.mon = QComboBox(), QComboBox(), QComboBox()
        for name, w in (("routing-hostapi-select", self.api), ("routing-input-select", self.inp),
                        ("routing-output-select", self.out), ("routing-monitor-select", self.mon)):
            w.setObjectName(name)
            w.setMinimumWidth(420)
        rows = [("HOST API", self.api), ("INGRESSO (da RadioDJ · cavo A Output)", self.inp),
                ("USCITA (verso SECaster · cavo B Input)", self.out), ("MONITOR REGIA (opzionale)", self.mon)]
        for r, (cap, w) in enumerate(rows):
            g.addWidget(label(cap), r, 0)
            g.addWidget(w, r, 1)
        btns = QVBoxLayout()
        self.refresh_btn = QPushButton("AGGIORNA DISPOSITIVI")
        self.refresh_btn.setObjectName("routing-refresh-btn")
        self.auto_btn = QPushButton("AUTO-RILEVA CAVI VIRTUALI")
        self.auto_btn.setObjectName("routing-autodetect-btn")
        btns.addWidget(self.refresh_btn)
        btns.addWidget(self.auto_btn)
        btns.addStretch()
        g.addLayout(btns, 0, 2, 4, 1)
        lay.addLayout(g)
        self.warn = label("", "warning")
        self.warn.setWordWrap(True)
        lay.addWidget(self.warn)
        self.help = label("", "help")
        self.help.setWordWrap(True)
        self.help.setTextFormat(Qt.RichText)
        lay.addWidget(self.help)
        lay.addStretch()

        self.refresh_btn.clicked.connect(self.refresh)
        self.auto_btn.clicked.connect(self.autodetect)
        self.api.currentTextChanged.connect(self._api_changed)
        for w in (self.inp, self.out, self.mon):
            w.currentTextChanged.connect(self._dev_changed)
        self.refresh()

    def refresh(self):
        apis = routing.hostapi_names()
        self.api.blockSignals(True)
        self.api.clear()
        self.api.addItems(apis)
        want = self.cfg.hostapi if self.cfg.hostapi in apis else routing.default_hostapi()
        self.api.setCurrentText(want)
        self.api.blockSignals(False)
        self._api_changed(want)

    def _fill(self, combo, items, current, allow_none=False):
        combo.blockSignals(True)
        combo.clear()
        if allow_none:
            combo.addItem(NONE)
        combo.addItems(items)
        if current in items:
            combo.setCurrentText(current)
        combo.blockSignals(False)

    def _api_changed(self, api):
        if not api:
            return
        self.cfg.hostapi = api
        ins = [n for _, n in routing.list_devices(api, "input")]
        outs = [n for _, n in routing.list_devices(api, "output")]
        self._fill(self.inp, ins, self.cfg.input_device)
        self._fill(self.out, outs, self.cfg.output_device)
        self._fill(self.mon, outs, self.cfg.monitor_device, allow_none=True)
        self._dev_changed()

    def autodetect(self):
        i, o = routing.suggest_routing(self.api.currentText())
        if i:
            self.inp.setCurrentText(i)
        if o:
            self.out.setCurrentText(o)
        if not (i and o):
            self.warn.setText("Non ho trovato due cavi virtuali distinti. Installa VB-Audio Cable A+B "
                              "(o VoiceMeeter) e premi AGGIORNA DISPOSITIVI.")

    def _dev_changed(self, *_):
        c = self.cfg
        c.input_device, c.output_device = self.inp.currentText(), self.out.currentText()
        c.monitor_device = "" if self.mon.currentText() == NONE else self.mon.currentText()
        warns = self.warnings()
        self.warn.setText("\n".join(warns))
        self.diagram.set_names(c.input_device, c.output_device, not routing.same_cable(c.input_device, c.output_device))
        a_out = c.input_device or "CABLE-A Output"
        b_in = c.output_device or "CABLE-B Input"
        self.help.setText(HELP.format(a_in=a_out.replace("Output", "Input"), a_out=a_out,
                                      b_in=b_in, b_out=b_in.replace("Input", "Output")))
        self.changed.emit()

    def warnings(self):
        return routing.routing_warnings(self.cfg.input_device, self.cfg.output_device)

    def indices(self):
        api = self.cfg.hostapi
        i = routing.find_device(self.cfg.input_device, api, "input")
        o = routing.find_device(self.cfg.output_device, api, "output")
        m = routing.find_device(self.cfg.monitor_device, api, "output") if self.cfg.monitor_device else None
        return i, o, m
