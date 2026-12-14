# -*- coding: utf-8 -*-
"""Drag-and-drop editor and Chromium print renderer for the three-copy ticket."""
import json
import logging
import os
import tempfile

from PyQt5.QtCore import Qt, QRect, QEventLoop, QTimer, QUrl
from PyQt5.QtGui import QImage, QPainter
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QMessageBox
)
from PyQt5.QtPrintSupport import QPrinter, QPrinterInfo

# Qt WebEngine must be imported before QApplication is constructed. Importing it
# lazily from a button callback can crash the Windows process (native access violation).
try:
    from PyQt5.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None

from modules.settings import get_setting, set_setting

LAYOUT_SETTING_KEY = "print_layout_positions_v1"

def _require_ascii_webengine_path(asset_path):
    """Qt 5 WebEngine on Windows cannot reliably resolve bundled files under non-ASCII paths."""
    path = os.path.abspath(asset_path)
    if not path.isascii():
        raise RuntimeError(
            "برای اجرای ویرایشگر و چاپ Chromium، مسیر پوشهٔ برنامه باید فقط حروف انگلیسی داشته باشد. "
            "نام پوشهٔ «باسکول» را به نامی مانند «Baskol» تغییر بده و برنامه را دوباره اجرا کن."
        )


def _attach_webengine_diagnostics(view, context):
    """Record Chromium renderer failures before they become opaque UI exits."""
    try:
        view.renderProcessTerminated.connect(
            lambda status, exit_code: logging.error(
                "%s: Chromium renderer terminated (status=%s, exit_code=%s)",
                context, status, exit_code
            )
        )
    except (AttributeError, TypeError):
        logging.exception("%s: could not connect renderer diagnostics", context)


