# -*- coding: utf-8 -*-
"""Deterministic title/address positioning for native Qt ticket printing."""
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont, QTextOption
from PyQt5.QtCore import QRectF

COMPANY_TITLE = "شرکت تعاونی معدنی زرین ماسه"
COMPANY_ADDRESS = "نشانی:\u200f کیلومتر ۵۱ جاده همدان رزن"


def _overlay_font(text):
    """Use explicit point-sized fonts independent of HTML/table font resolution."""
    font = QFont("Tahoma")
    font.setPointSizeF(9.0 if text == COMPANY_TITLE else 7.2)
    font.setBold(text == COMPANY_TITLE)
    return font


def _text_option(alignment):
    option = QTextOption()
    option.setTextDirection(Qt.RightToLeft)
    option.setAlignment(Qt.AlignHCenter if alignment == "center" else Qt.AlignRight)
    option.setWrapMode(QTextOption.NoWrap)
    return option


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
            overlays.append((text, alignment, block_rect, _overlay_font(text)))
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
    for text, alignment, block_rect, font in overlays:
        painter.setFont(font)
        y = block_rect.top()
        height = max(block_rect.height(), font.pointSizeF() * 1.8)
        x = 0.0 if alignment == "center" else 0.0
        width = page_width if alignment == "center" else right_edge
        painter.drawText(
            QRectF(x, y, width, height),
            text,
            _text_option(alignment),
        )
    painter.restore()
