# -*- coding: utf-8 -*-
"""Drag-and-drop editor and Chromium print renderer for the three-copy ticket."""
import json
import os
import tempfile

from PyQt6.QtCore import Qt, QEventLoop, QTimer, QUrl, QMarginsF
from PyQt6.QtGui import QPageSize, QPageLayout
from PyQt6.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QMessageBox
)
from PyQt6.QtPrintSupport import QPrinter, QPrintDialog

# Qt WebEngine must be imported before QApplication is constructed. Importing it
# lazily from a button callback can crash the Windows process (native access violation).
try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None

from modules.settings import get_setting, set_setting, init_settings

LAYOUT_SETTING_KEY = "print_layout_positions_v1"

_LAYOUT_RUNTIME = r"""
(function () {
  const saved = window.__MINERAL_LAYOUT__ || {};
  const editable = !!window.__MINERAL_EDIT_MODE__;
  const selectors = [
    // Table cells and their contents are deliberately fixed: they define the
    // printed form's grid and must never inherit drag offsets from the editor.
    [".info .ml-info-line", "info-line"],
    [".header-logo img", "logo"],
    [".company-name", "company-title"],
    [".standard-inquiry", "standard-inquiry"],
    [".header-meta .meta-line", "header-meta"],
    [".spec-line", "technical-line"],
    [".address-line", "address"],
    [".signature td", "signature"]
  ];

  document.querySelectorAll(".ticket").forEach(function (ticket) {
    ticket.querySelectorAll(".info td").forEach(function (cell) {
      let line = document.createElement("span");
      line.className = "ml-info-line";
      line.style.display = "block";
      const lines = [];
      while (cell.firstChild) {
        const node = cell.firstChild;
        if (node.nodeType === 1 && node.tagName === "BR") {
          if (line.childNodes.length) lines.push(line);
          line = document.createElement("span");
          line.className = "ml-info-line";
          line.style.display = "block";
          cell.removeChild(node);
        } else {
          line.appendChild(node);
        }
      }
      if (line.childNodes.length) lines.push(line);
      lines.forEach(function (part) { cell.appendChild(part); });
    });
    selectors.forEach(function (entry) {
      const nodes = ticket.querySelectorAll(entry[0]);
      nodes.forEach(function (node, index) {
        const id = entry[1] + ":" + index;
        node.setAttribute("data-layout-id", id);
      });
    });
    // Stable size IDs are shared across the three ticket copies: row height
    // changes are global for matching rows; each individual cell width is private.
    ticket.querySelectorAll("table").forEach(function (table, tableIndex) {
      table.querySelectorAll("tr").forEach(function (row, rowIndex) {
        row.setAttribute("data-size-id", "row:" + tableIndex + ":" + rowIndex);
        row.querySelectorAll("th,td").forEach(function (cell, cellIndex) {
          // Financial column widths are shared by every row and all three copies.
          // A per-cell width on a fixed-layout table is ignored by the column grid.
          if (table.classList.contains("financial")) {
            cell.setAttribute("data-size-id", "financial-col:" + cellIndex);
          } else {
            cell.setAttribute("data-size-id", "cell:" + tableIndex + ":" + rowIndex + ":" + cellIndex);
          }
        });
      });
    });
  });

  function positionNode(node, x, y) {
    if (!node.hasAttribute("data-layout-base-transform")) {
      const base = window.getComputedStyle(node).transform;
      node.setAttribute("data-layout-base-transform", base === "none" ? "" : base);
    }
    const base = node.getAttribute("data-layout-base-transform") || "";
    node.style.transform = "translate(" + x + "px, " + y + "px)" + (base ? " " + base : "");
    node.setAttribute("data-ml-x", String(x));
    node.setAttribute("data-ml-y", String(y));
  }

  function applySavedPositions() {
    document.querySelectorAll("[data-layout-id]").forEach(function (node) {
      const id = node.getAttribute("data-layout-id");
      const point = saved[id] || {x: 0, y: 0};
      positionNode(node, Number(point.x) || 0, Number(point.y) || 0);
    });
    document.querySelectorAll("[data-size-id]").forEach(function (node) {
      const size = saved["__size__:" + node.getAttribute("data-size-id")];
      if (!size) return;
      if (size.width > 0) node.style.width = size.width + "px";
      if (size.height > 0) {
        node.style.boxSizing = "border-box";
        node.style.minHeight = "0";
        node.style.height = size.height + "px";
        if (node.tagName === "TR") {
          node.querySelectorAll("th,td").forEach(function (cell) {
            cell.style.boxSizing = "border-box";
            cell.style.height = size.height + "px";
            cell.style.minHeight = "0";
            cell.style.paddingTop = "0";
            cell.style.paddingBottom = "0";
            const financialRow = !!node.closest("table.financial");
            const headerRow = !!node.closest("table.header");
            cell.style.lineHeight = financialRow ? "1.15" : (headerRow ? "normal" : "1px");
            cell.style.verticalAlign = "middle";
            cell.style.overflow = headerRow ? "visible" : "hidden";
          });
        }
      }
    });
  }
  applySavedPositions();
  if (editable) {
    const freeMoveStyle = document.createElement("style");
    freeMoveStyle.textContent = ".ticket{overflow:visible!important}";
    document.head.appendChild(freeMoveStyle);
    const style = document.createElement("style");
    style.textContent =
      "body{background:#d9dde2!important;padding:12px!important}" +
      ".sheet{margin:0 auto 16px!important;box-shadow:0 2px 12px #555!important}" +
      "[data-layout-id]{cursor:move!important;touch-action:none!important}" +
      "[data-size-id]{touch-action:none!important}" +
      "[data-size-id]:hover{outline:1px dashed #3b8b63!important;outline-offset:-1px!important}" +
      "[data-layout-id]:hover{outline:1px dashed #1769aa!important;outline-offset:1px!important}" +
      "[data-layout-id].ml-selected{outline:2px solid #e07a18!important;outline-offset:1px!important}" +
      "body.ml-dragging{cursor:grabbing!important;user-select:none!important}";
    document.head.appendChild(style);

    let active = null;
    let startX = 0;
    let startY = 0;
    let originX = 0;
    let originY = 0;
    let resizing = null;

    function pointFor(id) {
      return saved[id] || {x: 0, y: 0};
    }
    function setPoint(id, x, y) {
      saved[id] = {x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10};
      document.querySelectorAll('[data-layout-id="' + id + '"]').forEach(function (node) {
        positionNode(node, saved[id].x, saved[id].y);
      });
    }

    document.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) return;
      const sizeNode = event.target.closest("[data-size-id]");
      if (sizeNode) {
        const rect = sizeNode.getBoundingClientRect();
        const nearRight = Math.abs(event.clientX - rect.right) <= 9;
        const nearBottom = Math.abs(event.clientY - rect.bottom) <= 9;
        if (nearRight || nearBottom) {
          event.preventDefault();
          event.stopPropagation();
          const isCell = sizeNode.tagName === "TD" || sizeNode.tagName === "TH";
          const target = nearBottom ? sizeNode.closest("tr") : sizeNode;
          const id = target.getAttribute("data-size-id");
          const key = "__size__:" + id;
          const prior = saved[key] || {};
          resizing = {
            node: target, id: id, key: key,
            axis: nearBottom || !isCell ? "height" : "width",
            start: nearBottom || !isCell ? event.clientY : event.clientX,
            original: Number(prior[nearBottom || !isCell ? "height" : "width"]) ||
              (nearBottom || !isCell ? rect.height : rect.width)
          };
          document.body.classList.add("ml-dragging");
          return;
        }
      }
      const node = event.target.closest("[data-layout-id]");
      if (!node) return;
      event.preventDefault();
      event.stopPropagation();
      if (active) active.classList.remove("ml-selected");
      active = node;
      active.classList.add("ml-selected");
      const id = node.getAttribute("data-layout-id");
      const point = pointFor(id);
      startX = event.clientX;
      startY = event.clientY;
      originX = Number(point.x) || 0;
      originY = Number(point.y) || 0;
      document.body.classList.add("ml-dragging");
    }, true);

    document.addEventListener("pointermove", function (event) {
      if (resizing) {
        const delta = (resizing.axis === "width" ? event.clientX : event.clientY) - resizing.start;
        // Do not impose the old 12px floor: users must be able to reduce
        // dimensions below the template defaults. Keep 1px so the edge remains grabbable.
        const value = Math.max(1, Math.round((resizing.original + delta) * 10) / 10);
        const size = saved[resizing.key] || {};
        size[resizing.axis] = value;
        saved[resizing.key] = size;
        document.querySelectorAll('[data-size-id="' + resizing.id + '"]').forEach(function (node) {
          node.style.boxSizing = "border-box";
          node.style.minWidth = "0";
          node.style.minHeight = "0";
          node.style[resizing.axis] = value + "px";
          if (resizing.axis === "height" && node.tagName === "TR") {
            // A table row's height is constrained by its cells. Apply the
            // chosen height to every cell too, and clip overflow so content
            // cannot silently force the row back to its original height.
            node.querySelectorAll("th,td").forEach(function (cell) {
              cell.style.boxSizing = "border-box";
              cell.style.height = value + "px";
              cell.style.minHeight = "0";
              cell.style.paddingTop = "0";
              cell.style.paddingBottom = "0";
              const financialRow = !!node.closest("table.financial");
              const headerRow = !!node.closest("table.header");
              cell.style.lineHeight = financialRow ? "1.15" : (headerRow ? "normal" : "1px");
              cell.style.verticalAlign = "middle";
              cell.style.overflow = headerRow ? "visible" : "hidden";
            });
          }
        });
        return;
      }
      if (!active) return;
      const id = active.getAttribute("data-layout-id");
      setPoint(id, originX + event.clientX - startX, originY + event.clientY - startY);
    }, true);

    function finishDrag() {
      if (!active && !resizing) return;
      document.body.classList.remove("ml-dragging");
      active = null;
      resizing = null;
    }
    document.addEventListener("pointerup", finishDrag, true);
    document.addEventListener("pointercancel", finishDrag, true);

    window.__mineralGetLayout = function () {
      return JSON.stringify(saved);
    };
    window.__mineralResetLayout = function () {
      Object.keys(saved).forEach(function (key) { delete saved[key]; });
      applySavedPositions();
    };
  }
})();
"""


