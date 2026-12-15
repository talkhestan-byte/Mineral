import os
import re
import sys
import sqlite3
import html as html_lib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QFont, QTextDocument, QTextCursor, QTextCharFormat
from PyQt6.QtWidgets import QApplication
from modules.print_alignment import prepare_ticket_document_alignment
from modules.print_layout_editor import inject_layout_runtime
from client.database import generate_case_number


def fail(message):
    raise AssertionError(message)


def validate(target):
    app = QApplication.instance()
    if app is None:
        app = QApplication(["print-layout-validation"])
    print("Qt application initialized", flush=True)
    if target == "scale":
        import main as app_module
        print("Scale application module imported", flush=True)
    elif target == "server":
        import server_ui as app_module
        print("Server application module imported", flush=True)
    else:
        fail("Target must be scale or server")

    import faulthandler
    faulthandler.enable(sys.stderr, all_threads=True)
    print("Beginning app settings initialization", flush=True)
    app_module.init_settings()
    print("App settings initialization finished", flush=True)
    app_module.init_settings = lambda: None

    sample_case = {
        "case_number": "777",
        "case_date": "2026-12-13T08:35:20",
        "created_at": "2026-12-13T08:35:20",
        "customer": {"name": "مشتری آزمایشی", "destination": "مقصد آزمایشی"},
        "driver": {"name": "راننده آزمایشی", "phone": "09121234567"},
        "vehicle": {"plate": "18 34 پ 543"},
        "product": {
            "name": "شن کوهی بادامی",
            "technical_details": "مدول نرمی: ۲٫۵\nدرصد رطوبت: ۳"
        },
        "weighing": {
            "gross_weight_kg": 48500,
            "tare_weight_kg": 15200,
            "net_weight_kg": 33300
        },
        "sale": {
            "sale_type": "cash",
            "unit_price": 1200000,
            "amount_without_vat": 39960000,
            "vat_amount": 3996000,
            "weighing_fee": 100000,
            "freight_amount": 250000,
            "total_amount": 44306000
        }
    }

    render = app_module.MineralScaleWindow.render_preview_layout
    for include_prices in (True, False):
        print("Calling render_preview_layout include_prices={}".format(include_prices), flush=True)
        html = render(None, sample_case, include_prices=include_prices)
        print("HTML rendered include_prices={}".format(include_prices), flush=True)

        if target == "scale":
            if "مدول نرمی مبنا:" not in html or "درصد رطوبت موجود:" not in html:
                fail("scale: technical specifications must use the canonical labels and colon placement")
            if ('&nbsp;' * 12) not in html:
                fail("scale: technical specifications must have a clear fixed-width visual gap")
        # The WYSIWYG editor and the print renderer must share the same persisted offsets.
        saved_positions = {"technical-line:0": {"x": 120.5, "y": -33}}
        editable_html = inject_layout_runtime(html, editable=True, layout=saved_positions)
        printable_html = inject_layout_runtime(html, editable=False, layout=saved_positions)
        if '"technical-line:0":{"x":120.5,"y":-33}' not in editable_html:
            fail("{}: saved drag offsets were not embedded in the editor preview".format(target))
        if "window.__mineralGetLayout" not in editable_html or "window.__mineralResetLayout" not in editable_html:
            fail("{}: drag editor save/reset controls are missing".format(target))
        if '[".spec-line", "technical-line"]' not in editable_html:
            fail("{}: technical specification lines are not individually selectable".format(target))
        for fixed_selector in (
            '[".info .ml-info-line", "customer-info"]',
            '[".goods th", "goods-heading"]',
            '[".goods td", "goods-value"]',
            '[".financial td", "financial-cell"]'
        ):
            if fixed_selector in editable_html:
                fail("{}: fixed PDF table cells must not be draggable: {}".format(target, fixed_selector))
        if "window.__MINERAL_EDIT_MODE__=false" not in printable_html:
            fail("{}: print renderer was not switched to non-edit mode".format(target))
        editable_guard = printable_html.find("if (editable) {")
        overflow_style = printable_html.find('freeMoveStyle.textContent = ".ticket{overflow:visible!important}";')
        if editable_guard < 0 or overflow_style < editable_guard:
            fail("{}: overflow-visible styling must be guarded by editor mode only".format(target))

        ticket_count = html.count('<div class="ticket">')
        print("PRINT_DIAG ticket_count={}".format(ticket_count), flush=True)
        if ticket_count != 3:
            fail("{}: expected exactly three rendered ticket copies; found {}".format(target, ticket_count))
        printed_case_numbers = re.findall(
            r"شماره بارنامه:.*?<b>(.*?)</b>",
            html,
            flags=re.DOTALL
        )
        digit_translation = str.maketrans(
            "0123456789٠١٢٣٤٥٦٧٨٩",
            "۰۱۲۳۴۵۶۷۸۹۰۱۲۳۴۵۶۷۸۹"
        )
        normalized_case_numbers = [
            html_lib.unescape(value).strip().translate(digit_translation)
            for value in printed_case_numbers
        ]
        print("PRINT_DIAG case_matches={} normalized_ascii={}".format(
            len(printed_case_numbers), ascii(normalized_case_numbers)
        ), flush=True)
        if normalized_case_numbers != ["۷۷۷", "۷۷۷", "۷۷۷"]:
            fail("{}: the actual case number must appear identically on all three copies; found {}".format(
                target, ascii(normalized_case_numbers)
            ))
        if html.count("شن کوهی بادامی") != 3:
            fail("{}: the selected material must appear identically on all three copies".format(target))
        if "@@" in html:
            fail("{}: an unresolved print placeholder remains".format(target))
        if include_prices:
            for printed_value, label in (
                ("۱٬۲۰۰٬۰۰۰", "unit price"),
                ("۳۹٬۹۶۰٬۰۰۰", "goods amount"),
                ("۳٬۹۹۶٬۰۰۰", "VAT"),
                ("۱۰۰٬۰۰۰", "weighing fee"),
                ("۲۵۰٬۰۰۰", "freight"),
                ("۴۴٬۳۰۶٬۰۰۰", "total")
            ):
                if html.count(printed_value) != 3:
                    fail("{}: {} must be identical on all three priced copies; found {}".format(
                        target, label, html.count(printed_value)
                    ))
        else:
            if "۱٬۲۰۰٬۰۰۰" in html or "۳۹٬۹۶۰٬۰۰۰" in html or "۲۵۰٬۰۰۰" in html:
                fail("{}: price values must be omitted from all three no-price copies".format(target))
        if html.count('class="address-line"') != 3:
            fail("{}: address row is not present in all three copies".format(target))
        if 'class="address-rule"' in html:
            fail("{}: obsolete background-only address rule still exists".format(target))
        if html.count('class="signature-rule"') != 3:
            fail("{}: expected one full-width separator above each signature row".format(target))
        if ".signature-rule{width:100%;height:0;border:0;border-top:1px solid #222;" not in html:
            fail("{}: signature separator must be a full-width horizontal rule".format(target))

        image_tags = re.findall(r"<img\b[^>]*>", html, flags=re.IGNORECASE)
        if len(image_tags) != 3:
            fail("{}: expected exactly three logo images".format(target))
        for index, tag in enumerate(image_tags, start=1):
            if tag.count('width="68"') != 1 or tag.count('height="68"') != 1:
                fail("{}: logo {} does not have one deterministic 68x68 size: {}".format(target, index, tag))
            if 'width="95"' in tag or 'height="95"' in tag:
                fail("{}: original 95px logo dimensions survived in the generated image tag".format(target))
            if "width:18mm" not in tag or "height:18mm" not in tag:
                fail("{}: logo {} does not carry the 18mm display size".format(target, index))

        document = QTextDocument()
        document.setDefaultFont(QFont("Tahoma", 9))
        document.setDocumentMargin(0)
        document.setHtml(html)
        print("QTextDocument parsed HTML", flush=True)
        document.setTextWidth(210.0 * 3.78)
        prepare_ticket_document_alignment(document)
        if html.count('width="31.425%"') != 6 or html.count('width="37.15%"') != 3:
            fail("{}: explicit header column widths are not present in all three copies".format(target))
        if ".header-logo{width:31.425%;" not in html or ".header-meta{width:31.425%;" not in html:
            fail("{}: symmetric header column widths are missing".format(target))
        if ".header{width:100%;height:auto;" not in html or ".header tr{height:25mm}" not in html:
            fail("{}: the ticket header must have a dedicated resizable 25mm row".format(target))
        if ".standard-inquiry{position:static;" not in html:
            fail("{}: the standard-license inquiry text must remain in normal header flow".format(target))
        if html.count("تلفن شرکت:") != 3 or html.count("جهت استعلام اعتبار پروانه استاندارد") != 3:
            fail("{}: company phone and standard-license inquiry must be visible on all three copies".format(target))
        if 'const headerRow = !!node.closest("table.header");' not in editable_html:
            fail("{}: header row resizing must preserve header text visibility".format(target))
        if "left:-6.7925mm" in html:
            fail("{}: obsolete manual title offset is still present".format(target))
        size = document.documentLayout().documentSize()
        if size.width() <= 0 or size.height() <= 0 or size.height() > 1200:
            fail("{}: rendered document has invalid dimensions {}".format(target, size))

        image = QImage(800, 1200, QImage.Format.Format_ARGB32_Premultiplied)
        image.setDotsPerMeterX(3780)
        image.setDotsPerMeterY(3780)
        image.fill(Qt.GlobalColor.white)
        painter = QPainter(image)
        document.drawContents(painter)
        painter.end()
        print("QTextDocument painted into QImage", flush=True)

        signature_positions = []
        search = QTextCursor(document)
        search.movePosition(QTextCursor.MoveOperation.Start)
        while True:
            found = document.find("امضا خریدار", search)
            if found.isNull():
                break
            block_rect = document.documentLayout().blockBoundingRect(found.block())
            signature_positions.append(int(round(block_rect.top())))
            search.setPosition(found.selectionEnd())

        if len(signature_positions) != 3:
            fail("{}: expected three signature labels, found {}".format(target, len(signature_positions)))

        coverages = []
        for position in signature_positions:
            best = 0
            for y in range(max(0, position - 30), min(image.height(), position + 5)):
                dark_pixels = 0
                for x in range(10, 790):
                    pixel = image.pixelColor(x, y)
                    if pixel.red() < 150 and pixel.green() < 150 and pixel.blue() < 150:
                        dark_pixels += 1
                best = max(best, dark_pixels)
            coverage = best / 780.0
            coverages.append(round(coverage, 3))
            if coverage < 0.70:
                fail("{}: full-width separator not visible above a signature (coverage={:.3f}, y={})".format(target, coverage, position))

        print("{} include_prices={}: document={:.1f}x{:.1f}px; separator coverages={}".format(
            target, include_prices, size.width(), size.height(), coverages
        ))

    # Verify the actual rendered HTML layout using QTextLayout cursor geometry.
    # This avoids pixel-color masking and measures the real shaped RTL text runs.
    def rendered_text_bounds(markup, target_text):
        markup = re.sub(r"<img\b[^>]*>", "", markup, flags=re.IGNORECASE)
        probe = QTextDocument()
        probe.setDefaultFont(QFont("Tahoma", 9))
        probe.setDocumentMargin(0)
        probe.setHtml(markup)
        probe.setTextWidth(210.0 * 3.78)
        prepare_ticket_document_alignment(probe)
        probe.documentLayout().documentSize()

        search = QTextCursor(probe)
        search.movePosition(QTextCursor.MoveOperation.Start)
        bounds = []
        while True:
            found = probe.find(target_text, search)
            if found.isNull():
                break
            block = found.block()
            layout = block.layout()
            if layout.lineCount() != 1:
                fail("{}: target text {!r} did not render on exactly one line".format(
                    target, target_text.encode("unicode_escape").decode("ascii")
                ))
            line = layout.lineAt(0)
            start_in_block = found.selectionStart() - block.position()
            end_in_block = found.selectionEnd() - block.position()
            start_x = line.cursorToX(start_in_block)
            end_x = line.cursorToX(end_in_block)
            if isinstance(start_x, tuple):
                start_x = start_x[0]
            if isinstance(end_x, tuple):
                end_x = end_x[0]
            block_rect = probe.documentLayout().blockBoundingRect(block)
            line_pos = line.position()
            line_rect = line.rect()
            line_x = line.x()
            absolute_start = block_rect.x() + line_pos.x() + line_x + float(start_x)
            absolute_end = block_rect.x() + line_pos.x() + line_x + float(end_x)
            left = min(absolute_start, absolute_end)
            right = max(absolute_start, absolute_end)
            bounds.append((left, right))
            if len(bounds) == 1:
                block_format = block.blockFormat()
                natural_rect = line.naturalTextRect()
                print(
                    "ALIGN_GEOMETRY block=({:.2f},{:.2f},{:.2f},{:.2f}) "
                    "linePos=({:.2f},{:.2f}) lineX={:.2f} lineRect=({:.2f},{:.2f},{:.2f},{:.2f}) "
                    "natural=({:.2f},{:.2f},{:.2f},{:.2f}) alignment={} direction={} "
                    "cursor=({:.2f},{:.2f})".format(
                        block_rect.x(), block_rect.y(), block_rect.width(), block_rect.height(),
                        line_pos.x(), line_pos.y(), line_x,
                        line_rect.x(), line_rect.y(), line_rect.width(), line_rect.height(),
                        natural_rect.x(), natural_rect.y(), natural_rect.width(), natural_rect.height(),
                        int(block_format.alignment()), block_format.layoutDirection().value,
                        left, right
                    ),
                    flush=True
                )
            search.setPosition(found.selectionEnd())
        if len(bounds) != 3:
            fail("{}: expected three rendered instances of text, found {}".format(target, len(bounds)))
        return min(item[0] for item in bounds), max(item[1] for item in bounds)

    # QImage's 96 dpi scale maps each millimeter to 3.78 device-independent pixels.
    pixels_per_mm = 3.78
    expected_title_center = 105.0 * pixels_per_mm
    expected_address_right = 199.0 * pixels_per_mm

    title_bounds = rendered_text_bounds(html, "شرکت تعاونی معدنی زرین ماسه")
    title_center = (title_bounds[0] + title_bounds[1]) / 2.0
    print(
        "ALIGN_GEOMETRY title=({:.2f},{:.2f}) center={:.2f} expected={:.2f}".format(
            title_bounds[0], title_bounds[1], title_center, expected_title_center
        ),
        flush=True
    )
    address_bounds = rendered_text_bounds(html, "نشانی:\u200f کیلومتر ۵۱ جاده همدان رزن")
    print(
        "ALIGN_GEOMETRY address=({:.2f},{:.2f}) expected_right={:.2f}".format(
            address_bounds[0], address_bounds[1], expected_address_right
        ),
        flush=True
    )
    title_error = abs(title_center - expected_title_center)
    address_error = abs(address_bounds[1] - expected_address_right)
    print(
        "ALIGN_GEOMETRY errors title={:.2f}px address={:.2f}px".format(title_error, address_error),
        flush=True
    )
    if title_error > 3:
        fail("{}: actual rendered title is not centered on A4 page; bounds={}, center={:.2f}, expected={:.2f}".format(
            target, title_bounds, title_center, expected_title_center
        ))
    if address_error > 3:
        fail("{}: actual rendered address is not at the printable sheet right edge; bounds={}, right={:.2f}, expected={:.2f}".format(
            target, address_bounds, address_bounds[1], expected_address_right
        ))
    print("Qt print-layout actual HTML geometry checks passed")

    if target == "scale":
        with open(os.path.join(ROOT, "preview_print_layout.html"), "r", encoding="utf-8") as handle:
            page_css = handle.read()
        if ".page-frame td:nth-child(2){padding-top:10mm}" not in page_css:
            fail("scale: top page inset must be exactly 10mm")
        if ".sheet{width:190mm;height:277mm" not in page_css:
            fail("scale: A4 content area must be exactly 190mm x 277mm")
        if "@page{size:A4 portrait;margin:0}" not in page_css:
            fail("scale: CSS page box must not add margins on top of the explicit 10mm layout")

    print("Beginning continuous case-number sequence validation", flush=True)
    sequence_db = sqlite3.connect(":memory:")
    sequence_db.row_factory = sqlite3.Row
    sequence_db.execute("CREATE TABLE client_settings (setting_key TEXT PRIMARY KEY, setting_value TEXT)")
    sequence_db.execute("CREATE TABLE local_cases (case_number TEXT NOT NULL UNIQUE)")
    sequence_db.execute("INSERT INTO client_settings VALUES ('global_case_sequence', '87654321')")
    sequence_db.execute("INSERT INTO local_cases VALUES ('87654321')")
    first_number = generate_case_number(sequence_db)
    sequence_db.execute("INSERT INTO local_cases VALUES (?)", (first_number,))
    second_number = generate_case_number(sequence_db)
    if (first_number, second_number) != ("1", "2"):
        fail("scale: new bill numbers must restart at 1 after legacy eight-digit numbering and increase continuously; got {!r}, {!r}".format(first_number, second_number))
    sequence_db.close()
    print("CASE_NUMBER_SEQUENCE_OK first=1 second=2", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        fail("Usage: validate_print_layout.py scale|server")
    try:
        target = sys.argv[1].strip().lower()
        print("Starting Qt print-layout validation for target={!r}".format(target), flush=True)
        validate(target)
    except BaseException as exc:
        import traceback
        print("Qt print-layout validation failed: {}: {}".format(
            type(exc).__name__, ascii(str(exc))
        ), flush=True)
        traceback.print_exc()
        raise
