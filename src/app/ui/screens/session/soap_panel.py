"""Scrollable SOAP form without persistence or clinical business logic."""
from __future__ import annotations

from typing import Any
from copy import deepcopy

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from src.app.ui import metrics as M, strings as S
from src.app.ui.qt_helpers import repolish, set_variant
from src.app.ui.widgets.auto_height_text_edit import AutoHeightTextEdit
from src.app.ui.widgets.badge import Badge
from src.app.ui.widgets.buttons import outline_button
from src.app.ui.widgets.card import Card
from src.app.ui.widgets.source_chip import SourceChip
from src.app.ui.widgets.flow_layout import FlowLayout

_UNKNOWN_ORIGIN = "__unknown__"


def _origin_key(origin: Any) -> str:
    """Normalize plan origin into a known key or the unknown fallback bucket."""
    return origin if origin in S.PLAN_ORIGINS else _UNKNOWN_ORIGIN


def _origin_order() -> list[str]:
    """Display order for grouped plan sections."""
    return [*S.PLAN_ORIGINS.keys(), _UNKNOWN_ORIGIN]


class CopyButton(QPushButton):
    """Copy-style button that briefly confirms the action, keeping a stable width."""

    def __init__(self, object_name: str, parent: QWidget | None = None) -> None:
        """Create a button styled through the given QSS object name."""
        super().__init__(S.SOAP_COPY, parent)
        self.setObjectName(object_name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._idle_text = S.SOAP_COPY
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(M.SOAP_COPY_FEEDBACK_MS)
        self._timer.timeout.connect(self._reset)

    def set_idle_text(self, text: str) -> None:
        """Change the resting caption."""
        self._idle_text = text
        if not self._timer.isActive():
            self.setText(text)
        self.updateGeometry()

    def flash(self) -> None:
        """Show the confirmation caption for a short moment."""
        self.setText(S.SOAP_COPIED)
        self.setProperty("copied", "true")
        repolish(self)
        self._timer.start()

    def _reset(self) -> None:
        """Return to the resting caption."""
        self.setText(self._idle_text)
        self.setProperty("copied", "false")
        repolish(self)

    def sizeHint(self) -> QSize:
        """Reserve room for the longer of the two captions so the layout never jumps."""
        hint = super().sizeHint()
        metrics = self.fontMetrics()
        widest = max(metrics.horizontalAdvance(self._idle_text),
                     metrics.horizontalAdvance(S.SOAP_COPIED))
        extra = max(0, widest - metrics.horizontalAdvance(self.text()))
        return QSize(hint.width() + extra, hint.height())

    def minimumSizeHint(self) -> QSize:
        """Never shrink below the stable size."""
        return self.sizeHint()


class SoapPanel(QScrollArea):
    """Render editable SOAP fields and source references.

    Each of S/O/A/P is a card matching the medical-card blocks.

    Signals:
        source_clicked(int): Transcript identifier selected through a source chip.
    """

    source_clicked = Signal(int)
    sources_changed = Signal(str, object)
    plan_changed = Signal()  # doctor added/removed/typed a plan item of their own

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize an independently scrollable form."""
        super().__init__(parent)
        self.setObjectName("SoapScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.editors: dict[str, AutoHeightTextEdit] = {}
        self._section_paths: dict[str, list[str]] = {}
        self._plan_groups: dict[str, tuple[QFrame, QVBoxLayout]] = {}
        self._plan_item_widgets: dict[int, QWidget] = {}  # saved plan item rows by original index
        self._plan_item_origins: dict[int, str] = {}     # saved plan item origin key by index
        self._removed_plan: set[int] = set()             # saved doctor-added items marked for removal
        self._new_plan: list[tuple[QWidget, AutoHeightTextEdit]] = []  # not saved yet
        self._plan_box: QVBoxLayout | None = None
        self._plan_empty: QLabel | None = None
        self.setMinimumWidth(M.SESSION_COLUMN_MIN_WIDTH)
        self.set_soap({})

    def set_soap(self, soap: dict[str, Any]) -> None:
        """Replace the form, preserving contract paths for future save actions."""
        self._displayed_soap = deepcopy(soap)
        self.sources = {key: deepcopy(soap.get(key, {}).get("sources", []))
                        for key in ("subjective", "objective", "assessment")}
        scroll = self.verticalScrollBar().value()
        old = self.takeWidget()
        if old is not None:
            old.deleteLater()
        self.editors.clear()
        self._section_paths.clear()
        self._plan_groups.clear()
        self._plan_item_widgets.clear()
        self._plan_item_origins.clear()
        self._removed_plan.clear()
        self._new_plan.clear()
        body = QWidget()
        body.setObjectName("SoapBody")
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, M.SOAP_SCROLL_GUTTER, 0)
        column.setSpacing(M.SPACING)
        editable = bool(soap.get("editable", False))
        for key, heading in S.SOAP_SECTIONS:
            self._section_paths[key] = []
            card = self._card(key, heading)
            box = card.layout()
            assert isinstance(box, QVBoxLayout)
            if key == "plan":
                plan = soap.get("plan", [])
                self._plan_box = box
                for origin_key in _origin_order():
                    group_block, group_layout = self._plan_group(origin_key)
                    self._plan_groups[origin_key] = (group_block, group_layout)
                    box.addWidget(group_block)
                for index, item in enumerate(plan):
                    origin_key = _origin_key(item.get("origin"))
                    _group_block, group_layout = self._plan_groups[origin_key]
                    own = editable and origin_key == "doctor_added"
                    row, row_layout = self._plan_item_row(remove=(
                        (lambda _c=False, i=index: self._remove_saved(i)) if own else None))
                    self._editor(row_layout, f"plan[{index}].text", item.get("text", ""),
                                 editable, key, heading)
                    group_layout.addWidget(row)
                    self._plan_item_widgets[index] = row
                    self._plan_item_origins[index] = origin_key
                self._plan_empty = self._label(box, S.SESSION_EMPTY_SECTION, "Muted")
                self._refresh_plan_visibility()
                if editable:
                    add = outline_button(S.SOAP_PLAN_ADD)
                    add.clicked.connect(self._add_plan_item)
                    box.addWidget(add, alignment=Qt.AlignmentFlag.AlignLeft)
                column.addWidget(card)
                continue
            section = soap.get(key, {})
            self._editor(box, f"{key}.text", section.get("text", ""), editable, key, heading)
            if self.sources.get(key):
                sources_label = self._label(box, S.SOAP_SOURCES, "Muted")
                sources = FlowLayout()
                for source in list(self.sources[key]):
                    chip = SourceChip(source["time"], source["segment_id"])
                    chip.setToolTip(source.get("quote", ""))
                    chip.segment_clicked.connect(self.source_clicked.emit)
                    chip.set_removable(editable)
                    chip.remove_requested.connect(
                        lambda _id, k=key, src=source, c=chip, layout=sources, label=sources_label:
                        self._remove_source(k, src, c, layout, label))
                    sources.addWidget(chip)
                box.addLayout(sources)
            if key == "objective":
                chips = FlowLayout()
                for chip in section.get("chips", []):
                    title = S.METRIC_TITLES.get(chip["metric"], chip["metric"])
                    arrow = S.METRIC_ARROWS.get(chip.get("arrow"), "")
                    label = QLabel(S.METRIC_CHIP.format(title=title, arrow=arrow).strip())
                    label.setTextFormat(Qt.TextFormat.PlainText)
                    label.setObjectName("Chip")
                    label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
                    # Same encoding as the dynamics screen: rising = warning, falling = info.
                    set_variant(label, {"up": "warning", "down": "info"}.get(
                        chip.get("arrow"), "neutral"))
                    chips.addWidget(label)
                box.addLayout(chips)
                self._label(box, S.SOAP_BIOMARKER_HINT, "Muted")
            column.addWidget(card)
        column.addStretch()
        self.setWidget(body)
        QTimer.singleShot(0, lambda: self.verticalScrollBar().setValue(scroll))

    def export_data(self) -> dict[str, Any]:
        """Capture the displayed document, including local edits and source removals."""
        data = deepcopy(self._displayed_soap)
        for key, paths in self._section_paths.items():
            if key == "plan":
                continue
            data.setdefault(key, {})["text"] = self.editors[f"{key}.text"].toPlainText()
            data[key]["sources"] = deepcopy(self.sources[key])
        data["plan"] = self._plan_items()
        return data

    def _plan_items(self) -> list[dict[str, Any]]:
        """Plan preserving backend indices: saved items (minus removed) plus new ones."""
        items = []
        for index, item in enumerate(self._displayed_soap.get("plan", [])):
            if index in self._removed_plan:
                continue
            item = deepcopy(item)
            item["text"] = self.editors[f"plan[{index}].text"].toPlainText()
            items.append(item)
        for _row, editor in self._new_plan:
            text = editor.toPlainText().strip()
            if text:
                items.append({"text": text, "origin": "doctor_added"})
        return items

    def plan_edits(self) -> list[dict[str, Any]]:
        """Structural plan edits for the facade: removals (last index first), then additions."""
        edits = [{"path": f"plan[{index}].remove", "new_value": None}
                 for index in sorted(self._removed_plan, reverse=True)]
        for _row, editor in self._new_plan:
            text = editor.toPlainText().strip()
            if text:
                edits.append({"path": "plan[new]", "new_value": text})
        return edits

    def removed_plan_paths(self) -> set[str]:
        """Text paths of saved items marked for removal (their text edits must not be sent)."""
        return {f"plan[{index}].text" for index in self._removed_plan}

    def _plan_group(self, origin_key: str) -> tuple[QFrame, QVBoxLayout]:
        """Container with a single origin badge shared by all items of that origin."""
        title, variant = S.PLAN_ORIGINS.get(origin_key, (S.PLAN_UNKNOWN, "neutral"))
        block = QFrame()
        block.setObjectName("PlanItem")
        inner = QVBoxLayout(block)
        inner.setContentsMargins(*(M.SPACING,) * 4)
        inner.setSpacing(M.SPACING_SMALL * 2)
        head = QHBoxLayout()
        head.addWidget(Badge(title, variant), alignment=Qt.AlignmentFlag.AlignLeft)
        head.addStretch()
        inner.addLayout(head)
        return block, inner

    def _plan_item_row(self, remove=None) -> tuple[QWidget, QVBoxLayout]:
        """Single plan item container inside its origin group, with an optional remove action."""
        row = QWidget()
        inner = QVBoxLayout(row)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(M.SPACING_SMALL)
        if remove is not None:
            actions = QHBoxLayout()
            actions.addStretch()
            button = QPushButton(S.SOAP_PLAN_REMOVE)
            button.setObjectName("LinkButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(remove)
            actions.addWidget(button)
            inner.addLayout(actions)
        return row, inner

    def _add_plan_item(self) -> None:
        """Append an empty editable item under the doctor-added group."""
        holder: list = []
        row, inner = self._plan_item_row(
            remove=lambda _c=False: self._remove_new(holder[0]))
        editor = AutoHeightTextEdit("", True)
        editor.setPlaceholderText(S.SOAP_PLAN_NEW_PLACEHOLDER)
        editor.setAccessibleName(S.SOAP_SECTIONS[-1][1])
        editor.textChanged.connect(self.plan_changed.emit)
        inner.addWidget(editor)
        entry = (row, editor)
        holder.append(entry)
        self._new_plan.append(entry)
        _group_block, group_layout = self._plan_groups["doctor_added"]
        group_layout.addWidget(row)
        self._refresh_plan_visibility()
        editor.setFocus()
        self.plan_changed.emit()

    def _remove_new(self, entry) -> None:
        if entry in self._new_plan:
            self._new_plan.remove(entry)
            entry[0].hide()
            entry[0].deleteLater()
            self._refresh_plan_visibility()
            self.plan_changed.emit()

    def _remove_saved(self, index: int) -> None:
        self._removed_plan.add(index)
        self._plan_item_widgets[index].hide()
        self._refresh_plan_visibility()
        self.plan_changed.emit()

    def _refresh_plan_visibility(self) -> None:
        """Show only origin groups that currently have visible items."""
        visible_origins = {
            origin_key
            for index, origin_key in self._plan_item_origins.items()
            if index not in self._removed_plan
        }
        if self._new_plan:
            visible_origins.add("doctor_added")
        for origin_key, (block, _layout) in self._plan_groups.items():
            block.setVisible(origin_key in visible_origins)
        if self._plan_empty is not None:
            self._plan_empty.setVisible(not visible_origins)

    def section_text(self, key: str) -> str:
        """Return the current (possibly edited) text of one SOAP block."""
        if key == "plan":
            order = _origin_order()
            grouped = sorted(
                self._plan_items(),
                key=lambda item: order.index(_origin_key(item.get("origin"))),
            )
            texts = [item["text"].strip() for item in grouped]
            return "\n".join(S.SOAP_PLAN_LINE.format(text=text) for text in texts if text)
        paths = self._section_paths.get(key, [])
        texts = [self.editors[path].toPlainText().strip() for path in paths]
        texts = [text for text in texts if text]
        return "\n".join(texts)

    def note_text(self) -> str:
        """Return the whole note as plain text, skipping empty blocks."""
        parts = []
        for key, heading in S.SOAP_SECTIONS:
            text = self.section_text(key)
            if text:
                parts.append(f"{heading}\n{text}")
        return "\n\n".join(parts)

    def copy_section(self, key: str) -> None:
        """Copy one block to the clipboard."""
        QGuiApplication.clipboard().setText(self.section_text(key))

    def copy_note(self) -> None:
        """Copy the whole note to the clipboard."""
        QGuiApplication.clipboard().setText(self.note_text())

    def _card(self, key: str, heading: str) -> Card:
        """Create a block card with a letter badge, title and copy action."""
        card = Card()
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        box = QVBoxLayout(card)
        box.setContentsMargins(*(M.CARD_PADDING,) * 4)
        box.setSpacing(M.SPACING)
        header = QHBoxLayout()
        header.setSpacing(M.SPACING)
        letter = QLabel(key[:1].upper())
        letter.setObjectName("SoapLetter")
        letter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        letter.setFixedSize(M.SOAP_LETTER_SIZE, M.SOAP_LETTER_SIZE)
        title = QLabel(heading)
        title.setObjectName("SectionTitle")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        copy = CopyButton("SoapCopy")
        copy.setAccessibleName(S.SOAP_COPY_BLOCK.format(title=heading))
        copy.setToolTip(S.SOAP_COPY_BLOCK.format(title=heading))
        copy.clicked.connect(lambda _checked=False, k=key, b=copy: (self.copy_section(k), b.flash()))
        align = Qt.AlignmentFlag.AlignVCenter
        header.addWidget(letter, 0, align)
        header.addWidget(title, 1, align)
        header.addWidget(copy, 0, align)
        box.addLayout(header)
        return card

    def _editor(self, column: QVBoxLayout, path: str, text: str, editable: bool,
                section: str = "", heading: str = "") -> None:
        """Add an auto-height field indexed by its facade edit path."""
        editor = AutoHeightTextEdit(text, editable)
        editor.setPlaceholderText(S.SESSION_EMPTY_SECTION)
        if heading:
            editor.setAccessibleName(heading)
        self.editors[path] = editor
        if section:
            self._section_paths.setdefault(section, []).append(path)
        column.addWidget(editor)

    @staticmethod
    def _label(column: QVBoxLayout, text: str, name: str = "") -> QLabel:
        """Add wrapping plain text that cannot render transcript HTML."""
        label = QLabel(text)
        if name:
            label.setObjectName(name)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        column.addWidget(label)
        return label

    def _remove_source(self, key, source, chip, layout, label) -> None:
        if source not in self.sources[key]:
            return
        self.sources[key].remove(source)
        layout.removeWidget(chip)
        chip.hide()
        chip.deleteLater()
        label.setVisible(bool(self.sources[key]))
        layout.invalidate()
        self.sources_changed.emit(key, deepcopy(self.sources[key]))