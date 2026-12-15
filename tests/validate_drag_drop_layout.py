# -*- coding: utf-8 -*-
"""Exercise the actual Chromium drag runtime without opening the desktop application."""
import json
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PyQt6.QtCore import Qt, QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWebEngineWidgets import QWebEngineView

from modules.print_layout_editor import inject_layout_runtime


def fail(message):
    raise AssertionError(message)


def main():
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication(["drag-layout-validation"])
    html = """<!doctype html><html><head><meta charset="utf-8"></head><body>
    <div class="ticket"><p class="spec-line">مدول نرمی مبنا: ۲٫۹۵</p><table><tr><td>الف</td><td>ب</td></tr><tr><td>ج</td><td>د</td></tr></table></div>
    <div class="ticket"><p class="spec-line">مدول نرمی مبنا: ۲٫۹۵</p><table><tr><td>الف</td><td>ب</td></tr><tr><td>ج</td><td>د</td></tr></table></div>
    <div class="ticket"><p class="spec-line">مدول نرمی مبنا: ۲٫۹۵</p><table><tr><td>الف</td><td>ب</td></tr><tr><td>ج</td><td>د</td></tr></table></div>
    </body></html>"""
    initial = {"technical-line:0": {"x": 30, "y": -5}}
    view = QWebEngineView()
    view.resize(900, 900)
    view.show()
    loop = QEventLoop()
    state = {"loaded": False, "result": None, "error": None}

    def loaded(ok):
        state["loaded"] = bool(ok)
        if not ok:
            state["error"] = "Chromium could not load the editor test document."
            loop.quit()
            return

        javascript = r"""
        (function () {
          const nodes = Array.from(document.querySelectorAll('[data-layout-id="technical-line:0"]'));
          if (nodes.length !== 3) return JSON.stringify({error:"expected three linked ticket elements", count:nodes.length});
          if (typeof window.__mineralGetLayout !== "function") return JSON.stringify({error:"save function missing"});
          const first = nodes[0];
          first.dispatchEvent(new PointerEvent("pointerdown", {
            bubbles:true, cancelable:true, button:0, clientX:10, clientY:20
          }));
          document.dispatchEvent(new PointerEvent("pointermove", {
            bubbles:true, cancelable:true, button:0, clientX:35, clientY:50
          }));
          document.dispatchEvent(new PointerEvent("pointerup", {
            bubbles:true, cancelable:true, button:0, clientX:35, clientY:50
          }));
          const values = nodes.map(node => node.getAttribute("data-ml-x") + "px " + node.getAttribute("data-ml-y") + "px");
          const cells = Array.from(document.querySelectorAll('[data-size-id="cell:0:0:0"]'));
          const firstCell = cells[0];
          const rect = firstCell.getBoundingClientRect();
          const initialCellWidth = rect.width;
          firstCell.dispatchEvent(new PointerEvent("pointerdown", {
            bubbles:true, cancelable:true, button:0, clientX:rect.right-2, clientY:rect.top+rect.height/2
          }));
          document.dispatchEvent(new PointerEvent("pointermove", {
            bubbles:true, cancelable:true, button:0, clientX:rect.right+28, clientY:rect.top+rect.height/2
          }));
          document.dispatchEvent(new PointerEvent("pointerup", {bubbles:true, cancelable:true, button:0}));
          // Shrink the same cell past its original width; the old 12px clamp
          // prevented users from freely reducing small print columns.
          const grownRect = firstCell.getBoundingClientRect();
          firstCell.dispatchEvent(new PointerEvent("pointerdown", {
            bubbles:true, cancelable:true, button:0, clientX:grownRect.right-1, clientY:grownRect.top+grownRect.height/2
          }));
          document.dispatchEvent(new PointerEvent("pointermove", {
            bubbles:true, cancelable:true, button:0, clientX:grownRect.right-61, clientY:grownRect.top+grownRect.height/2
          }));
          document.dispatchEvent(new PointerEvent("pointerup", {bubbles:true, cancelable:true, button:0}));
          const row = document.querySelector('[data-size-id="row:0:0"]');
          const rowRect = row.getBoundingClientRect();
          const initialRowHeight = rowRect.height;
          const bottomCell = row.querySelector("td:last-child");
          const bottomRect = bottomCell.getBoundingClientRect();
          bottomCell.dispatchEvent(new PointerEvent("pointerdown", {
            bubbles:true, cancelable:true, button:0, clientX:bottomRect.left+bottomRect.width/2, clientY:bottomRect.bottom-1
          }));
          document.dispatchEvent(new PointerEvent("pointermove", {
            bubbles:true, cancelable:true, button:0, clientX:bottomRect.left+bottomRect.width/2, clientY:bottomRect.bottom-19
          }));
          document.dispatchEvent(new PointerEvent("pointerup", {bubbles:true, cancelable:true, button:0}));
          return JSON.stringify({
            count:nodes.length, values:values, cells:cells.length, initialCellWidth:initialCellWidth, actualCellWidth:firstCell.getBoundingClientRect().width,
            cellWidths:cells.map(node=>node.style.width),
            initialRowHeight:initialRowHeight, actualRowHeight:row.getBoundingClientRect().height,
            rowHeights:Array.from(document.querySelectorAll('[data-size-id="row:0:0"]')).map(node=>node.style.height),
            saved:JSON.parse(window.__mineralGetLayout())
          });
        })()
        """
        view.page().runJavaScript(javascript, evaluated)

    def evaluated(value):
        try:
            state["result"] = json.loads(value or "{}")
        except (TypeError, ValueError) as exc:
            state["error"] = "Invalid JavaScript result: {}".format(exc)
        loop.quit()

    view.loadFinished.connect(loaded)
    view.setHtml(inject_layout_runtime(html, editable=True, layout=initial))
    QTimer.singleShot(30000, loop.quit)
    loop.exec()
    view.loadFinished.disconnect(loaded)

    result = state["result"] or {}
    if state["error"]:
        fail(state["error"])
    if not state["loaded"]:
        fail("Chromium editor test timed out while loading.")
    if result.get("error"):
        fail(result["error"])
    if result.get("count") != 3:
        fail("Expected the same field on all three copies; got {}".format(result))
    if result.get("values") != ["55px 25px"] * 3:
        fail("Dragging did not move all three copies together: {}".format(result))
    saved = result.get("saved", {})
    if saved.get("technical-line:0") != {"x": 55, "y": 25}:
        fail("Dragged offsets were not returned for saving: {}".format(saved))
    cell_size = saved.get("__size__:cell:0:0:0", {})
    row_size = saved.get("__size__:row:0:0", {})
    if cell_size.get("width", 0) <= 0 or row_size.get("height", 0) <= 0:
        fail("Mouse resizing did not persist private cell width and shared row height: {}".format(saved))
    if cell_size.get("width", float("inf")) >= result.get("initialCellWidth", 0):
        fail("Dragging the column edge inward did not reduce it below its original width: {}".format(result))
    if row_size.get("height", float("inf")) >= result.get("initialRowHeight", 0):
        fail("Dragging the row edge upward did not save a height below its original value: {}".format(result))
    if result.get("actualRowHeight", float("inf")) >= result.get("initialRowHeight", 0):
        fail("Chromium table layout did not visually reduce the row height: {}".format(result))
    if len(set(result.get("cellWidths", []))) != 1 or len(set(result.get("rowHeights", []))) != 1:
        fail("Resized dimensions were not synchronized across all three ticket copies: {}".format(result))

    # Reload the editor with the exact saved layout and verify Chromium keeps
    # the row and its cells at the saved height after a full document reload.
    reload_loop = QEventLoop()
    reload_state = {"loaded": False, "result": None, "error": None}

    def reload_evaluated(value):
        try:
            reload_state["result"] = json.loads(value or "{}")
        except (TypeError, ValueError) as exc:
            reload_state["error"] = str(exc)
        reload_loop.quit()

    def reload_loaded(ok):
        reload_state["loaded"] = bool(ok)
        if not ok:
            reload_state["error"] = "Chromium could not reload saved layout."
            reload_loop.quit()
            return
        view.page().runJavaScript(
            r"""(function () {
              const rows = Array.from(document.querySelectorAll('[data-size-id="row:0:0"]'));
              return JSON.stringify({
                rows: rows.map(row => row.getBoundingClientRect().height),
                cells: rows.map(row => Array.from(row.cells).map(cell => cell.getBoundingClientRect().height))
              });
            })()""",
            reload_evaluated
        )

    view.loadFinished.connect(reload_loaded)
    view.setHtml(inject_layout_runtime(html, editable=True, layout=saved))
    QTimer.singleShot(30000, reload_loop.quit)
    reload_loop.exec()
    view.loadFinished.disconnect(reload_loaded)
    if reload_state["error"] or not reload_state["loaded"]:
        fail("Saved layout reload failed: {}".format(reload_state))
    reloaded = reload_state["result"] or {}
    expected_height = float(row_size["height"])
    if not reloaded.get("rows") or any(abs(value - expected_height) > 1 for value in reloaded["rows"]):
        fail("Saved row height reverted after reopening the editor: {}".format(reloaded))
    if any(abs(value - expected_height) > 1 for row_cells in reloaded.get("cells", []) for value in row_cells):
        fail("Saved cell heights reverted after reopening the editor: {}".format(reloaded))

    print("Chromium drag-and-drop, resize and save/reopen validation passed: {}".format(saved))
    view.close()
    view.deleteLater()
    app.quit()


if __name__ == "__main__":
    main()
