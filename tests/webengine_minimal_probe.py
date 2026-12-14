# -*- coding: utf-8 -*-
"""Minimal frozen PyQt5/WebEngine probe, with no Mineral application imports."""
import faulthandler
import logging
import os
import sys
import tempfile

root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
log_dir = os.path.join(root, "MineralZarin", "logs")
os.makedirs(log_dir, exist_ok=True)
log_path = os.path.join(log_dir, "qtwebengine-probe.log")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(log_path, mode="w", encoding="utf-8")],
    force=True,
)
_log_handle = logging.getLogger().handlers[0].stream
faulthandler.enable(_log_handle, all_threads=True)

flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "").split()
for flag in ("--disable-gpu", "--disable-gpu-compositing"):
    if flag not in flags:
        flags.append(flag)
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(flags).strip()
os.environ.setdefault("QT_OPENGL", "software")

bundle_root = getattr(sys, "_MEIPASS", None)
if bundle_root:
    qt_root = os.path.join(bundle_root, "PyQt5", "Qt5")
    process_path = os.path.join(qt_root, "bin", "QtWebEngineProcess.exe")
    resources_path = os.path.join(qt_root, "resources")
    locales_path = os.path.join(qt_root, "translations", "qtwebengine_locales")
    if os.path.isfile(process_path):
        os.environ["QTWEBENGINEPROCESS_PATH"] = process_path
    if os.path.isdir(resources_path):
        os.environ["QTWEBENGINE_RESOURCES_PATH"] = resources_path
    if os.path.isdir(locales_path):
        os.environ["QTWEBENGINE_LOCALES_PATH"] = locales_path

logging.info("Probe start frozen=%s executable=%s", getattr(sys, "frozen", False), sys.executable)
logging.info("Chromium flags=%s", os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS"))
logging.info("Qt OpenGL=%s", os.environ.get("QT_OPENGL"))
logging.info("WebEngine process=%s exists=%s", os.environ.get("QTWEBENGINEPROCESS_PATH"), os.path.isfile(os.environ.get("QTWEBENGINEPROCESS_PATH", "")))

# Import the WebEngine binding before QApplication, matching the required Qt order.
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication
from PyQt5.QtPrintSupport import QPrinter
from PyQt5.QtWebEngineWidgets import QWebEngineView

logging.info("Qt modules imported")
QApplication.setAttribute(Qt.AA_UseSoftwareOpenGL)
QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
app = QApplication([sys.argv[0]])
logging.info("QApplication created; creating QWebEngineView")

view = QWebEngineView()
logging.info("QWebEngineView constructed")
view.resize(900, 700)

fd, pdf_path = tempfile.mkstemp(prefix="qtwebengine-probe-", suffix=".pdf")
os.close(fd)
state = {"exit_code": 1, "finished": False}

html = """<!doctype html><html><head><meta charset="utf-8"></head>
<body><h1>QtWebEngine minimal probe</h1><p>Chromium page loaded.</p></body></html>"""

def finish(code, message):
    if state["finished"]:
        return
    state["finished"] = True
    state["exit_code"] = code
    logging.info("%s", message)
    view.close()
    view.deleteLater()
    app.exit(code)

def printed(ok):
    try:
        with open(pdf_path, "rb") as pdf_file:
            header = pdf_file.read(5)
        if ok and header == b"%PDF-":
            finish(0, "QtWebEngine page render and QPrinter PDF print passed")
        else:
            finish(1, "Print failed: callback_ok=%s pdf_header=%r" % (ok, header))
    except Exception:
        logging.exception("Could not verify generated PDF")
        finish(1, "PDF verification raised an exception")

def loaded(ok):
    logging.info("loadFinished ok=%s", ok)
    if not ok:
        finish(1, "Chromium failed to load the probe HTML")
        return
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(pdf_path)
    printer.setPageSize(QPrinter.A4)
    printer.setFullPage(True)
    logging.info("Calling QWebEnginePage.print")
    view.page().print(printer, printed)

view.loadFinished.connect(loaded)
view.show()
view.setHtml(html)
QTimer.singleShot(45000, lambda: finish(1, "QtWebEngine probe timed out"))
exit_code = app.exec_()
logging.info("Probe process exiting with code %s", exit_code)
try:
    if os.path.exists(pdf_path):
        os.remove(pdf_path)
except OSError:
    logging.exception("Could not remove temporary PDF")
sys.exit(exit_code)
