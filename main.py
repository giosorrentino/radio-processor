import argparse
import sys


def main():
    ap = argparse.ArgumentParser(description="RadioProc broadcast processor")
    ap.add_argument("--autostart", action="store_true", help="avvia subito il processing con gli ultimi dispositivi")
    ap.add_argument("--minimized", action="store_true", help="avvia nella system tray")
    ap.add_argument("--screenshot", help=argparse.SUPPRESS)
    args = ap.parse_args()

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from radioproc.settings import load_config
    from radioproc.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("RadioProcessor")
    app.setQuitOnLastWindowClosed(False)
    win = MainWindow(load_config(), autostart=args.autostart, minimized=args.minimized)
    if not args.minimized:
        win.show()
    if args.screenshot:
        def snap():
            for i in range(win.tabs.count()):
                win.tabs.setCurrentIndex(i)
                app.processEvents()
                win.grab().save(f"{args.screenshot}_{i}.png")
            app.quit()
        QTimer.singleShot(1500, snap)
    code = app.exec()
    win.engine.stop()
    if win.tray:
        win.tray.hide()
    del win
    del app
    sys.exit(code)


if __name__ == "__main__":
    main()