def _layout_file_path():
    """One shared layout file for the scale and server executables."""
    root = (os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
            or os.path.expanduser("~"))
    folder = os.path.join(root, "MineralZarin")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "print_layout_positions_v1.json")


def _layout_json():
    path = _layout_file_path()
    try:
        with open(path, "r", encoding="utf-8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else {}
    except (OSError, TypeError, ValueError):
        # Import the existing per-install setting once for backward compatibility.
        raw = get_setting(LAYOUT_SETTING_KEY, "{}") or "{}"
        try:
            value = json.loads(raw)
            if isinstance(value, dict) and value:
                # The new template has a permanent 50% compact-height baseline.
                # Do not let old per-install row-height overrides undo that baseline.
                value = {
                    key: item for key, item in value.items()
                    if not (key.startswith("__size__:") and isinstance(item, dict) and "height" in item)
                }
                _write_layout_file(value)
                return value
        except (TypeError, ValueError, OSError):
            pass
        return {}


def _write_layout_file(value):
    path = _layout_file_path()
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, separators=(",", ":"))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def inject_layout_runtime(html, editable=False, layout=None):
    """Attach the same movable-element runtime to editor and final print HTML."""
    layout = _layout_json() if layout is None else layout
    payload = json.dumps(layout, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    mode = "true" if editable else "false"
    script = (
        '<script>window.__MINERAL_LAYOUT__=' + payload + ';'
        'window.__MINERAL_EDIT_MODE__=' + mode + ';'
        + _LAYOUT_RUNTIME +
        '</script>'
    )
    marker = "</body>"
    if marker in html.lower():
        index = html.lower().rfind(marker)
        return html[:index] + script + html[index:]
    return html + script


def open_print_layout_editor(parent, html, asset_path):
    """Show an A4 WYSIWYG editor; dragging an item moves it on all three copies."""
    if QWebEngineView is None:
        raise RuntimeError("ماژول نمایشگر ویرایش چیدمان نصب نیست. بسته PyQt6-WebEngine باید همراه برنامه نصب شود.")

    dialog = QDialog(parent)
    dialog.setWindowTitle("ویرایش آزاد چیدمان بارنامه")
    dialog.resize(1280, 920)
    outer = QVBoxLayout(dialog)
    toolbar = QHBoxLayout()
    hint = QLabel(
        "برای جابه‌جایی هر بخش، آن را با ماوس بکش. برای تغییر ارتفاع سطر، لبه پایین آن را بکش؛ "
        "برای تغییر عرض خصوصی هر کادر، لبه راست همان کادر را بکش. تغییرات در هر سه نسخه ذخیره می‌شوند."
    )
    hint.setWordWrap(True)
    toolbar.addWidget(hint, 1)
    reset_button = QPushButton("بازگردانی چیدمان اولیه")
    save_button = QPushButton("ذخیره چیدمان")
    close_button = QPushButton("بستن")
    toolbar.addWidget(reset_button)
    toolbar.addWidget(save_button)
    toolbar.addWidget(close_button)
    outer.addLayout(toolbar)

    view = QWebEngineView(dialog)
    view.setZoomFactor(1.0)
    outer.addWidget(view, 1)

    base_url = QUrl.fromLocalFile(os.path.dirname(os.path.abspath(asset_path)) + os.sep)
    editable_html = inject_layout_runtime(html, editable=True)
    view.setHtml(editable_html, base_url)

    save_state = {"pending": False}

    def save_layout():
        if save_state["pending"]:
            return
        save_state["pending"] = True
        save_button.setEnabled(False)
        reset_button.setEnabled(False)
        close_button.setEnabled(False)

        def finish():
            save_state["pending"] = False
            save_button.setEnabled(True)
            reset_button.setEnabled(True)
            close_button.setEnabled(True)

        def received(value):
            try:
                parsed = json.loads(value or "{}")
                if not isinstance(parsed, dict):
                    raise ValueError("ساختار چیدمان معتبر نیست.")
                serialized = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
                _write_layout_file(parsed)
                set_setting(LAYOUT_SETTING_KEY, serialized)
                with open(_layout_file_path(), "r", encoding="utf-8") as handle:
                    shared_stored = json.load(handle)
                stored = get_setting(LAYOUT_SETTING_KEY, None)
                if shared_stored != parsed or stored != serialized:
                    raise RuntimeError("بازخوانی تنظیم مشترک یا محلی با مقدار ارسالی یکسان نیست.")
                QMessageBox.information(dialog, "ذخیره چیدمان", "ذخیره‌سازی و بازخوانی چیدمان تأیید شد.")
            except Exception as exc:
                QMessageBox.critical(dialog, "خطا", "ذخیره چیدمان انجام نشد: {}".format(exc))
            finally:
                finish()

        view.page().runJavaScript(
            "window.__mineralGetLayout ? window.__mineralGetLayout() : null",
            received
        )

    def reset_layout():
        if save_state["pending"]:
            return
        view.page().runJavaScript(
            "if(window.__mineralResetLayout){window.__mineralResetLayout();}"
        )

    save_button.clicked.connect(save_layout)
    reset_button.clicked.connect(reset_layout)
    close_button.clicked.connect(dialog.accept)
    dialog.exec()


def print_html_to_printer(parent, html, asset_path, printer=None):
    """Print the exact Chromium-rendered HTML used by the drag-and-drop editor."""
    if QWebEngineView is None:
        raise RuntimeError("برای چاپ با چیدمان آزاد، نصب PyQt6-WebEngine الزامی است.")

    if printer is None:
        # Let Qt/Windows resolve the current default printer. Do not inspect,
        # classify, or hard-code a physical/virtual printer model.
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.NativeFormat)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setPageOrientation(QPageLayout.Orientation.Portrait)
        printer.setFullPage(True)
        printer.setPageMargins(QMarginsF(0.0, 0.0, 0.0, 0.0), QPageLayout.Unit.Millimeter)

    # Explicitly ask Windows/Qt to select the destination printer and confirm
    # the print job instead of silently relying on an unset default device.
    print_dialog = QPrintDialog(printer, parent)
    if print_dialog.exec() != QDialog.DialogCode.Accepted:
        return False

    view = QWebEngineView(parent)
    view.resize(1000, 1400)
    base_url = QUrl.fromLocalFile(os.path.dirname(os.path.abspath(asset_path)) + os.sep)
    print_html = inject_layout_runtime(html, editable=False)
    loop = QEventLoop()
    load_state = {"ok": False}

    def loaded(ok):
        load_state["ok"] = bool(ok)
        loop.quit()

    view.loadFinished.connect(loaded)
    view.setHtml(print_html, base_url)
    QTimer.singleShot(90000, loop.quit)
    loop.exec()
    if not load_state["ok"]:
        view.close()
        view.deleteLater()
        raise RuntimeError("بارگذاری قالب چاپ در موتور نمایشگر ناموفق بود.")

    print_state = {"done": False, "ok": False}
    print_loop = QEventLoop()

    def printed(ok):
        print_state["done"] = True
        print_state["ok"] = bool(ok)
        print_loop.quit()

    view.printFinished.connect(printed)
    view.print(printer)
    QTimer.singleShot(90000, print_loop.quit)
    print_loop.exec()
    view.close()
    view.deleteLater()

    if not print_state["done"] or not print_state["ok"]:
        raise RuntimeError("ارسال بارنامه به چاپگر ناموفق بود.")
    return True