_LAYOUT_RUNTIME = r"""
(function () {
  const saved = window.__MINERAL_LAYOUT__ || {};
  const editable = !!window.__MINERAL_EDIT_MODE__;
  const selectors = [
    [".header-logo img", "logo"],
    [".company-name", "company-title"],
    [".standard-inquiry", "standard-inquiry"],
    [".header-meta .meta-line", "header-meta"],
    [".info .ml-info-line", "customer-info"],
    [".goods th", "goods-heading"],
    [".goods td", "goods-value"],
    [".financial td", "financial-cell"],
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
  }
  applySavedPositions();
  const freeMoveStyle = document.createElement("style");
  freeMoveStyle.textContent = ".ticket{overflow:visible!important}";
  document.head.appendChild(freeMoveStyle);

  if (editable) {
    const style = document.createElement("style");
    style.textContent =
      "body{background:#d9dde2!important;padding:12px!important}" +
      ".sheet{margin:0 auto 16px!important;box-shadow:0 2px 12px #555!important}" +
      "[data-layout-id]{cursor:move!important;touch-action:none!important}" +
      "[data-layout-id]:hover{outline:1px dashed #1769aa!important;outline-offset:1px!important}" +
      "[data-layout-id].ml-selected{outline:2px solid #e07a18!important;outline-offset:1px!important}" +
      "body.ml-dragging{cursor:grabbing!important;user-select:none!important}";
    document.head.appendChild(style);

    let active = null;
    let startX = 0;
    let startY = 0;
    let originX = 0;
    let originY = 0;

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
      const node = event.target.closest("[data-layout-id]");
      if (!node || event.button !== 0) return;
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
      if (!active) return;
      const id = active.getAttribute("data-layout-id");
      setPoint(id, originX + event.clientX - startX, originY + event.clientY - startY);
    }, true);

    function finishDrag() {
      if (!active) return;
      document.body.classList.remove("ml-dragging");
      active = null;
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


def _layout_json():
    raw = get_setting(LAYOUT_SETTING_KEY, "{}") or "{}"
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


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
    _require_ascii_webengine_path(asset_path)
    if QWebEngineView is None:
        raise RuntimeError("ماژول نمایشگر ویرایش چیدمان نصب نیست. بسته PyQtWebEngine باید همراه برنامه نصب شود.")

    dialog = QDialog(parent)
    dialog.setWindowTitle("ویرایش آزاد چیدمان بارنامه")
    dialog.resize(1280, 920)
    outer = QVBoxLayout(dialog)
    toolbar = QHBoxLayout()
    hint = QLabel(
        "برای جابه‌جایی هر بخش، روی آن کلیک کن و با ماوس بکش. "
        "جایگاه هر بخش در هر سه نسخه یکسان تغییر می‌کند."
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

    logging.info("Print editor: creating QWebEngineView")
    view = QWebEngineView(dialog)
    _attach_webengine_diagnostics(view, "Print editor")
    view.loadStarted.connect(lambda: logging.info("Print editor: Chromium load started"))
    view.loadFinished.connect(lambda ok: logging.info("Print editor: Chromium load finished ok=%s", ok))
    view.setZoomFactor(1.0)
    outer.addWidget(view, 1)

    base_url = QUrl.fromLocalFile(os.path.dirname(os.path.abspath(asset_path)) + os.sep)
    editable_html = inject_layout_runtime(html, editable=True)
    logging.info("Print editor: loading editable HTML")
    view.setHtml(editable_html, base_url)

    def save_layout():
        def received(value):
            try:
                parsed = json.loads(value or "{}")
                if not isinstance(parsed, dict):
                    raise ValueError("ساختار چیدمان معتبر نیست.")
                set_setting(
                    LAYOUT_SETTING_KEY,
                    json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
                )
                QMessageBox.information(dialog, "ذخیره چیدمان", "چیدمان جدید ذخیره شد و در چاپ‌های بعدی اعمال می‌شود.")
            except (TypeError, ValueError) as exc:
                QMessageBox.critical(dialog, "خطا", "ذخیره چیدمان انجام نشد: {}".format(exc))
        view.page().runJavaScript(
            "window.__mineralGetLayout ? window.__mineralGetLayout() : '{}'",
            received
        )

    def reset_layout():
        view.page().runJavaScript(
            "if(window.__mineralResetLayout){window.__mineralResetLayout();}"
        )

    save_button.clicked.connect(save_layout)
    reset_button.clicked.connect(reset_layout)
    close_button.clicked.connect(dialog.accept)
    dialog.exec_()


def print_html_to_printer(parent, html, asset_path, printer=None):
    """Render HTML to PDF with Chromium, then raster-print through Qt's stable QPrinter API."""
    if QWebEngineView is None:
        raise RuntimeError("برای چاپ با چیدمان آزاد، نصب PyQtWebEngine الزامی است.")

    _require_ascii_webengine_path(asset_path)

    if printer is None:
        printer_info = QPrinterInfo.defaultPrinter()
        if printer_info.isNull() or not printer_info.printerName().strip():
            raise RuntimeError("چاپگر پیش‌فرض ویندوز پیدا نشد.")
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPrinterName(printer_info.printerName())
        printer.setOutputFormat(QPrinter.NativeFormat)
        printer.setPageSize(QPrinter.A4)
        printer.setOrientation(QPrinter.Portrait)
        printer.setFullPage(True)
        printer.setPageMargins(0, 0, 0, 0, QPrinter.Millimeter)

    fd, pdf_path = tempfile.mkstemp(prefix="mineral-ticket-", suffix=".pdf")
    os.close(fd)

    view = None
    try:
        logging.info("Chromium print: creating QWebEngineView for PDF generation")
        view = QWebEngineView(parent)
        _attach_webengine_diagnostics(view, "Chromium PDF generation")
        view.resize(1000, 1400)
        base_url = QUrl.fromLocalFile(os.path.dirname(os.path.abspath(asset_path)) + os.sep)
        print_html = inject_layout_runtime(html, editable=False)

        load_loop = QEventLoop()
        load_state = {"ok": False}

        def loaded(ok):
            load_state["ok"] = bool(ok)
            logging.info("Chromium print: HTML load finished ok=%s", bool(ok))
            load_loop.quit()

        view.loadFinished.connect(loaded)
        logging.info("Chromium print: loading HTML")
        view.setHtml(print_html, base_url)
        load_timeout = QTimer()
        load_timeout.setSingleShot(True)
        load_timeout.timeout.connect(load_loop.quit)
        load_timeout.start(90000)
        load_loop.exec_()
        load_timeout.stop()

        if not load_state["ok"]:
            raise RuntimeError("بارگذاری قالب چاپ در موتور نمایشگر ناموفق بود.")

        pdf_loop = QEventLoop()
        pdf_state = {"done": False, "ok": False}

        def pdf_finished(file_path, ok):
            pdf_state["done"] = True
            pdf_state["ok"] = bool(ok)
            logging.info(
                "Chromium print: PDF generation finished ok=%s path=%s",
                bool(ok), file_path
            )
            pdf_loop.quit()

        view.page().pdfPrintingFinished.connect(pdf_finished)
        logging.info("Chromium print: invoking QWebEnginePage.printToPdf")
        view.page().printToPdf(pdf_path)
        pdf_timeout = QTimer()
        pdf_timeout.setSingleShot(True)
        pdf_timeout.timeout.connect(pdf_loop.quit)
        pdf_timeout.start(90000)
        pdf_loop.exec_()
        pdf_timeout.stop()

        if not pdf_state["done"] or not pdf_state["ok"] or not os.path.isfile(pdf_path):
            raise RuntimeError("تولید PDF بارنامه توسط Chromium ناموفق بود.")

    finally:
        if view is not None:
            view.close()
            view.deleteLater()

    # QWebEnginePage.print(QPrinter, ...) crashes natively in frozen Windows builds.
    # PDFium rasterizes the Chromium PDF, and QPainter sends those pages to QPrinter.
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError("ماژول چاپ PDF همراه برنامه نصب نشده است (pypdfium2).") from exc

    document = None
    painter = QPainter()
    try:
        document = pdfium.PdfDocument(pdf_path)
        page_count = len(document)
        if page_count < 1:
            raise RuntimeError("فایل PDF تولیدشده هیچ صفحه‌ای ندارد.")

        if not painter.begin(printer):
            raise RuntimeError("شروع عملیات چاپ روی چاپگر ناموفق بود.")

        logging.info("Qt print: rasterizing %s PDF page(s) at 300 DPI", page_count)
        target_rect = printer.pageRect(QPrinter.DevicePixel)
        if target_rect.isEmpty():
            raise RuntimeError("محدودهٔ قابل چاپ روی چاپگر معتبر نیست.")

        for page_index in range(page_count):
            if page_index > 0 and not printer.newPage():
                raise RuntimeError("ایجاد صفحهٔ جدید روی چاپگر ناموفق بود.")

            pdf_page = document[page_index]
            bitmap = None
            try:
                bitmap = pdf_page.render(
                    scale=(300.0 / 72.0),
                    rev_byteorder=True,
                    fill_color=(255, 255, 255, 255),
                    optimize_mode="print",
                )
                pixels = bytes(bitmap.buffer)
                image = QImage(
                    pixels,
                    bitmap.width,
                    bitmap.height,
                    bitmap.stride,
                    QImage.Format_RGB888,
                ).copy()
                if image.isNull():
                    raise RuntimeError("تبدیل صفحهٔ PDF به تصویر چاپ ناموفق بود.")

                scaled_size = image.size()
                # QPrinter.pageRect(DevicePixel) may return QRectF in PyQt5, while
                # QSize.scale() only accepts QSize. Convert explicitly before scaling.
                target_size = target_rect.size()
                if hasattr(target_size, "toSize"):
                    target_size = target_size.toSize()
                scaled_size.scale(target_size, Qt.KeepAspectRatio)
                x = target_rect.x() + (target_rect.width() - scaled_size.width()) // 2
                y = target_rect.y() + (target_rect.height() - scaled_size.height()) // 2
                painter.drawImage(
                    QRect(x, y, scaled_size.width(), scaled_size.height()),
                    image,
                )
                logging.info(
                    "Qt print: rendered page %s/%s (%sx%s)",
                    page_index + 1, page_count, bitmap.width, bitmap.height
                )
            finally:
                if bitmap is not None:
                    bitmap.close()
                pdf_page.close()

    finally:
        if painter.isActive():
            painter.end()
        if document is not None:
            document.close()
        try:
            os.remove(pdf_path)
        except OSError:
            logging.exception("Could not remove temporary Chromium PDF")

    logging.info("Chromium PDF raster output successfully submitted to QPrinter")
    return True



