# -*- coding: utf-8 -*-
"""Deterministic title/address positioning for native Qt ticket printing."""
from PyQt5.QtCore import Qt, QPointF
from PyQt5.QtGui import QColor, QFont, QTextLayout, QTextOption

COMPANY_TITLE = "شرکت تعاونی معدنی زرین ماسه"
COMPANY_ADDRESS = "نشانی:\u200f کیلومتر ۵۱ جاده همدان رزن"


def _overlay_font(text):
    """Use explicit point-sized fonts independent of HTML/table font resolution."""
    font = QFont("Tahoma")
    font.setPointSizeF(9.0 if text == COMPANY_TITLE else 7.2)
    font.setBold(text == COMPANY_TITLE)
    return font


def _text_layout(text, font):
    """Shape one Persian RTL line with QTextLayout for reliable native painting."""
    option = QTextOption()
    option.setTextDirection(Qt.RightToLeft)
    layout = QTextLayout(text, font)
    layout.setTextOption(option)
    layout.beginLayout()
    line = layout.createLine()
    if not line.isValid():
        layout.endLayout()
        raise RuntimeError("Qt نتوانست متن فارسی سربرگ چاپ را ایجاد کند.")
    line.setLineWidth(1000.0)
    line.setPosition(QPointF(0.0, 0.0))
    layout.endLayout()
    return layout, line.naturalTextWidth(), line.height()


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
            layout, text_width, text_height = _text_layout(text, _overlay_font(text))
            overlays.append((text, alignment, block_rect, layout, text_width, text_height))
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
    for text, alignment, block_rect, layout, text_width, text_height in overlays:
        x = (page_width - text_width) / 2.0 if alignment == "center" else right_edge - text_width
        y = block_rect.center().y() - text_height / 2.0
        layout.draw(painter, QPointF(x, y))
    painter.restore()