def run_webengine_smoke_test():
    """Exercise Chromium rendering and PDF printing in the packaged application."""
    if QWebEngineView is None:
        raise RuntimeError("Qt WebEngine is unavailable in this package.")

    app = QApplication.instance()
    if app is None:
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
        app = QApplication(["BaskolZarin", "--webengine-smoke-test"])

    # The smoke-test entry point bypasses normal startup; initialize settings
    # because the production print path reads the saved editor layout.
    init_settings()

    fd, pdf_path = tempfile.mkstemp(prefix="mineral-webengine-", suffix=".pdf")
    os.close(fd)
    os.unlink(pdf_path)

    view = QWebEngineView()
    view.resize(900, 650)
    view.setZoomFactor(1.0)
    view.show()

    try:
        load_loop = QEventLoop()
        load_state = {"ok": False}

        def loaded(ok):
            load_state["ok"] = bool(ok)
            load_loop.quit()

        view.loadFinished.connect(loaded)
        view.setHtml(
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<style>body{font-family:Arial;padding:24px}h1{color:#174a72}</style>"
            "</head><body><h1>Mineral WebEngine OK</h1>"
            "<p>PDF print pipeline verification.</p></body></html>"
        )
        QTimer.singleShot(30000, load_loop.quit)
        load_loop.exec()
        if not load_state["ok"]:
            raise RuntimeError("Qt WebEngine failed to load the smoke-test HTML.")

        js_loop = QEventLoop()
        js_state = {"value": None}

        def javascript_finished(value):
            js_state["value"] = value
            js_loop.quit()

        view.page().runJavaScript("document.body.innerText", javascript_finished)
        QTimer.singleShot(15000, js_loop.quit)
        js_loop.exec()
        if "Mineral WebEngine OK" not in str(js_state["value"] or ""):
            raise RuntimeError("Qt WebEngine JavaScript/DOM smoke test failed.")

        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(pdf_path)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setPageOrientation(QPageLayout.Orientation.Portrait)

        print_loop = QEventLoop()
        print_state = {"done": False, "ok": False}

        def printed(ok):
            print_state["done"] = True
            print_state["ok"] = bool(ok)
            print_loop.quit()

        view.printFinished.connect(printed)
        view.print(printer)
        QTimer.singleShot(45000, print_loop.quit)
        print_loop.exec()
        if not print_state["done"] or not print_state["ok"]:
            raise RuntimeError("Qt WebEngine failed to print the smoke-test PDF.")

        if not os.path.isfile(pdf_path) or os.path.getsize(pdf_path) < 1000:
            raise RuntimeError("Qt WebEngine produced an empty or missing PDF.")
        with open(pdf_path, "rb") as pdf_file:
            pdf_data = pdf_file.read()
        if not pdf_data.startswith(b"%PDF-") or b"%%EOF" not in pdf_data[-2048:]:
            raise RuntimeError("The generated smoke-test file is not a valid PDF.")

        # GitHub-hosted Windows runners do not provide a dependable physical
        # printer. Verify the native Windows printer mode here; actual printing
        # remains in print_html_to_printer() and resolves the user's default
        # printer without selecting a model or name.
        native_printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        native_printer.setOutputFormat(QPrinter.OutputFormat.NativeFormat)
        if native_printer.outputFormat() != QPrinter.OutputFormat.NativeFormat:
            raise RuntimeError("Qt did not select the native default-printer output format.")

        print("WEBENGINE_SMOKE_TEST_OK")
        return True
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()
        if os.path.exists(pdf_path):
            os.remove(pdf_path)
