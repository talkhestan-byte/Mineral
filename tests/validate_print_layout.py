import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPainter, QFont, QTextDocument, QTextCursor
from PyQt5.QtWidgets import QApplication
from modules.print_alignment import prepare_ticket_alignment_overlays, draw_ticket_alignment_overlays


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
        "case_number": "1405-123",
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
            "freight_amount": 0,
            "total_amount": 44056000
        }
    }

    render = app_module.MineralScaleWindow.render_preview_layout
    for include_prices in (True, False):
        print("Calling render_preview_layout include_prices={}".format(include_prices), flush=True)
        html = render(None, sample_case, include_prices=include_prices)
        print("HTML rendered include_prices={}".format(include_prices), flush=True)

        if html.count('<div class="ticket">') != 3:
            fail("{}: expected exactly three rendered ticket copies".format(target))
        if html.count('class="address-line"') != 3:
            fail("{}: address row is not present in all three copies".format(target))
        if 'class="address-rule"' in html:
            fail("{}: obsolete background-only address rule still exists".format(target))
        if html.count(".signature td{border-top:1px solid #222;") != 1:
            fail("{}: signature table does not define the continuous top rule".format(target))

        image_tags = re.findall(r"<img\b[^>]*>", html, flags=re.IGNORECASE)
        if len(image_tags) != 3:
            fail("{}: expected exactly three logo images".format(target))
        for index, tag in enumerate(image_tags, start=1):
            if tag.count('width="57"') != 1 or tag.count('height="57"') != 1:
                fail("{}: logo {} does not have one deterministic 57x57 size: {}".format(target, index, tag))
            if 'width="95"' in tag or 'height="95"' in tag:
                fail("{}: original 95px logo dimensions survived in the generated image tag".format(target))
            if "width:15mm" not in tag or "height:15mm" not in tag:
                fail("{}: logo {} does not carry the 15mm display size".format(target, index))

        document = QTextDocument()
        document.setDefaultFont(QFont("Tahoma", 9))
        document.setDocumentMargin(0)
        document.setHtml(html)
        print("QTextDocument parsed HTML", flush=True)
        document.setTextWidth(800)
        alignment_overlays = prepare_ticket_alignment_overlays(document)
        if len(alignment_overlays) != 6:
            fail('{}: expected six native title/address overlays'.format(target))
        size = document.documentLayout().documentSize()
        if size.width() <= 0 or size.height() <= 0 or size.height() > 1200:
            fail("{}: rendered document has invalid dimensions {}".format(target, size))

        image = QImage(800, 1200, QImage.Format_ARGB32_Premultiplied)
        image.setDotsPerMeterX(3780)
        image.setDotsPerMeterY(3780)
        image.fill(Qt.white)
        painter = QPainter(image)
        document.drawContents(painter)
        draw_ticket_alignment_overlays(painter, alignment_overlays, 800)
        painter.end()
        print("QTextDocument painted into QImage", flush=True)

        signature_positions = []
        search = QTextCursor(document)
        search.movePosition(QTextCursor.Start)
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
            for y in range(max(0, position - 12), min(image.height(), position + 3)):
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

    # Pixel-level proof: render each overlay separately so adjacent paragraph
    # glyphs cannot contaminate the measured title/address bounding boxes.
    probe = QTextDocument()
    probe.setDefaultFont(QFont("Tahoma", 9))
    probe.setDocumentMargin(0)
    probe.setHtml(
        '<html><body><p style="font-size:9pt">شرکت تعاونی معدنی زرین ماسه</p>'
        '<p style="font-size:7.2pt">نشانی:&#x200f; کیلومتر ۵۱ جاده همدان رزن</p></body></html>'
    )
    probe.setTextWidth(800)
    probe_overlays = prepare_ticket_alignment_overlays(probe, expected_copies=1)

    def rendered_dark_x(overlay):
        test_image = QImage(800, 100, QImage.Format_ARGB32_Premultiplied)
        test_image.fill(Qt.white)
        test_painter = QPainter(test_image)
        draw_ticket_alignment_overlays(test_painter, [overlay], 800)
        test_painter.end()
        xs = []
        for y in range(test_image.height()):
            for x in range(test_image.width()):
                pixel = test_image.pixelColor(x, y)
                if pixel.red() < 100 and pixel.green() < 100 and pixel.blue() < 100:
                    xs.append(x)
        return xs

    title_x = rendered_dark_x(probe_overlays[0])
    address_x = rendered_dark_x(probe_overlays[1])
    if not title_x or abs((min(title_x) + max(title_x)) / 2.0 - 400) > 3:
        fail("{}: pixel test shows company title is not centered on page; bounds={}".format(
            target, (min(title_x), max(title_x)) if title_x else None
        ))
    expected_right = int(round(800 * 199.0 / 210.0))
    if not address_x or abs(max(address_x) - expected_right) > 3:
        fail("{}: pixel test shows address is not right-aligned; bounds={}".format(
            target, (min(address_x), max(address_x)) if address_x else None
        ))
    print("{} Qt print-layout rendering checks passed".format(target))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        fail("Usage: validate_print_layout.py scale|server")
    try:
        print("Starting Qt print-layout validation for target={!r}".format(sys.argv[1]), flush=True)
        validate(sys.argv[1].strip().lower())
    except BaseException as exc:
        import traceback
        print("Qt print-layout validation failed: {}: {}".format(type(exc).__name__, exc), flush=True)
        traceback.print_exc()
        raise
