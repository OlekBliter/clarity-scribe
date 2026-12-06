"""Поле дати у стилі shadcn «Date of birth»: кнопка-тригер + спливний календар.

    self._date = DateField()                  # сьогодні, формат дд.мм.рррр
    self._date.setDate(QDate.currentDate())
    self._date.date().toString("yyyy-MM-dd")

Кнопка показує дату (або «Оберіть дату») і шеврон ˅. Клік відкриває картку
календаря: стрілки ‹ › по краях, випадні списки місяця й року посередині,
рядок днів тижня і сітка днів (сьогодні підсвічено, обраний день залитий акцентом).
Вигляд задається в theme.qss (секція 12: QPushButton#DateField, QFrame#DateCalendar …).

Порожнє значення (для обов'язкових дат без «сьогодні» за замовчуванням):
    DateField(allow_empty=True)   # показує «Оберіть дату», has_value() == False
    field.clear_value()           # повернути в порожній стан
Порожній календар відкривається на сторінці «років тому» (метрика DATE_BIRTH_PAGE_YEARS).

Клавіатура в календарі: стрілки — по днях, PgUp/PgDn — по місяцях,
Enter/Space — обрати, Esc — закрити. На полі: Space/Enter/↓ — відкрити.

Окремий запуск:  python -m src.app.ui.widgets.date_field
"""
from __future__ import annotations

