"""shadcn-style date field ("Date of birth"): a trigger button and a popover calendar.

    self._date = DateField()                  # today, dd.mm.yyyy format
    self._date.setDate(QDate.currentDate())
    self._date.date().toString("yyyy-MM-dd")

The button shows the date (or "Choose a date") and a ˅ chevron. Clicking opens the
calendar card: ‹ › arrows on the sides, dropdowns for month and year in the middle,
weekday labels and a day grid (today is highlighted; the selected day has an accent fill).
Appearance is defined in theme.qss (section 12: QPushButton#DateField, QFrame#DateCalendar …).

Empty value (for required dates without a default of "today"):
    DateField(allow_empty=True)   # shows "Choose a date"; has_value() == False
    field.clear_value()           # return to the empty state
An empty calendar opens on the page DATE_BIRTH_PAGE_YEARS years in the past.

Keyboard in the calendar: arrows — move by day, PgUp/PgDn — move by month,
Enter/Space — select, Esc — close. On the field: Space/Enter/↓ — open.

Run separately:  python -m src.app.ui.widgets.date_field
"""
from __future__ import annotations

from PySide6.QtCore import QDate, QLocale, QPointF, QRectF, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.app.ui import metrics, strings
from src.app.ui.qt_helpers import repolish
from src.app.ui.widgets.popover import Popover, draw_chevron, icon_painter, muted
from src.app.ui.widgets.select import Select

_DISPLAY_FORMAT = "dd.MM.yyyy"
_ISO_FORMAT = "yyyy-MM-dd"
_ACCESSIBLE_FORMAT = "d MMMM yyyy"
_LOCALE = QLocale(QLocale.Language.Ukrainian, QLocale.Country.Ukraine)
_WEEK = 7
_ROWS = 6  # Fixed number of weeks so the card height does not change between months.

_KEY_STEPS = {
    Qt.Key.Key_Left: -1,
    Qt.Key.Key_Right: 1,
    Qt.Key.Key_Up: -_WEEK,
    Qt.Key.Key_Down: _WEEK,
}


def _capitalized(text: str) -> str:
    return text[:1].upper() + text[1:]


def _month_start(date: QDate) -> QDate:
    return QDate(date.year(), date.month(), 1)


class _NavButton(QToolButton):
    """Transparent ‹ / › button in the calendar header (chevron color = QSS color)."""

    def __init__(self, direction: str, caption: str, parent=None) -> None:
        super().__init__(parent)
        self._direction = direction
        self.setObjectName("DateNav")
        self.setFixedSize(metrics.DATE_NAV_SIZE, metrics.DATE_NAV_SIZE)
        self.setToolTip(caption)
        self.setAccessibleName(caption)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().paintEvent(event)
        painter = icon_painter(self, self.palette().buttonText().color())
        draw_chevron(painter, QRectF(self.rect()).center(), self._direction)


class _CaptionCombo(Select):
    """Month/year dropdown in the calendar header: a "transparent" Select with a smaller chevron."""

    chevron_inset = metrics.DATE_CAPTION_CHEVRON_INSET
    chevron_size = metrics.DATE_CAPTION_ICON_SIZE

    def __init__(self, caption: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DateCaption")
        self.setAccessibleName(caption)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # A click should not take arrow keys from the day grid.
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)


