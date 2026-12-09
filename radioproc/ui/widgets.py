import math

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget

from . import theme as T


def lin_to_db(v):
    return 20 * math.log10(v) if v > 1e-6 else -120.0


def label(text, name="caption"):
    w = QLabel(text)
    w.setObjectName(name)
    return w


def panel():
    f = QFrame()
    f.setObjectName("panel")
    return f


class LevelMeter(QWidget):
    """Segmented LED bar meter. gr=True draws gain reduction downward from the top."""

    def __init__(self, caption="", lo=-48.0, hi=0.0, gr=False, width=16):
        super().__init__()
        self.caption, self.lo, self.hi, self.gr = caption, lo, hi, gr
        self.db, self.peak, self.peak_age = lo, lo, 0
        self.setMinimumSize(width, 120)
        self.setFixedWidth(width + 10)

    def set_db(self, db):
        db = max(self.lo, min(self.hi, db))
        if self.gr or self.lo < 0 < self.hi:
            self.db = db
        else:
            self.db = db if db > self.db else self.db - 1.2
            if db >= self.peak:
                self.peak, self.peak_age = db, 0
            else:
                self.peak_age += 1
                if self.peak_age > 45:
                    self.peak -= 0.8
        self.update()

    def _frac(self, db):
        return (db - self.lo) / (self.hi - self.lo)

    def paintEvent(self, _):
        p = QPainter(self)
        r = self.rect().adjusted(5, 2, -5, -16)
        p.fillRect(r, QColor(T.BG))
        segs, gap = 40, 2
        h = (r.height() - gap * (segs - 1)) / segs
        for i in range(segs):
            y = r.bottom() - (i + 1) * h - i * gap + 1
            if self.gr:
                y = r.top() + i * (h + gap)
                lit = i / segs < abs(self.db) / abs(self.lo)
                col = QColor(T.AMBER)
            elif self.lo < 0 < self.hi:
                f = (i + 0.5) / segs
                z, v = self._frac(0.0), self._frac(self.db)
                lit = min(z, v) <= f <= max(z, v) or abs(f - z) < 0.5 / segs
                col = QColor(T.CYAN)
            else:
                f = (i + 0.5) / segs
                lit = f <= self._frac(self.db)
                db_here = self.lo + f * (self.hi - self.lo)
                col = QColor(T.RED if db_here > -3 else T.AMBER if db_here > -12 else T.GREEN)
            if not lit:
                col.setAlpha(28)
            p.fillRect(QRectF(r.left(), y, r.width(), h), col)
        if not self.gr and not self.lo < 0 < self.hi and self.peak > self.lo:
            y = r.bottom() - self._frac(self.peak) * r.height()
            p.fillRect(QRectF(r.left(), y - 1, r.width(), 2), QColor(T.TEXT))
        p.setPen(QPen(QColor(T.DIM)))
        p.setFont(QFont(T.FONT_UI, 7))
        p.drawText(QRectF(0, self.height() - 14, self.width(), 14), Qt.AlignCenter, self.caption)


class Readout(QWidget):
    def __init__(self, caption, size="midvalue"):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)
        lay.addWidget(label(caption))
        self.value = label("—", size)
        lay.addWidget(self.value)

    def set(self, text, color=None):
        self.value.setText(text)
        if color:
            self.value.setStyleSheet(f"color: {color};")


class ParamSlider(QWidget):
    """Slider bound to obj.attr (float). Calls on_change() after each user edit."""

    def __init__(self, caption, obj, attr, lo, hi, step, unit="", on_change=None, tip=""):
        super().__init__()
        self.obj, self.attr, self.lo, self.step, self.unit = obj, attr, lo, step, unit
        self.on_change = on_change
        self._sync = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(2)
        top = QHBoxLayout()
        top.addWidget(label(caption))
        top.addStretch()
        self.val = label("", "value")
        top.addWidget(self.val)
        lay.addLayout(top)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, int(round((hi - lo) / step)))
        self.slider.valueChanged.connect(self._changed)
        self.slider.setObjectName(f"slider-{attr}")
        if tip:
            self.setToolTip(tip)
        lay.addWidget(self.slider)
        self.sync()

    def _fmt(self, v):
        digits = 0 if self.step >= 1 else 1 if self.step >= 0.1 else 2
        return f"{v:.{digits}f} {self.unit}".strip()

    def _changed(self, pos):
        v = self.lo + pos * self.step
        self.val.setText(self._fmt(v))
        if self._sync:
            return
        setattr(self.obj, self.attr, float(v))
        if self.on_change:
            self.on_change()

    def sync(self):
        self._sync = True
        v = float(getattr(self.obj, self.attr))
        self.slider.setValue(int(round((v - self.lo) / self.step)))
        self.val.setText(self._fmt(v))
        self._sync = False


class Led(QWidget):
    def __init__(self, size=12):
        super().__init__()
        self.setFixedSize(size, size)
        self.color = QColor(T.DIM)

    def set_color(self, c):
        self.color = QColor(c)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        glow = QColor(self.color)
        glow.setAlpha(70)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(self.rect())
        p.setBrush(self.color)
        p.drawEllipse(self.rect().adjusted(2, 2, -2, -2))
