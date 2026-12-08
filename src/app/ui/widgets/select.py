"""Список вибору у стилі shadcn Select: поле з шевроном ˅ + спливна картка з пунктами.

Заміна QComboBox (увесь API QComboBox лишається: addItem, currentData,
currentIndexChanged, activated, setPlaceholderText …):
    lang = Select()
    lang.addItem("Українська", "uk")

Картка відкривається під полем з плавною появою (Popover), не вужча за поле;
обраний пункт позначено галочкою, пункт під курсором/клавіатурою підсвічено.
Клавіатура: Space/Alt+↓/F4 — відкрити, ↑/↓ — по пунктах, Enter — обрати, Esc — закрити.
Колесо миші над закритим полем значення не змінює — прокручується сторінка.
Вигляд — theme.qss: Select, QFrame#SelectContent, QListView#SelectList.

Окремий запуск:  python -m src.app.ui.widgets.select
"""
from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPointF, QSize, Qt
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QListView,
    QStyledItemDelegate,
    QVBoxLayout,
)

from src.app.ui import metrics
from src.app.ui.qt_helpers import repolish
from src.app.ui.widgets.popover import Popover, draw_check, draw_chevron, icon_painter, muted


class _ItemDelegate(QStyledItemDelegate):
    """Рядок фіксованої висоти; обраному пункту — галочка праворуч."""

    def __init__(self, select: "Select", parent=None) -> None:
        super().__init__(parent)
        self._select = select

    def sizeHint(self, option, index) -> QSize:  # noqa: N802 (Qt API)
        return QSize(super().sizeHint(option, index).width(), metrics.SELECT_ITEM_HEIGHT)

    def paint(self, painter, option, index) -> None:
        super().paint(painter, option, index)
        if index.row() != self._select.currentIndex():
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = painter.pen()
        pen.setColor(option.palette.color(QPalette.ColorRole.Text))
        pen.setWidthF(metrics.ICON_STROKE)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        rect = option.rect
        center = QPointF(rect.right() - metrics.SELECT_CHECK_INSET, rect.center().y() + 0.5)
        draw_check(painter, center, metrics.SELECT_CHECK_SIZE)
        painter.restore()


class _SelectPopup(Popover):
    def __init__(self, select: "Select") -> None:
        super().__init__(select, "SelectContent")
        self._select = select
        self._picked = False

        view = QListView(self.card)
        view.setObjectName("SelectList")
        view.setModel(select.model())
        view.setModelColumn(select.modelColumn())
        view.setItemDelegate(_ItemDelegate(select, view))
        view.setUniformItemSizes(True)
        view.setMouseTracking(True)
        view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        view.setTextElideMode(Qt.TextElideMode.ElideNone)
        view.setFrameShape(QListView.Shape.NoFrame)
        view.entered.connect(self._highlight)
        view.clicked.connect(self._pick)
        view.activated.connect(self._pick)  # Enter
        self._view = view

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(*(metrics.SELECT_PADDING,) * 4)
        layout.addWidget(view)
        self._fit()

        current = select.model().index(select.currentIndex(), select.modelColumn())
        if current.isValid():
            view.setCurrentIndex(current)
            view.scrollTo(current, QAbstractItemView.ScrollHint.PositionAtCenter)

    def _fit(self) -> None:
        """Висота — до maxVisibleItems рядків, ширина — найдовший пункт, але не вужче за поле."""
        select = self._select
        rows = select.count()
        visible = min(rows, max(1, select.maxVisibleItems()))
        metrics_ = self._view.fontMetrics()
        text_width = max((metrics_.horizontalAdvance(select.itemText(i)) for i in range(rows)), default=0)
        scrollbar = metrics.SELECT_SCROLLBAR_ROOM if rows > visible else 0
        content = text_width + metrics.SELECT_ITEM_PADDING + metrics.SELECT_CHECK_ROOM + scrollbar
        border = 2 * (metrics.SELECT_PADDING + metrics.SELECT_BORDER)
        self._view.setFixedWidth(max(content, select.width() - border))
        self._view.setFixedHeight(visible * metrics.SELECT_ITEM_HEIGHT)

    def popup(self) -> None:
        super().popup()
        self._view.setFocus()

    def _highlight(self, index: QModelIndex) -> None:
        if index.flags() & Qt.ItemFlag.ItemIsEnabled:
            self._view.setCurrentIndex(index)

    def _pick(self, index: QModelIndex) -> None:
        if self._picked or not index.isValid() or not index.flags() & Qt.ItemFlag.ItemIsEnabled:
            return
        self._picked = True
        select = self._select
        row = index.row()
        self.close()
        select.setCurrentIndex(row)
        select.activated.emit(row)
        select.textActivated.emit(select.itemText(row))


class Select(QComboBox):
    """QComboBox із випадною карткою shadcn. Шеврон малюється сам (стрілку стилю вимкнено в QSS)."""

    # Підкласи (чип швидкості, місяць/рік у календарі) підлаштовують шеврон
    chevron_inset: float = metrics.CHEVRON_INSET
    chevron_size: float = metrics.CHEVRON_SIZE
    chevron_muted: bool = True

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._popup: _SelectPopup | None = None

    def showPopup(self) -> None:  # noqa: N802 (Qt API)
        if self._popup is not None or self.count() == 0:
            return
        popup = _SelectPopup(self)
        popup.dismissed.connect(self._on_dismissed)
        self._popup = popup
        self._set_open(True)
        popup.popup()

    def hidePopup(self) -> None:  # noqa: N802 (Qt API)
        if self._popup is not None:
            self._popup.close()

    def _on_dismissed(self) -> None:
        self._popup = None
        self._set_open(False)

    def _set_open(self, value: bool) -> None:
        self.setProperty("open", value)
        repolish(self)

    def wheelEvent(self, event) -> None:  # noqa: N802 (Qt API)
        # Колесо не перемикає значення (як у shadcn): подія йде батькові, і сторінка прокручується
        event.ignore()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().paintEvent(event)
        color = self.palette().buttonText().color()
        painter = icon_painter(self, muted(color) if self.chevron_muted else color)
        center = QPointF(self.width() - self.chevron_inset, self.height() / 2)
        draw_chevron(painter, center, "down", self.chevron_size)


if __name__ == "__main__":
    import sys

    from PySide6.QtWidgets import QApplication, QLabel, QWidget

    from src.app.ui.theme.loader import load_theme

    app = QApplication(sys.argv)
    load_theme(app)
    demo = QWidget()
    column = QVBoxLayout(demo)
    column.setContentsMargins(*(metrics.CONTENT_MARGIN,) * 4)
    column.addWidget(QLabel("Провайдер LLM"))
    provider = Select()
    provider.addItems(["Gemini", "Groq", "Cerebras", "OpenAI (ChatGPT)"])
    column.addWidget(provider)
    column.addWidget(QLabel("Зручний канал"))
    channel = Select()
    channel.addItems(["Telegram", "Телефон", "Email", "Інше"])
    channel.setPlaceholderText("Оберіть зі списку")
    channel.setCurrentIndex(-1)
    column.addWidget(channel)
    column.addStretch(1)
    demo.resize(320, 260)
    demo.show()
    raise SystemExit(app.exec())