class _CalendarPopup(Popover):
    """Popover calendar card. Created on open and deleted on close."""

    picked = Signal(QDate)

    def __init__(self, field: "DateField") -> None:
        super().__init__(field, "DateCalendar")

        self._min = field.minimumDate()
        self._max = field.maximumDate()
        self._selected = field.date()
        self._cursor = QDate()  # The keyboard cursor appears after the first arrow key.
        self._page = self._clamp_page(_month_start(self._selected if self._selected.isValid()
                                                   else self._empty_page()))
        self._days: list[QDate] = []
        self._cells: list[QPushButton] = []

        body = QVBoxLayout(self.card)
        body.setContentsMargins(*(metrics.DATE_POPUP_PADDING,) * 4)
        body.setSpacing(metrics.DATE_POPUP_SPACING)
        body.addLayout(self._build_caption())
        body.addLayout(self._build_grid())
        self._render()

    @staticmethod
    def _empty_page() -> QDate:
        today = QDate.currentDate()
        return QDate(today.year() - metrics.DATE_BIRTH_PAGE_YEARS, today.month(), 1)

    # --- construction ---
    def _build_caption(self) -> QHBoxLayout:
        self._prev = _NavButton("left", strings.DATE_PREV_MONTH)
        self._next = _NavButton("right", strings.DATE_NEXT_MONTH)
        self._prev.clicked.connect(lambda: self._set_page(self._page.addMonths(-1)))
        self._next.clicked.connect(lambda: self._set_page(self._page.addMonths(1)))

        self._month = _CaptionCombo(strings.DATE_MONTH)
        for month in range(1, 13):
            name = _LOCALE.standaloneMonthName(month, QLocale.FormatType.LongFormat)
            self._month.addItem(_capitalized(name), month)
        self._year = _CaptionCombo(strings.DATE_YEAR)
        for year in range(self._min.year(), self._max.year() + 1):
            self._year.addItem(str(year), year)
        self._month.activated.connect(
            lambda _i: self._set_page(QDate(self._page.year(), self._month.currentData(), 1)))
        self._year.activated.connect(
            lambda _i: self._set_page(QDate(self._year.currentData(), self._page.month(), 1)))

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(metrics.DATE_CAPTION_SPACING)
        row.addWidget(self._prev)
        row.addStretch(1)
        row.addWidget(self._month)
        row.addWidget(self._year)
        row.addStretch(1)
        row.addWidget(self._next)
        return row

    def _build_grid(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(metrics.DATE_CELL_SPACING)
        for col in range(_WEEK):
            weekday = _LOCALE.dayName(col + 1, QLocale.FormatType.ShortFormat)
            label = QLabel(_capitalized(weekday))
            label.setObjectName("DateWeekday")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(label, 0, col)
        for index in range(_WEEK * _ROWS):
            cell = QPushButton()
            cell.setObjectName("DateDay")
            cell.setFixedSize(metrics.DATE_CELL_SIZE, metrics.DATE_CELL_SIZE)
            cell.setCursor(Qt.CursorShape.PointingHandCursor)
            cell.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            cell.clicked.connect(lambda _checked=False, i=index: self._pick(self._days[i]))
            self._cells.append(cell)
            self._days.append(QDate())
            grid.addWidget(cell, 1 + index // _WEEK, index % _WEEK)
        return grid

    # --- state ---
    def _clamp_page(self, page: QDate) -> QDate:
        return min(max(page, _month_start(self._min)), _month_start(self._max))

    def _set_page(self, page: QDate) -> None:
        self._page = self._clamp_page(page)
        self._render()

    def _render(self) -> None:
        first = self._page.addDays(1 - self._page.dayOfWeek())  # Week starts on Monday.
        today = QDate.currentDate()
        for index, cell in enumerate(self._cells):
            day = first.addDays(index)
            self._days[index] = day
            cell.setText(str(day.day()))
            cell.setAccessibleName(_LOCALE.toString(day, _ACCESSIBLE_FORMAT))
            cell.setEnabled(self._min <= day <= self._max)
            cell.setProperty("outside", day.month() != self._page.month())
            cell.setProperty("today", day == today)
            cell.setProperty("selected", day == self._selected)
            cell.setProperty("keyboard", day == self._cursor)
            repolish(cell)
        self._month.setCurrentIndex(self._page.month() - 1)
        self._year.setCurrentIndex(self._year.findData(self._page.year()))
        self._prev.setEnabled(self._page > _month_start(self._min))
        self._next.setEnabled(self._page < _month_start(self._max))

    def _move_cursor(self, day: QDate) -> None:
        self._cursor = min(max(day, self._min), self._max)
        self._page = self._clamp_page(_month_start(self._cursor))
        self._render()

    def _cursor_start(self) -> QDate:
        """Initial cursor position: selected day, today, or the first day of the page."""
        for day in (self._selected, QDate.currentDate()):
            if day.isValid() and _month_start(day) == self._page:
                return day
        return self._page

    def _pick(self, day: QDate) -> None:
        if self._min <= day <= self._max:
            self.picked.emit(day)
            self.close()

    # --- events ---
    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        key = event.key()
        if key in _KEY_STEPS:
            start = self._cursor if self._cursor.isValid() else None
            self._move_cursor(start.addDays(_KEY_STEPS[key]) if start else self._cursor_start())
        elif key in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
            months = -1 if key == Qt.Key.Key_PageUp else 1
            base = self._cursor if self._cursor.isValid() else self._cursor_start()
            self._move_cursor(base.addMonths(months))
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self._cursor.isValid():
            self._pick(self._cursor)
        else:
            super().keyPressEvent(event)


class DateField(QPushButton):
    """Date button; API is compatible with the former QDateEdit version."""

    dateChanged = Signal(QDate)

    def __init__(self, allow_empty: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DateField")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumWidth(metrics.DATE_FIELD_MIN_WIDTH)  # Keep the date from being clipped.
        self._allow_empty = allow_empty
        self._format = _DISPLAY_FORMAT
        self._placeholder = strings.DATE_PLACEHOLDER
        self._min = QDate(metrics.DATE_MIN_YEAR, 1, 1)
        # Without an explicit bound, the maximum is "today" at call time (future dates are not
        # allowed for birth dates or sessions; this also works if the app stays open past midnight).
        self._max: QDate | None = None
        self._date = QDate() if allow_empty else QDate.currentDate()
        self._popup: _CalendarPopup | None = None
        self.clicked.connect(self._open_popup)
        self._refresh()

    # --- values ---
    def date(self) -> QDate:
        """Selected date; returns a null QDate() for an empty field."""
        return QDate(self._date)

    def setDate(self, date: QDate) -> None:  # noqa: N802 (Qt-compatible name)
        if date.isValid():
            new = min(max(date, self._min), self.maximumDate())
        elif self._allow_empty:
            new = QDate()
        else:
            return
        if new == self._date:
            return
        self._date = new
        self._refresh()
        self.dateChanged.emit(QDate(new))

    def has_value(self) -> bool:
        return self._date.isValid()

    def clear_value(self) -> None:
        """Empty state (when allow_empty) or "today"."""
        self.setDate(QDate() if self._allow_empty else QDate.currentDate())

    def iso(self) -> str | None:
        """'YYYY-MM-DD', or None if no date is selected."""
        return self._date.toString(_ISO_FORMAT) if self.has_value() else None

    # --- bounds and display (names match QDateEdit) ---
    def minimumDate(self) -> QDate:  # noqa: N802
        return QDate(self._min)

    def maximumDate(self) -> QDate:  # noqa: N802
        return QDate(self._max) if self._max is not None else QDate.currentDate()

    def setMinimumDate(self, date: QDate) -> None:  # noqa: N802
        self._min = date
        if date > self.maximumDate():
            self._max = date
        self._reclamp()

    def setMaximumDate(self, date: QDate) -> None:  # noqa: N802
        self._max = date
        self._min = min(self._min, date)
        self._reclamp()

    def setDisplayFormat(self, fmt: str) -> None:  # noqa: N802
        self._format = fmt
        self._refresh()

    def setSpecialValueText(self, text: str) -> None:  # noqa: N802
        """Text for an empty field (e.g. an old value that could not be parsed as a date)."""
        self._placeholder = text
        self._refresh()

    def _reclamp(self) -> None:
        if self.has_value():
            self.setDate(self._date)

    def _refresh(self) -> None:
        empty = not self.has_value()
        self.setText(self._placeholder if empty else self._date.toString(self._format))
        self._set_state("empty", empty)

    def _set_state(self, name: str, value: bool) -> None:
        if self.property(name) != value:
            self.setProperty(name, value)
            repolish(self)

    # --- calendar ---
    def _open_popup(self) -> None:
        if self._popup is not None:
            return
        popup = _CalendarPopup(self)
        popup.picked.connect(self.setDate)
        popup.dismissed.connect(self._on_popup_dismissed)
        self._popup = popup
        self._set_state("open", True)
        popup.popup()

    def _on_popup_dismissed(self) -> None:
        self._popup = None
        self._set_state("open", False)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._open_popup()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().paintEvent(event)
        painter = icon_painter(self, muted(self.palette().buttonText().color()))
        center = QPointF(self.width() - metrics.CHEVRON_INSET, self.height() / 2)
        draw_chevron(painter, center, "down")


if __name__ == "__main__":
    import sys

    from PySide6.QtWidgets import QApplication

    from src.app.ui.theme.loader import load_theme

    app = QApplication(sys.argv)
    load_theme(app)
    demo = QWidget()
    column = QVBoxLayout(demo)
    column.setContentsMargins(*(metrics.CONTENT_MARGIN,) * 4)
    column.addWidget(QLabel(strings.NEW_PATIENT_BIRTH_LABEL))
    birth = DateField(allow_empty=True)
    birth.setMaximumDate(QDate.currentDate())
    column.addWidget(birth)
    column.addWidget(QLabel(strings.ADD_DATE))
    column.addWidget(DateField())
    column.addStretch(1)
    demo.resize(320, 260)
    demo.show()
    raise SystemExit(app.exec())
