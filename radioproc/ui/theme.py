BG = "#0B0D10"
PANEL = "#13161B"
PANEL_2 = "#181C22"
BORDER = "#252B34"
TEXT = "#D7DCE2"
DIM = "#7C8794"
AMBER = "#FFB000"
GREEN = "#39E07A"
RED = "#FF453A"
CYAN = "#36C5F0"

FONT_UI = "Bahnschrift"
FONT_NUM = "Consolas"

QSS = f"""
* {{ font-family: "{FONT_UI}", "Segoe UI", sans-serif; font-size: 12px; color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {BG}; }}
QFrame#panel {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 4px; }}
QFrame#header {{ background: {PANEL}; border-bottom: 2px solid {AMBER}; }}
QLabel#title {{ font-size: 20px; font-weight: 700; letter-spacing: 3px; color: {TEXT}; }}
QLabel#subtitle {{ color: {DIM}; letter-spacing: 2px; font-size: 10px; }}
QLabel#caption {{ color: {DIM}; font-size: 10px; letter-spacing: 1.5px; text-transform: uppercase; }}
QLabel#section {{ color: {AMBER}; font-size: 11px; font-weight: 700; letter-spacing: 2px; }}
QLabel#value {{ font-family: "{FONT_NUM}"; color: {TEXT}; font-size: 11px; }}
QLabel#bigvalue {{ font-family: "{FONT_NUM}"; font-size: 26px; font-weight: 700; color: {GREEN}; }}
QLabel#midvalue {{ font-family: "{FONT_NUM}"; font-size: 16px; font-weight: 700; color: {TEXT}; }}
QLabel#warning {{ color: {RED}; font-weight: 600; }}
QLabel#ok {{ color: {GREEN}; font-weight: 600; }}
QLabel#help {{ color: {DIM}; line-height: 150%; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; background: {PANEL}; top: -1px; }}
QTabBar::tab {{ background: {BG}; color: {DIM}; padding: 9px 18px; border: 1px solid {BORDER};
    border-bottom: none; margin-right: 2px; letter-spacing: 1.5px; font-weight: 600; }}
QTabBar::tab:selected {{ background: {PANEL}; color: {AMBER}; border-top: 2px solid {AMBER}; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QPushButton {{ background: {PANEL_2}; border: 1px solid {BORDER}; padding: 7px 14px; border-radius: 3px;
    font-weight: 600; letter-spacing: 1px; }}
QPushButton:hover {{ border-color: {AMBER}; color: {AMBER}; }}
QPushButton:pressed {{ background: {BG}; }}
QPushButton#onair {{ min-width: 120px; padding: 9px 18px; font-size: 13px; }}
QPushButton#onair:checked {{ background: {RED}; color: #fff; border-color: {RED}; }}
QPushButton#bypass:checked {{ background: {AMBER}; color: #111; border-color: {AMBER}; }}
QPushButton#toggle:checked {{ background: #1F3A2A; color: {GREEN}; border-color: {GREEN}; }}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{ background: {BG}; border: 1px solid {BORDER}; padding: 5px 8px;
    border-radius: 3px; min-height: 18px; }}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: {AMBER}; }}
QComboBox QAbstractItemView {{ background: {PANEL}; selection-background-color: {AMBER}; selection-color: #111; }}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {AMBER}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {TEXT}; width: 12px; height: 14px; margin: -6px 0; border-radius: 2px; }}
QSlider::handle:horizontal:hover {{ background: {AMBER}; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {BORDER}; background: {BG}; }}
QCheckBox::indicator:checked {{ background: {AMBER}; border-color: {AMBER}; }}
QStatusBar {{ background: {PANEL}; color: {DIM}; border-top: 1px solid {BORDER}; }}
QScrollArea {{ border: none; background: {PANEL}; }}
QWidget#scrollcontent {{ background: {PANEL}; }}
QToolTip {{ background: {PANEL}; color: {TEXT}; border: 1px solid {AMBER}; }}
"""
