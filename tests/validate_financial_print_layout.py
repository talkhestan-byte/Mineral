# -*- coding: utf-8 -*-
"""Verify the fixed four-row financial block in the actual Chromium print renderer."""
import json
import os
import sys

os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import Qt, QEventLoop, QTimer, QUrl
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWebEngineWidgets import QWebEngineView


def check_template(app, view, filename):
    path = os.path.join(ROOT, filename)
    with open(path, "r", encoding="utf-8") as handle:
        html = handle.read()

    loop = QEventLoop()
    state = {"loaded": False, "result": None, "error": None}

    def evaluated(value):
        try:
            state["result"] = json.loads(value or "{}")
        except (TypeError, ValueError) as exc:
            state["error"] = "Invalid Chromium result: {}".format(exc)
        loop.quit()

    def loaded(ok):
        state["loaded"] = bool(ok)
        if not ok:
            state["error"] = "Chromium could not load {}".format(filename)
            loop.quit()
            return
        javascript = r"""
        (function () {
          const tables = Array.from(document.querySelectorAll(".financial"));
          return JSON.stringify({
            count: tables.length,
            copies: tables.map(table => {
              const rows = Array.from(table.querySelectorAll("tr"));
              return {
                count: rows.length,
                heights: rows.map(row => row.getBoundingClientRect().height),
                gaps: rows.slice(1).map((row, i) => {
                  const previous = rows[i].getBoundingClientRect();
                  return row.getBoundingClientRect().top - previous.bottom;
                }),
                cellsFit: rows.every(row => Array.from(row.cells).every(cell =>
                  cell.scrollHeight <= cell.clientHeight + 1 &&
                  cell.scrollWidth <= cell.clientWidth + 1 &&
                  getComputedStyle(cell).whiteSpace === "nowrap"
                )),
                labels: rows.map(row => row.innerText.trim())
              };
            })
          });
        })()
        """
        view.page().runJavaScript(javascript, evaluated)

    view.loadFinished.connect(loaded)
    view.setHtml(html, QUrl.fromLocalFile(ROOT + os.sep))
    QTimer.singleShot(30000, loop.quit)
    loop.exec()
    view.loadFinished.disconnect(loaded)

    if state["error"]:
        raise AssertionError("{}: {}".format(filename, state["error"]))
    if not state["loaded"]:
        raise AssertionError("{}: Chromium load timed out".format(filename))

    result = state["result"] or {}
    if result.get("count") != 3:
        raise AssertionError("{}: expected three financial blocks, got {}".format(filename, result))

    expected_labels = ("ارزش افزوده", "هزینه توزین", "هزینه حمل", "مبلغ کل")
    for copy_index, copy in enumerate(result.get("copies", []), start=1):
        if copy.get("count") != 4:
            raise AssertionError("{} copy {}: expected four distinct rows, got {}".format(filename, copy_index, copy))
        if not copy.get("cellsFit"):
            raise AssertionError("{} copy {}: a financial label/value wraps or overflows: {}".format(filename, copy_index, copy))
        if any(height < 30 or height > 40 for height in copy.get("heights", [])):
            raise AssertionError("{} copy {}: financial rows do not have the requested doubled fixed heights: {}".format(filename, copy_index, copy))
        if any(abs(gap) > 1.5 for gap in copy.get("gaps", [])):
            raise AssertionError("{} copy {}: unexpected vertical gaps between financial rows: {}".format(filename, copy_index, copy))
        combined = " ".join(copy.get("labels", []))
        if not all(label in combined for label in expected_labels):
            raise AssertionError("{} copy {}: one or more financial items are missing: {}".format(filename, copy_index, copy))

    print("FINANCIAL_PRINT_LAYOUT_OK {}: 3 copies x 4 quadrupled-height, non-wrapping rows".format(filename), flush=True)


def main():
    target = sys.argv[1].strip().lower() if len(sys.argv) > 1 else "scale"
    templates = {
        "scale": ("preview_print_layout.html",),
        "server": ("preview_print_layout.html",),
    }
    if target not in templates:
        raise SystemExit("Usage: validate_financial_print_layout.py [scale|server]")

    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication(["financial-print-layout-validation"])
    view = QWebEngineView()
    view.resize(1200, 900)
    view.show()
    try:
        for filename in templates[target]:
            check_template(app, view, filename)
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()


if __name__ == "__main__":
    main()
