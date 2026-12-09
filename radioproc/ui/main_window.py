import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QInputDialog, QLabel, QMainWindow,
                               QMenu, QMessageBox, QPushButton, QSystemTrayIcon, QTabWidget, QVBoxLayout, QWidget)

from .. import APP_TITLE, APP_VERSION, routing
from ..audio_engine import AudioEngine
from ..processor import BroadcastProcessor
from ..settings import all_presets, apply_processing, delete_preset, save_config, save_preset
from . import theme as T
from .meters_panel import MetersPanel
from .processing_tabs import DynamicsTab, InputTab, MultibandTab, scroll
from .routing_tab import RoutingTab
from .system_tab import SystemTab
from .widgets import Led, label


def app_icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(T.PANEL))
    p.setPen(QColor(T.AMBER))
    p.drawRoundedRect(2, 2, 60, 60, 10, 10)
    for i, h in enumerate((18, 34, 46, 30, 20)):
        p.fillRect(10 + i * 9, 54 - h, 6, h, QColor(T.AMBER if i != 2 else T.GREEN))
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self, cfg, autostart=False, minimized=False):
        super().__init__()
        self.cfg = cfg
        self.proc = BroadcastProcessor(cfg.processing, cfg.sample_rate)
        self.engine = AudioEngine(self.proc)
        self.want_running = False
        self._quitting = False
        self._last_int = 0.0
        self.setWindowTitle(f"{APP_TITLE} {APP_VERSION}")
        self.setWindowIcon(app_icon())
        self.resize(1440, 860)
        self.setStyleSheet(T.QSS)
        self._build()
        self._tray()

        self.ui_timer = QTimer(self, interval=33, timeout=self._tick)
        self.ui_timer.start()
        self.watchdog = QTimer(self, interval=3000, timeout=self._watchdog)
        self.watchdog.start()
        self.autosave = QTimer(self, interval=15000, timeout=lambda: save_config(self.cfg))
        self.autosave.start()
        if autostart or cfg.auto_start_processing and cfg.input_device and cfg.output_device:
            QTimer.singleShot(800, self.start)
        if minimized or cfg.start_minimized:
            QTimer.singleShot(0, self.hide if self.tray else self.showMinimized)

    # ---------- layout ----------
    def _build(self):
        root = QWidget(objectName="root")
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._header())
        body = QHBoxLayout()
        body.setContentsMargins(14, 14, 14, 14)
        body.setSpacing(14)
        self.meters = MetersPanel(lambda: self.proc.reset_meters())
        body.addWidget(self.meters.frame)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("main-tabs")
        ps = self.cfg.processing
        self.routing_tab = RoutingTab(self.cfg)
        self.mb_tab = MultibandTab(ps, self.on_param)
        self.dyn_tab = DynamicsTab(ps, self.on_param, self.set_target)
        self.in_tab = InputTab(ps, self.on_param)
        self.tabs.addTab(self.routing_tab, "ROUTING")
        self.tabs.addTab(scroll(self.mb_tab), "MULTIBANDA")
        self.tabs.addTab(self.dyn_tab, "AGC · LUFS · TRUE-PEAK")
        self.tabs.addTab(self.in_tab, "INGRESSO · EQ")
        self.tabs.addTab(SystemTab(self.cfg, self.on_param), "SISTEMA")
        body.addWidget(self.tabs, 1)
        v.addLayout(body, 1)
        self.setCentralWidget(root)
        self.status = self.statusBar()
        self.status_info = QLabel()
        self.status.addPermanentWidget(self.status_info)

    def _header(self):
        h = QWidget(objectName="header")
        h.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(h)
        lay.setContentsMargins(18, 10, 18, 10)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(label("RADIOPROC", "title"))
        titles.addWidget(label("5-BAND · LUFS LOUDNESS · TRUE-PEAK  ·  RADIODJ → SECASTER", "subtitle"))
        lay.addLayout(titles)
        lay.addSpacing(24)
        self.led = Led(14)
        lay.addWidget(self.led)
        self.state = label("STOPPED", "midvalue")
        self.state.setObjectName("midvalue")
        self.state.setAccessibleName("status-label")
        lay.addWidget(self.state)
        lay.addStretch()
        lay.addWidget(label("PRESET"))
        self.preset = QComboBox()
        self.preset.setObjectName("preset-select")
        self.preset.setMinimumWidth(230)
        self._load_presets(self.cfg.last_preset)
        self.preset.activated.connect(lambda _: self.apply_preset(self.preset.currentText()))
        lay.addWidget(self.preset)
        for text, tid, fn in (("SALVA", "preset-save-btn", self.save_preset),
                              ("ELIMINA", "preset-delete-btn", self.delete_preset)):
            b = QPushButton(text)
            b.setObjectName(tid)
            b.clicked.connect(fn)
            lay.addWidget(b)
        lay.addSpacing(16)
        self.bypass_btn = QPushButton("BYPASS", objectName="bypass", checkable=True)
        self.bypass_btn.toggled.connect(self.set_bypass)
        lay.addWidget(self.bypass_btn)
        self.onair = QPushButton("START", objectName="onair", checkable=True)
        self.onair.clicked.connect(lambda on: self.start() if on else self.stop())
        lay.addWidget(self.onair)
        return h

    def _tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_TITLE)
        m = QMenu()
        for text, fn in (("Mostra", self._show), ("Bypass on/off", self.bypass_btn.toggle), ("Esci", self.quit)):
            a = QAction(text, self)
            a.triggered.connect(fn)
            m.addAction(a)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self._show() if r == QSystemTrayIcon.DoubleClick else None)
        self.tray.show()

    # ---------- presets / params ----------
    def _load_presets(self, select=None):
        self.presets = all_presets()
        self.preset.clear()
        self.preset.addItems(list(self.presets))
        if select in self.presets:
            self.preset.setCurrentText(select)

    def apply_preset(self, name):
        if name not in self.presets:
            return
        apply_processing(self.cfg.processing, self.presets[name])
        self.cfg.last_preset = name
        for t in (self.mb_tab, self.dyn_tab, self.in_tab):
            t.sync()
        self.proc.mark_dirty()
        self.status.showMessage(f"Preset caricato: {name}", 4000)

    def save_preset(self):
        name, ok = QInputDialog.getText(self, "Salva preset", "Nome preset:", text=self.preset.currentText())
        if ok and name.strip():
            saved = save_preset(name.strip(), self.cfg.processing)
            self.cfg.last_preset = saved
            self._load_presets(saved)
            self.status.showMessage(f"Preset salvato: {saved}", 4000)

    def delete_preset(self):
        name = self.preset.currentText()
        if delete_preset(name):
            self._load_presets()
            self.status.showMessage(f"Preset eliminato: {name}", 4000)
        else:
            QMessageBox.information(self, "Preset", "I preset di fabbrica non possono essere eliminati.")

    def on_param(self, rebuild=False):
        if rebuild:
            self.proc.mark_dirty()

    def set_target(self, lufs):
        self.cfg.processing.loud_target_lufs = float(lufs)
        self.dyn_tab.sync()

    def set_bypass(self, on):
        self.proc.bypass = on

    # ---------- engine ----------
    def start(self):
        warns = self.routing_tab.warnings()
        if any("STESSO" in w for w in warns):
            QMessageBox.critical(self, "Routing", warns[0])
            self.onair.setChecked(False)
            return
        i, o, m = self.routing_tab.indices()
        if i is None or o is None:
            self.onair.setChecked(False)
            if self.isVisible():
                QMessageBox.warning(self, "Routing", "Dispositivi non trovati: controlla la scheda ROUTING.")
            return
        if self.proc.fs != self.cfg.sample_rate:
            bypass = self.proc.bypass
            self.proc = BroadcastProcessor(self.cfg.processing, self.cfg.sample_rate)
            self.proc.bypass = bypass
            self.engine.processor = self.proc
        self.want_running = True
        self.onair.setChecked(True)
        ok = self.engine.start(i, o, self.cfg.sample_rate, self.cfg.blocksize, self.cfg.hostapi, m)
        if not ok:
            self.status.showMessage(f"Errore audio: {self.engine.last_error} — riprovo…", 6000)
        save_config(self.cfg)

    def stop(self):
        self.want_running = False
        self.engine.stop()
        self.onair.setChecked(False)
        save_config(self.cfg)

    def _watchdog(self):
        if self.want_running and not self.engine.active:
            i, o, m = self.routing_tab.indices()
            if i is not None and o is not None:
                self.engine.start(i, o, self.cfg.sample_rate, self.cfg.blocksize, self.cfg.hostapi, m)
            else:
                self.routing_tab.refresh()

    def _tick(self):
        ps = self.cfg.processing
        now = time.monotonic()
        integ = None
        if now - self._last_int > 1.0:
            integ, self._last_int = self.proc.out_lufs.integrated(), now
        self.meters.update(self.proc, ps.loud_target_lufs, ps.tp_ceiling_db, integ)
        self.mb_tab.update_meters(self.proc.meters.band_gr_db)
        if self.engine.active:
            st, col = ("BYPASS", T.AMBER) if self.proc.bypass else ("ON AIR", T.RED)
        elif self.want_running:
            st, col = "RICONNESSIONE…", T.AMBER
        else:
            st, col = "STOPPED", T.DIM
        self.state.setText(st)
        self.state.setStyleSheet(f"color: {col};")
        self.led.set_color(col)
        self.onair.setText("STOP" if self.want_running else "START")
        self.status_info.setText(f"{self.cfg.hostapi} · {self.cfg.sample_rate} Hz · block {self.cfg.blocksize} · "
                                 f"CPU {self.engine.cpu_load * 100:4.1f}% · xrun {self.engine.xruns}")

    # ---------- window ----------
    def _show(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit(self):
        self._quitting = True
        self.close()

    def closeEvent(self, e):
        if self.tray and self.cfg.minimize_to_tray and not self._quitting:
            e.ignore()
            self.hide()
            self.tray.showMessage(APP_TITLE, "RadioProc continua a processare in background.",
                                  QSystemTrayIcon.Information, 2500)
            return
        self.engine.stop()
        save_config(self.cfg)
        e.accept()
        QApplication.instance().quit()