from PySide6.QtCore import (
    QAbstractAnimation,
    QDate,
    QEasingCurve,
    QLocale,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.app.ui import metrics, strings
from src.app.ui.qt_helpers import fit_combo_popup, repolish

_DISPLAY_FORMAT = "dd.MM.yyyy"
_ISO_FORMAT = "yyyy-MM-dd"
_ACCESSIBLE_FORMAT = "d MMMM yyyy"
_LOCALE = QLocale(QLocale.Language.Ukrainian, QLocale.Country.Ukraine)
_WEEK = 7
_ROWS = 6  # фіксована кількість тижнів: картка не змінює висоту між місяцями
_SHADOW_RGBA = (15, 23, 42, 46)
_CHEVRON_ALPHA = 140  # шеврон на полі приглушений, як opacity-50 у shadcn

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


def _draw_chevron(painter: QPainter, center: QPointF, direction: str,
                  size: float = metrics.DATE_ICON_SIZE) -> None:
    """Шеврон як у lucide: direction = down | left | right."""
    half = size / 2
    quarter = size / 4
    x, y = center.x(), center.y()
    if direction == "down":
        tip, ends = QPointF(x, y + quarter), (QPointF(x - half, y - quarter), QPointF(x + half, y - quarter))
    elif direction == "left":
        tip, ends = QPointF(x - quarter, y), (QPointF(x + quarter, y - half), QPointF(x + quarter, y + half))
    else:
        tip, ends = QPointF(x + quarter, y), (QPointF(x - quarter, y - half), QPointF(x - quarter, y + half))
    for end in ends:
        painter.drawLine(end, tip)


def _icon_painter(widget: QWidget, color: QColor) -> QPainter:
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(color, metrics.DATE_ICON_STROKE, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    return painter


def _fade_in(window: QWidget) -> None:
    """М'яка поява спливного вікна замість різкого (або «прокрутного») відкриття."""
    window.setWindowOpacity(0.0)
    animation = QPropertyAnimation(window, b"windowOpacity", window)
    animation.setDuration(metrics.DATE_FADE_MS)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    animation.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)


class _NavButton(QToolButton):
    """Прозора кнопка ‹ / › у шапці календаря (колір шеврона = QSS color)."""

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
        painter = _icon_painter(self, self.palette().buttonText().color())
        _draw_chevron(painter, QRectF(self.rect()).center(), self._direction)


class _CaptionCombo(QComboBox):
    """Список місяця/року в шапці: текст + власний шеврон ˅ (стрілку стилю вимкнено в QSS)."""

    def __init__(self, caption: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DateCaption")
        self.setAccessibleName(caption)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # клік не забирає стрілки в сітки днів
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)

    def showPopup(self) -> None:  # noqa: N802 (Qt API)
        # Жирність підпису (QSS font-weight) інакше успадковують і пункти списку
        regular = QFont(self.font())
        regular.setWeight(QFont.Weight.Normal)
        for index in range(self.count()):
            self.setItemData(index, regular, Qt.ItemDataRole.FontRole)
        # Системна «прокрутка» списку на Windows смикана: вимикаємо її лише тут і плавно проявляємо
        effect = Qt.UIEffect.UI_AnimateCombo
        animated = QApplication.isEffectEnabled(effect)
        QApplication.setEffectEnabled(effect, False)
        try:
            super().showPopup()
        finally:
            QApplication.setEffectEnabled(effect, animated)
        _fade_in(self.view().window())

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().paintEvent(event)
        color = QColor(self.palette().buttonText().color())
        color.setAlpha(_CHEVRON_ALPHA)
        painter = _icon_painter(self, color)
        center = QPointF(self.width() - metrics.DATE_CAPTION_CHEVRON_INSET, self.height() / 2)
        _draw_chevron(painter, center, "down", metrics.DATE_CAPTION_ICON_SIZE)


class _CalendarPopup(QWidget):
    """Спливна картка календаря. Створюється на кожне відкриття і видаляється при закритті."""

    picked = Signal(QDate)
    dismissed = Signal()

    def __init__(self, field: "DateField") -> None:
        super().__init__(field, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._min = field.minimumDate()
        self._max = field.maximumDate()
        self._selected = field.date()
        self._cursor = QDate()  # клавіатурний курсор з'являється після першої стрілки
        self._page = self._clamp_page(_month_start(self._selected if self._selected.isValid()
                                                   else self._empty_page()))
        self._days: list[QDate] = []
        self._cells: list[QPushButton] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(*(metrics.DATE_POPUP_SHADOW,) * 4)
        card = QFrame(self)
        card.setObjectName("DateCalendar")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(metrics.DATE_POPUP_SHADOW_BLUR)
        shadow.setOffset(0, metrics.DATE_POPUP_SHADOW_OFFSET)
        shadow.setColor(QColor(*_SHADOW_RGBA))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)
        self._card = card

        body = QVBoxLayout(card)
        body.setContentsMargins(*(metrics.DATE_POPUP_PADDING,) * 4)
        body.setSpacing(metrics.DATE_POPUP_SPACING)
        body.addLayout(self._build_caption())
        body.addLayout(self._build_grid())
        self._render()

    @staticmethod
    def _empty_page() -> QDate:
        today = QDate.currentDate()
        return QDate(today.year() - metrics.DATE_BIRTH_PAGE_YEARS, today.month(), 1)

    # --- побудова ---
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
        for combo in (self._month, self._year):
            fit_combo_popup(combo)  # список ширший за саму кнопку: без «Бе...нь» і «...»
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

    # --- стан ---
    def _clamp_page(self, page: QDate) -> QDate:
        return min(max(page, _month_start(self._min)), _month_start(self._max))

    def _set_page(self, page: QDate) -> None:
        self._page = self._clamp_page(page)
        self._render()

    def _render(self) -> None:
        first = self._page.addDays(1 - self._page.dayOfWeek())  # тиждень з понеділка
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
        """Звідки починає курсор: обраний день, сьогодні або перше число сторінки."""
        for day in (self._selected, QDate.currentDate()):
            if day.isValid() and _month_start(day) == self._page:
                return day
        return self._page

    def _pick(self, day: QDate) -> None:
        if self._min <= day <= self._max:
            self.picked.emit(day)
            self.close()

    # --- події ---
    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.close()
        elif key in _KEY_STEPS:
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

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        field = self.parentWidget()
        if field.rect().contains(field.mapFromGlobal(event.globalPosition().toPoint())):
            # Клік по самому полю лише закриває календар, а не відкриває його знову
            self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        if not self._card.geometry().contains(event.position().toPoint()):
            self.close()  # клік поза карткою, зокрема по прозорій зоні тіні
            return
        super().mousePressEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().hideEvent(event)
        self.dismissed.emit()


class DateField(QPushButton):
    """Кнопка з датою; API сумісний із колишнім QDateEdit-варіантом."""

    dateChanged = Signal(QDate)

    def __init__(self, allow_empty: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DateField")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumWidth(metrics.DATE_FIELD_MIN_WIDTH)  # дата не обрізається
        self._allow_empty = allow_empty
        self._format = _DISPLAY_FORMAT
        self._placeholder = strings.DATE_PLACEHOLDER
        self._min = QDate(metrics.DATE_MIN_YEAR, 1, 1)
        # Без явної межі максимум — «сьогодні» на момент виклику (майбутніх дат немає
        # ні в народженні, ні в сесії; працює й тоді, коли застосунок відкритий через північ)
        self._max: QDate | None = None
        self._date = QDate() if allow_empty else QDate.currentDate()
        self._popup: _CalendarPopup | None = None
        self.clicked.connect(self._open_popup)
        self._refresh()

    # --- значення ---
    def date(self) -> QDate:
        """Обрана дата; для порожнього поля — нульова QDate()."""
        return QDate(self._date)

    def setDate(self, date: QDate) -> None:  # noqa: N802 (Qt-сумісне ім'я)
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
        """Порожній стан (для allow_empty) або «сьогодні»."""
        self.setDate(QDate() if self._allow_empty else QDate.currentDate())

    def iso(self) -> str | None:
        """'РРРР-ММ-ДД' або None, якщо дату не обрано."""
        return self._date.toString(_ISO_FORMAT) if self.has_value() else None

    # --- межі й відображення (імена як у QDateEdit) ---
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
        """Текст порожнього поля (наприклад, старе значення, яке не розпізнано як дату)."""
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

    # --- календар ---
    def _open_popup(self) -> None:
        if self._popup is not None:
            return
        popup = _CalendarPopup(self)
        popup.picked.connect(self.setDate)
        popup.dismissed.connect(self._on_popup_dismissed)
        self._popup = popup
        self._set_state("open", True)
        popup.adjustSize()
        popup.move(self._popup_position(popup.width(), popup.height()))
        _fade_in(popup)
        popup.show()
        popup.setFocus()

    def _on_popup_dismissed(self) -> None:
        self._popup = None
        self._set_state("open", False)

    def _popup_position(self, width: int, height: int) -> QPoint:
        """Під полем, вирівняно по лівому краю; якщо внизу не вміщається — над полем."""
        inset = metrics.DATE_POPUP_SHADOW
        gap = metrics.DATE_POPUP_GAP
        pos = self.mapToGlobal(QPoint(-inset, self.height() + gap - inset))
        screen = self.screen().availableGeometry()
        if pos.y() + height > screen.bottom():
            pos.setY(self.mapToGlobal(QPoint(0, -gap)).y() - height + inset)
        pos.setX(max(screen.left(), min(pos.x(), screen.right() - width + 1)))
        pos.setY(max(screen.top(), pos.y()))
        return pos

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._open_popup()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().paintEvent(event)
        color = QColor(self.palette().buttonText().color())
        color.setAlpha(_CHEVRON_ALPHA)
        painter = _icon_painter(self, color)
        center = QPointF(self.width() - metrics.DATE_CHEVRON_INSET, self.height() / 2)
        _draw_chevron(painter, center, "down")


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
