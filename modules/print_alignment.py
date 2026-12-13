# -*- coding: utf-8 -*-
"""Deterministic title/address positioning for native Qt ticket printing."""
from PyQt5.QtCore import Qt, QRectF
from PyQt5.QtGui import QColor, QFont, QFontMetricsF

COMPANY_TITLE = "شرکت تعاونی معدنی زرین ماسه"
COMPANY_ADDRESS = "نشانی:\u200f کیلومتر ۵۱ جاده همدان رزن"


def _overlay_font(text):
    """Use explicit print fonts; QTextCursor.charFormat().font() may be unresolved."""
    font = QFont("Tahoma")
    font.setPointSizeF(9.0 if text == COMPANY_TITLE else 7.2)
    font.setBold(text == COMPANY_TITLE)
    return font


def prepare_ticket_alignment_overlays(document, expected_copies=3):
    """Hide the HTML-rendered copies and capture their exact vertical positions."""
    overlays = []
    for text, alignment in ((COMPANY_TITLE, "center"), (COMPANY_ADDRESS, "right")):
        cursor = document.find(text)
        while not cursor.isNull():
            block_rect = document.documentLayout().blockBoundingRect(cursor.block())
            # Do not reuse the selected QTextCharFormat font: in table cells Qt can
            # return an unresolved QFont, which produces an empty painter operation.
            font = _overlay_font(text)
            hidden_format = cursor.charFormat()
            hidden_format.setForeground(QColor(255, 255, 255))
            cursor.mergeCharFormat(hidden_format)
            overlays.append((text, alignment, block_rect, font))
            cursor = document.find(text, cursor)
    if len(overlays) != expected_copies * 2:
        raise RuntimeError(
            "قالب چاپ باید {} عنوان و نشانی داشته باشد؛ {} مورد پیدا شد.".format(
                expected_copies * 2, len(overlays)
            )
        )
    return overlays


def draw_ticket_alignment_overlays(painter, overlays, page_width):
    """Draw title at page center and address at the right edge of the 190mm sheet."""
    right_edge = page_width - (page_width / 190.0)  # 1mm inset on the 190mm printable sheet
    painter.save()
    painter.setLayoutDirection(Qt.RightToLeft)
    painter.setPen(QColor(17, 17, 17))
    for text, alignment, block_rect, font in overlays:
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        text_height = max(block_rect.height(), metrics.height() * 1.6)
        center_y = block_rect.center().y()
        text_rect = QRectF(
            0.0, center_y - text_height / 2.0,
            page_width if alignment == "center" else right_edge,
            text_height,
        )
        flags = Qt.AlignVCenter | Qt.TextSingleLine
        flags |= Qt.AlignHCenter if alignment == "center" else Qt.AlignRight
        painter.drawText(text_rect, flags, text)
    painter.restore()
