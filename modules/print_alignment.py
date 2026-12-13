# -*- coding: utf-8 -*-
"""Deterministic title/address positioning for native Qt ticket printing."""
from PyQt5.QtCore import Qt, QPointF
from PyQt5.QtGui import QColor, QFont, QTextDocument, QTextOption

COMPANY_TITLE = "شرکت تعاونی معدنی زرین ماسه"
COMPANY_ADDRESS = "نشانی:\u200f کیلومتر ۵۱ جاده همدان رزن"


def _overlay_font(text):
    """Use explicit point-sized fonts independent of HTML/table font resolution."""
    font = QFont("Tahoma")
    font.setPointSizeF(9.0 if text == COMPANY_TITLE else 7.2)
    font.setBold(text == COMPANY_TITLE)
    return font


def _text_document(text, font):
    """Create a small RTL-aware document so Qt shapes Persian glyphs correctly."""
    document = QTextDocument()
    document.setDocumentMargin(0)
    document.setDefaultFont(font)
    option = document.defaultTextOption()
    option.setTextDirection(Qt.RightToLeft)
    document.setDefaultTextOption(option)
    document.setPlainText(text)
    # A non-zero layout width is required before Qt can calculate idealWidth().
    # Passing idealWidth() while the document is still unlaid-out sets width=0,
    # which produces an empty document and therefore no painted glyph pixels.
    document.setTextWidth(1000.0)
    document.documentLayout().documentSize()
    return document


def prepare_ticket_alignment_overlays(document, expected_copies=3):
    """Hide the HTML-rendered copies and capture their exact vertical positions."""
    overlays = []
    for text, alignment in ((COMPANY_TITLE, "center"), (COMPANY_ADDRESS, "right")):
        cursor = document.find(text)
        while not cursor.isNull():
            block_rect = document.documentLayout().blockBoundingRect(cursor.block())
            hidden_format = cursor.charFormat()
            hidden_format.setForeground(QColor(255, 255, 255))
            cursor.mergeCharFormat(hidden_format)
            font = _overlay_font(text)
            text_document = _text_document(text, font)
            overlays.append((text, alignment, block_rect, text_document))
            cursor = document.find(text, cursor)
    if len(overlays) != expected_copies * 2:
        raise RuntimeError(
            "قالب چاپ باید {} عنوان و نشانی داشته باشد؛ {} مورد پیدا شد.".format(
                expected_copies * 2, len(overlays)
            )
        )
    return overlays


def draw_ticket_alignment_overlays(painter, overlays, page_width):
    """Draw title at physical page center and address at printable sheet right edge."""
    right_edge = page_width * (199.0 / 210.0)  # 10mm page margin + 1mm inset
    painter.save()
    painter.setPen(QColor(17, 17, 17))
    for text, alignment, block_rect, text_document in overlays:
        text_size = text_document.documentLayout().documentSize()
        text_width = text_document.idealWidth()
        x = (page_width - text_width) / 2.0 if alignment == "center" else right_edge - text_width
        y = block_rect.center().y() - text_size.height() / 2.0
        painter.save()
        painter.translate(x, y)
        text_document.drawContents(painter)
        painter.restore()
    painter.restore()