def run_webengine_smoke_test():
    """Exercise Chromium page loading and the same QPrinter path in a frozen build."""
    from PyQt5.QtCore import QEventLoop, QTimer
    from PyQt5.QtPrintSupport import QPrinter
    from PyQt5.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        raise RuntimeError("QApplication must exist before the WebEngine smoke test.")

    html = """<!doctype html>
    <html><head><meta charset="utf-8"><style>
    @page { size: A4; margin: 15mm; }
    body { font-family: Tahoma, sans-serif; font-size: 16pt; }
    .ticket { border: 1px solid #222; padding: 18px; margin-bottom: 12px; }
    </style></head><body>
    <div class="ticket">MINERAL-WEBENGINE-SMOKE-TEST-1</div>
    <div class="ticket">MINERAL-WEBENGINE-SMOKE-TEST-2</div>
    <div class="ticket">MINERAL-WEBENGINE-SMOKE-TEST-3</div>
    </body></html>"""

    logging.info("WebEngine smoke: creating visible editor view")
    editor_view = QWebEngineView()
    _attach_webengine_diagnostics(editor_view, "WebEngine smoke editor")
    editor_view.resize(900, 700)
    editor_view.show()

    load_loop = QEventLoop()
    load_state = {"finished": False, "ok": False}

    def editor_loaded(ok):
        load_state["finished"] = True
        load_state["ok"] = bool(ok)
        logging.info("WebEngine smoke: editor load finished ok=%s", ok)
        load_loop.quit()

    editor_view.loadFinished.connect(editor_loaded)
    editor_view.setHtml(html, QUrl.fromLocalFile(os.path.dirname(os.path.abspath(__file__)) + os.sep))
    load_timeout = QTimer()
    load_timeout.setSingleShot(True)
    load_timeout.timeout.connect(load_loop.quit)
    load_timeout.start(45000)
    load_loop.exec_()
    load_timeout.stop()

    if not load_state["finished"] or not load_state["ok"]:
        editor_view.close()
        editor_view.deleteLater()
        app.processEvents()
        raise RuntimeError("Chromium editor view did not finish loading successfully.")

    js_loop = QEventLoop()
    js_state = {"text": ""}

    def javascript_done(value):
        js_state["text"] = str(value or "")
        js_loop.quit()

    editor_view.page().runJavaScript("document.body.innerText", javascript_done)
    js_timeout = QTimer()
    js_timeout.setSingleShot(True)
    js_timeout.timeout.connect(js_loop.quit)
    js_timeout.start(15000)
    js_loop.exec_()
    js_timeout.stop()

    editor_view.close()
    editor_view.deleteLater()
    app.processEvents()

    if "MINERAL-WEBENGINE-SMOKE-TEST-3" not in js_state["text"]:
        raise RuntimeError("Chromium JavaScript did not return the expected page contents.")

    fd, pdf_path = tempfile.mkstemp(prefix="mineral-webengine-", suffix=".pdf")
    os.close(fd)
    try:
        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(pdf_path)
        printer.setPageSize(QPrinter.A4)
        printer.setFullPage(True)
        logging.info("WebEngine smoke: testing Chromium-to-QPrinter PDF output")
        print_html_to_printer(None, html, os.path.abspath(__file__), printer=printer)
        with open(pdf_path, "rb") as pdf_file:
            header = pdf_file.read(5)
        if header != b"%PDF-":
            raise RuntimeError("Chromium print callback completed but the PDF output is invalid.")
        logging.info("WebEngine smoke: PDF print output validated (%s)", pdf_path)
    finally:
        try:
            os.remove(pdf_path)
        except OSError:
            pass

    return True
