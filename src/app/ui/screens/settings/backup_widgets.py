"""Backup card widgets: action rows and the import confirmation dialog.

Colors are set in theme.qss (section 16): glyphs use the QSS ``color``
property, so no colors are defined in Python.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QStyle,
    QStyleOption,
    QVBoxLayout,
    QWidget,
)

from src.app.ui import metrics, strings
from src.app.ui.widgets.buttons import danger_button, outline_button, secondary_button

# Glyphs are drawn on a 24×24 grid and scaled to the required size.
_GRID = 24.0
# QSS cannot set shadows, so the dialog shadow color is defined here (slate-900, ~30%).
_SHADOW_RGBA = (15, 23, 42, 80)


class BackupGlyph(QLabel):
    """Vector icon in a circle; styled by QLabel#BackupGlyph[kind=…] in QSS.

    kind: export | import | warning | file | lock | check | remove
    """

    def __init__(self, kind: str, size: int, glyph: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("BackupGlyph")
        self.setProperty("kind", kind)
        self.setFixedSize(size, size)
        self._kind = kind
        self._glyph = glyph

    def paintEvent(self, event) -> None:
        super().paintEvent(event)  # Background and rounding from QSS.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        offset = (self.width() - self._glyph) / 2
        painter.translate(offset, offset)
        painter.scale(self._glyph / _GRID, self._glyph / _GRID)
        color = self.palette().windowText().color()
        painter.setPen(QPen(color, 2.0, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        _draw(painter, self._kind, color)


def _draw(p: QPainter, kind: str, color) -> None:
    tray = QPolygonF([QPointF(4, 14), QPointF(4, 19.5), QPointF(20, 19.5), QPointF(20, 14)])
    if kind == "export":  # Down arrow into a tray: save to disk.
        p.drawLine(QPointF(12, 3.5), QPointF(12, 14))
        p.drawPolyline(QPolygonF([QPointF(7.5, 9.5), QPointF(12, 14), QPointF(16.5, 9.5)]))
        p.drawPolyline(tray)
    elif kind == "import":  # Up arrow from a tray: load from disk.
        p.drawLine(QPointF(12, 14), QPointF(12, 3.5))
        p.drawPolyline(QPolygonF([QPointF(7.5, 8), QPointF(12, 3.5), QPointF(16.5, 8)]))
        p.drawPolyline(tray)
    elif kind == "warning":
        p.drawPolygon(QPolygonF([QPointF(12, 3), QPointF(21.5, 20), QPointF(2.5, 20)]))
        p.drawLine(QPointF(12, 9), QPointF(12, 13.5))
        p.setBrush(color)
        p.drawEllipse(QPointF(12, 16.8), 0.6, 0.6)
    elif kind == "file":  # Archive: a page with a ZIP "lightning bolt".
        p.drawPolyline(QPolygonF([QPointF(14, 3), QPointF(6, 3), QPointF(6, 21),
                                  QPointF(18, 21), QPointF(18, 7), QPointF(14, 3)]))
        p.drawPolyline(QPolygonF([QPointF(14, 3), QPointF(14, 7), QPointF(18, 7)]))
        for y in (8.0, 11.0, 14.0):
            p.drawLine(QPointF(10, y), QPointF(11, y))
        p.drawRoundedRect(QRectF(9.5, 16, 3, 2.5), 0.8, 0.8)
    elif kind == "lock":
        p.drawRoundedRect(QRectF(5, 10.5, 14, 10), 2, 2)
        p.drawArc(QRectF(8, 4, 8, 13), 0, 180 * 16)
    elif kind == "check":
        p.drawPolyline(QPolygonF([QPointF(5, 12.5), QPointF(10, 17), QPointF(19, 7)]))
    elif kind == "remove":
        p.drawLine(QPointF(7, 7), QPointF(17, 17))
        p.drawLine(QPointF(17, 7), QPointF(7, 17))


class BackupActionRow(QFrame):
    """Action row: icon, title, description, and a button on the right."""

    def __init__(self, kind: str, title: str, hint: str, button_text: str,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("BackupRow")
        row = QHBoxLayout(self)
        row.setContentsMargins(*(metrics.BACKUP_ROW_PADDING,) * 4)
        row.setSpacing(metrics.BACKUP_ROW_SPACING)

        row.addWidget(BackupGlyph(kind, metrics.BACKUP_ICON_SIZE, metrics.BACKUP_ICON_GLYPH),
                      alignment=Qt.AlignmentFlag.AlignVCenter)

        text = QVBoxLayout()
        text.setSpacing(metrics.SPACING_SMALL)
        title_label = QLabel(title)
        title_label.setObjectName("BackupRowTitle")
        hint_label = QLabel(hint)
        hint_label.setObjectName("BackupRowHint")
        hint_label.setWordWrap(True)
        text.addWidget(title_label)
        text.addWidget(hint_label)
        row.addLayout(text, stretch=1)

        self.button = outline_button(button_text)  # Same style as "Open folder" in this form.
        self.button.setMinimumWidth(metrics.BACKUP_BUTTON_MIN_WIDTH)
        row.addWidget(self.button, alignment=Qt.AlignmentFlag.AlignVCenter)


def backup_note() -> QFrame:
    """Encryption hint with a lock icon."""
    frame = QFrame()
    frame.setObjectName("BackupNote")
    row = QHBoxLayout(frame)
    row.setContentsMargins(*(metrics.BACKUP_NOTE_PADDING,) * 4)
    row.setSpacing(metrics.SPACING)
    row.addWidget(BackupGlyph("lock", metrics.BACKUP_SMALL_ICON, metrics.BACKUP_SMALL_ICON),
                  alignment=Qt.AlignmentFlag.AlignTop)
    label = QLabel(strings.SETTINGS_BACKUP_NOTE)
    label.setObjectName("BackupNoteText")
    label.setWordWrap(True)
    row.addWidget(label, stretch=1)
    return frame


def format_size(size: int) -> str:
    """Format 4,222 as "4.1 KB", using Ukrainian units and a decimal comma."""
    value = float(size)
    for unit in strings.SETTINGS_SIZE_UNITS:
        if value < 1024 or unit == strings.SETTINGS_SIZE_UNITS[-1]:
            text = f"{value:.0f}" if unit == strings.SETTINGS_SIZE_UNITS[0] else f"{value:.1f}"
            return f"{text.replace('.', ',')} {unit}"
        value /= 1024
    return str(size)


class ImportConfirmDialog(QDialog):
    """Import confirmation: file details and what will happen to the current data."""

    def __init__(self, parent: QWidget | None, path: str, info: dict) -> None:
        super().__init__(parent)
        # Cover the main window with a translucent overlay (QSS),
        # and center the shadowed card so it stands out from the background.
        self.setObjectName("ImportBackdrop")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(*(metrics.IMPORT_SHADOW_BLUR,) * 4)
        card = QFrame()
        card.setObjectName("ImportCard")
        card.setFixedWidth(metrics.IMPORT_DIALOG_WIDTH)
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(metrics.IMPORT_SHADOW_BLUR)
        shadow.setOffset(0, metrics.IMPORT_SHADOW_OFFSET)
        shadow.setColor(QColor(*_SHADOW_RGBA))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card, alignment=Qt.AlignmentFlag.AlignCenter)

        col = QVBoxLayout(card)
        col.setContentsMargins(*(metrics.IMPORT_DIALOG_PADDING,) * 4)
        col.setSpacing(metrics.IMPORT_DIALOG_SPACING)

        col.addWidget(BackupGlyph("warning", metrics.IMPORT_WARNING_ICON_SIZE,
                                  metrics.IMPORT_WARNING_GLYPH),
                      alignment=Qt.AlignmentFlag.AlignHCenter)

        heading = QLabel(strings.SETTINGS_IMPORT_CONFIRM_TITLE)
        heading.setObjectName("ImportDialogTitle")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(heading)

        lead = QLabel(strings.SETTINGS_IMPORT_CONFIRM_LEAD)
        lead.setObjectName("ImportDialogLead")
        lead.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lead.setWordWrap(True)
        col.addWidget(lead)

        col.addWidget(self._file_box(Path(path), info))
        col.addWidget(self._points_box())

        buttons = QHBoxLayout()
        buttons.setSpacing(metrics.SPACING)
        cancel = secondary_button(strings.CANCEL)
        confirm = danger_button(strings.SETTINGS_IMPORT_CONFIRM_BUTTON)
        confirm.setObjectName("DangerSolidButton")
        cancel.clicked.connect(self.reject)
        confirm.clicked.connect(self.accept)
        buttons.addWidget(cancel, stretch=1)
        buttons.addWidget(confirm, stretch=1)
        col.addSpacing(metrics.SPACING_SMALL)
        col.addLayout(buttons)

        # Safe default action: Enter and Esc cancel.
        cancel.setDefault(True)
        cancel.setFocus()

    def paintEvent(self, event) -> None:
        """Draw the QSS overlay (QDialog does not draw its styled background automatically)."""
        option = QStyleOption()
        option.initFrom(self)
        painter = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, option, painter, self)

    def showEvent(self, event) -> None:
        """Stretch the overlay across the entire main window."""
        host = self.parentWidget().window() if self.parentWidget() else None
        if host is not None:
            self.setGeometry(host.geometry())
        super().showEvent(event)

    def _file_box(self, path: Path, info: dict) -> QFrame:
        box = QFrame()
        box.setObjectName("ImportFile")
        row = QHBoxLayout(box)
        row.setContentsMargins(*(metrics.BACKUP_ROW_PADDING,) * 4)
        row.setSpacing(metrics.SPACING)
        row.addWidget(BackupGlyph("file", metrics.BACKUP_ICON_SIZE, metrics.BACKUP_ICON_GLYPH))

        text = QVBoxLayout()
        text.setSpacing(metrics.SPACING_SMALL)
        name = QLabel()
        name.setObjectName("ImportFileName")
        name.setText(QFontMetrics(name.font()).elidedText(
            path.name, Qt.TextElideMode.ElideMiddle, metrics.IMPORT_FILE_NAME_WIDTH))
        name.setToolTip(str(path))
        text.addWidget(name)
        meta = QLabel(strings.SETTINGS_IMPORT_FILE_META_FMT.format(
            size=format_size(info["size_bytes"]), date=_backup_date(path, info)))
        meta.setObjectName("BackupRowHint")
        text.addWidget(meta)
        counts = QLabel(strings.SETTINGS_IMPORT_FILE_COUNTS_FMT.format(**info))
        counts.setObjectName("BackupRowHint")
        text.addWidget(counts)
        row.addLayout(text, stretch=1)
        return box

    @staticmethod
    def _points_box() -> QFrame:
        box = QFrame()
        box.setObjectName("ImportPoints")
        col = QVBoxLayout(box)
        col.setContentsMargins(*(metrics.BACKUP_ROW_PADDING,) * 4)
        col.setSpacing(metrics.SPACING)
        for kind, text in strings.SETTINGS_IMPORT_POINTS:
            row = QHBoxLayout()
            row.setSpacing(metrics.SPACING)
            row.addWidget(BackupGlyph(kind, metrics.BACKUP_SMALL_ICON, metrics.BACKUP_SMALL_ICON),
                          alignment=Qt.AlignmentFlag.AlignTop)
            label = QLabel(text)
            label.setObjectName("ImportPointText")
            label.setWordWrap(True)
            row.addWidget(label, stretch=1)
            col.addLayout(row)
        return box


def _backup_date(path: Path, info: dict) -> str:
    """Backup creation date from the manifest, or the file modification date if absent."""
    try:
        moment = datetime.fromisoformat(info["created_at"]) if info.get("created_at") \
            else datetime.fromtimestamp(path.stat().st_mtime)
    except (ValueError, OSError):
        return "—"
    return moment.strftime("%d.%m.%Y %H:%M")


def confirm_import(parent: QWidget, path: str, info: dict) -> bool:
    """Return True if the doctor confirmed replacing the data; info is the inspect_backup response."""
    return ImportConfirmDialog(parent, path, info).exec() == QDialog.DialogCode.Accepted
