"""Application authentication: create a password (first launch), log in, or reset with a key.

Facade methods used by this screen:
- get_auth_state() -> {"password_set": bool, "locked_seconds": int}
- set_password(password) -> recovery_key
- verify_password(password) -> None           (FacadeError if the password is incorrect)
- reset_password(recovery_key, new_password) -> new recovery_key

Usage (main.py):
    if not authenticate(facade):      # False: the window was closed without logging in
        return 0

Esc does not close the window; closing it without logging in exits the application.
"""
from __future__ import annotations

from enum import IntEnum

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from src.app.ui import metrics, strings
from src.app.ui.screens.auth.key_page import RecoveryKeyPage
from src.app.ui.widgets.buttons import outline_button, primary_button
from src.app.ui.widgets.form_field import FormField
from src.app.workers.facade_worker import run_async


class _Page(IntEnum):
    LOADING = 0
    CREATE = 1
    LOGIN = 2
    RESET = 3
    KEY = 4


def _password_edit() -> QLineEdit:
    edit = QLineEdit()
    edit.setEchoMode(QLineEdit.EchoMode.Password)
    edit.setMaxLength(metrics.AUTH_MAX_PASSWORD_LEN)
    return edit


def _title(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("ScreenTitle")
    label.setWordWrap(True)
    return label


def _subtitle(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Subtitle")
    label.setWordWrap(True)
    return label


class AuthDialog(QDialog):
    def __init__(self, facade, parent=None) -> None:
        super().__init__(parent)
        self.facade = facade
        self.setObjectName("AuthDialog")
        self.setWindowTitle(strings.APP_NAME)
        self.setModal(True)
        self.setFixedWidth(metrics.AUTH_DIALOG_WIDTH)  # _fit() sets the size from here on.
        self._busy = False
        self._closed = False        # Do not recalculate the size after the dialog closes.
        self._fit_pending = False   # At most one deferred recalculation, not a queue.
        self._fitting = False
        self._lock_left = 0
        self._lock_timer = QTimer(self)
        self._lock_timer.setInterval(1000)
        self._lock_timer.timeout.connect(self._tick_lock)

        root = QVBoxLayout(self)
        root.setContentsMargins(*(metrics.AUTH_DIALOG_PADDING,) * 4)
        root.setSpacing(metrics.SPACING)
        self._brand = QLabel(strings.APP_NAME)
        self._brand.setObjectName("AuthBrand")
        root.addWidget(self._brand)
        self._root = root
        self._stack = QStackedWidget()
        root.addWidget(self._stack)

        self._key_page = RecoveryKeyPage()
        self._key_page.confirmed.connect(self._finish)
        for widget in (QWidget(), self._build_create(), self._build_login(),
                       self._build_reset(), self._key_page):
            self._stack.addWidget(widget)
            widget.installEventFilter(self)
        self._key_page.resized.connect(self._fit_later)
        # Any change to field or error text can change the page height.
        for edit in self.findChildren(QLineEdit):
            edit.textChanged.connect(self._fit_later)
            edit.editingFinished.connect(self._fit_later)
        self._show(_Page.LOADING)
        QTimer.singleShot(0, self._load_state)

    # ------------------------------------------------------------ pages
    def _build_create(self) -> QWidget:
        page, col = QWidget(), QVBoxLayout()
        page.setLayout(col)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(metrics.SPACING)
        col.addWidget(_title(strings.AUTH_CREATE_TITLE))
        col.addWidget(_subtitle(strings.AUTH_CREATE_SUBTITLE))
        self._new_pw = _password_edit()
        self._new_pw2 = _password_edit()
        self._new_pw.setPlaceholderText(strings.AUTH_PASSWORD_HINT)
        self._create_fields = [
            FormField(strings.AUTH_PASSWORD_LABEL, self._new_pw, lambda: self._pw_error(self._new_pw)),
            FormField(strings.AUTH_CONFIRM_LABEL, self._new_pw2,
                      lambda: self._confirm_error(self._new_pw, self._new_pw2)),
        ]
        for field in self._create_fields:
            field.changed.connect(self._refresh_create)
            col.addWidget(field)
        col.addWidget(self._show_toggle(self._new_pw, self._new_pw2))
        self._create_error = self._error_label(col)
        self._create_btn = primary_button(strings.AUTH_CREATE_BUTTON)
        self._create_btn.setEnabled(False)
        self._create_btn.clicked.connect(self._on_create)
        col.addWidget(self._create_btn)
        return page

    def _build_login(self) -> QWidget:
        page, col = QWidget(), QVBoxLayout()
        page.setLayout(col)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(metrics.SPACING)
        col.addWidget(_title(strings.AUTH_LOGIN_TITLE))
        col.addWidget(_subtitle(strings.AUTH_LOGIN_SUBTITLE))
        self._login_pw = _password_edit()
        self._login_pw.returnPressed.connect(self._on_login)
        label = QLabel(strings.AUTH_PASSWORD_LABEL)
        col.addWidget(label)
        col.addWidget(self._login_pw)
        col.addWidget(self._show_toggle(self._login_pw))
        self._login_error = self._error_label(col)
        self._login_btn = primary_button(strings.AUTH_LOGIN_BUTTON)
        self._login_btn.clicked.connect(self._on_login)
        col.addWidget(self._login_btn)
        forgot = QPushButton(strings.AUTH_FORGOT)
        forgot.setObjectName("LinkButton")
        forgot.setCursor(Qt.CursorShape.PointingHandCursor)
        forgot.clicked.connect(lambda: self._show(_Page.RESET))
        col.addWidget(forgot, alignment=Qt.AlignmentFlag.AlignLeft)
        return page

    def _build_reset(self) -> QWidget:
        page, col = QWidget(), QVBoxLayout()
        page.setLayout(col)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(metrics.SPACING)
        col.addWidget(_title(strings.AUTH_RESET_TITLE))
        col.addWidget(_subtitle(strings.AUTH_RESET_SUBTITLE))
        self._reset_key = QLineEdit()
        self._reset_key.setPlaceholderText(strings.AUTH_RECOVERY_PLACEHOLDER)
        self._reset_pw = _password_edit()
        self._reset_pw2 = _password_edit()
        self._reset_fields = [
            FormField(strings.AUTH_RECOVERY_LABEL, self._reset_key,
                      lambda: None if self._reset_key.text().strip() else strings.AUTH_RECOVERY_REQUIRED),
            FormField(strings.AUTH_NEW_PASSWORD_LABEL, self._reset_pw, lambda: self._pw_error(self._reset_pw)),
            FormField(strings.AUTH_CONFIRM_LABEL, self._reset_pw2,
                      lambda: self._confirm_error(self._reset_pw, self._reset_pw2)),
        ]
        for field in self._reset_fields:
            field.changed.connect(self._refresh_reset)
            col.addWidget(field)
        col.addWidget(self._show_toggle(self._reset_pw, self._reset_pw2))
        self._reset_error = self._error_label(col)
        self._reset_btn = primary_button(strings.AUTH_RESET_BUTTON)
        self._reset_btn.setEnabled(False)
        self._reset_btn.clicked.connect(self._on_reset)
        back = outline_button(strings.AUTH_BACK)
        back.clicked.connect(lambda: self._show(_Page.LOGIN))
        col.addWidget(self._reset_btn)
        col.addSpacing(metrics.AUTH_BUTTON_GAP)  # Fixed gap: the buttons must not touch.
        col.addWidget(back)
        return page

    def _error_label(self, layout: QVBoxLayout) -> QLabel:
        label = QLabel()
        label.setObjectName("ErrorText")
        label.setWordWrap(True)
        label.hide()
        layout.addWidget(label)
        return label

    @staticmethod
    def _show_toggle(*edits: QLineEdit) -> QCheckBox:
        box = QCheckBox(strings.AUTH_SHOW_PASSWORD)
        box.setMinimumHeight(metrics.CHECKBOX_MIN_HEIGHT)
        box.toggled.connect(lambda on: [e.setEchoMode(
            QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password) for e in edits])
        return box

    # ------------------------------------------------------------ validation
    @staticmethod
    def _pw_error(edit: QLineEdit) -> str | None:
        if len(edit.text()) < metrics.AUTH_MIN_PASSWORD_LEN:
            return strings.AUTH_TOO_SHORT.format(count=metrics.AUTH_MIN_PASSWORD_LEN)
        return strings.AUTH_ONLY_SPACES if not edit.text().strip() else None

    @staticmethod
    def _confirm_error(first: QLineEdit, second: QLineEdit) -> str | None:
        return None if first.text() == second.text() else strings.AUTH_MISMATCH

    def _refresh_create(self) -> None:
        for field in self._create_fields:
            field.refresh()
        self._create_btn.setEnabled(not self._busy and not any(f.error() for f in self._create_fields)
                                    and bool(self._new_pw2.text()))

    def _refresh_reset(self) -> None:
        for field in self._reset_fields:
            field.refresh()
        self._reset_btn.setEnabled(not self._busy and not any(f.error() for f in self._reset_fields))

    # ------------------------------------------------------------ navigation
    def _show(self, page: _Page) -> None:
        self._stack.setCurrentIndex(int(page))
        default = {_Page.CREATE: "_create_btn", _Page.LOGIN: "_login_btn",
                   _Page.RESET: "_reset_btn"}.get(page)
        button = self._key_page.default_button() if page == _Page.KEY else getattr(self, default or "", None)
        if button is not None:
            button.setDefault(True)
        focus = {_Page.CREATE: "_new_pw", _Page.LOGIN: "_login_pw", _Page.RESET: "_reset_key"}.get(page)
        if focus:
            getattr(self, focus).setFocus()
        self._fit()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 (Qt API)
        # Any page content change (error text appears or disappears) requires a size recalculation.
        if (event.type() == QEvent.Type.LayoutRequest and not self._fitting
                and obj is self._stack.currentWidget()):
            self._fit_later()
        return super().eventFilter(obj, event)

    def showEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().showEvent(event)
        self._fit_later()

    def _fit_later(self, *_args) -> None:
        if self._closed or self._fit_pending:
            return
        self._fit_pending = True
        QTimer.singleShot(0, self._fit)

    def done(self, result: int) -> None:
        # Without this, deferred recalculations would continue after login and slow down the main window.
        self._closed = True
        super().done(result)

    def _fit(self) -> None:
        """The window matches the current page size and cannot be resized.

        QStackedWidget cannot calculate the height of wrapped text (lines would be clipped),
        so calculate the page height here at a fixed width and set it on the window.
        """
        self._fit_pending = False
        if self._closed or self._fitting:
            return
        self._fitting = True
        try:
            self._fit_now()
        finally:
            self._fitting = False

    def _fit_now(self) -> None:
        width = metrics.AUTH_DIALOG_WIDTH - 2 * metrics.AUTH_DIALOG_PADDING
        page = self._stack.currentWidget()
        inner = page.layout()
        if inner is None:
            height = metrics.AUTH_LOADING_HEIGHT
        else:
            # Button and field sizes depend on QSS (padding, borders), so calculate only after polish.
            page.ensurePolished()
            for child in page.findChildren(QWidget):
                child.ensurePolished()
            inner.activate()
            height = max(inner.sizeHint().height(), inner.minimumSize().height())
            if inner.hasHeightForWidth():
                height = max(height, inner.totalHeightForWidth(width),
                             inner.minimumHeightForWidth(width))
        total = (2 * metrics.AUTH_DIALOG_PADDING + self._brand.sizeHint().height()
                 + self._root.spacing() + height)
        if self._stack.height() != height or self.height() != total:  # Avoid unnecessary layout events.
            self._stack.setFixedHeight(height)
            self.setFixedSize(metrics.AUTH_DIALOG_WIDTH, total)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.key() == Qt.Key.Key_Escape:
            event.ignore()  # Esc must not close the login window.
            return
        super().keyPressEvent(event)

    def reject(self) -> None:
        # Do not close the key page: the password is set, and the recovery key must be saved.
        if self._stack.currentIndex() == int(_Page.KEY):
            return
        super().reject()

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._login_btn.setEnabled(not busy and self._lock_left == 0)
        self._refresh_create()
        self._refresh_reset()

    def _fail(self, label: QLabel, exc: BaseException) -> None:
        label.setText(str(exc) or strings.ERROR_GENERIC)
        label.show()
        self._set_busy(False)
        self._fit_later()

    # ------------------------------------------------------------ actions
    def _load_state(self) -> None:
        run_async(self.facade.get_auth_state, owner=self, on_success=self._on_state,
                  on_error=self._on_state_error)

    def _on_state(self, state: dict) -> None:
        if not state["password_set"]:
            self._show(_Page.CREATE)
            return
        self._show(_Page.LOGIN)
        self._start_lock(int(state.get("locked_seconds") or 0))

    def _on_state_error(self, exc: BaseException) -> None:
        QMessageBox.critical(self, strings.APP_NAME, str(exc) or strings.ERROR_GENERIC)
        self.reject()

    def _on_create(self) -> None:
        if self._create_btn.isEnabled():
            self._create_error.hide()
            self._set_busy(True)
            run_async(self.facade.set_password, self._new_pw.text(), owner=self,
                      on_success=self._show_new_key,
                      on_error=lambda exc: self._fail(self._create_error, exc))

    def _on_login(self) -> None:
        if self._busy or self._lock_left:
            return
        if not self._login_pw.text():
            self._login_error.setText(strings.AUTH_FIELD_EMPTY)
            self._login_error.show()
            self._fit_later()
            return
        self._login_error.hide()
        self._set_busy(True)
        run_async(self.facade.verify_password, self._login_pw.text(), owner=self,
                  on_success=lambda _r: self._finish(), on_error=self._on_login_failed)

    def _on_login_failed(self, exc: BaseException) -> None:
        self._login_pw.clear()
        self._fail(self._login_error, exc)
        self._login_pw.setFocus()
        # The facade knows how long to wait (the attempt counter persists across launches).
        run_async(self.facade.get_auth_state, owner=self,
                  on_success=lambda s: self._start_lock(int(s.get("locked_seconds") or 0)),
                  on_error=lambda _e: None)

    def _on_reset(self) -> None:
        if self._reset_btn.isEnabled():
            self._reset_error.hide()
            self._set_busy(True)
            run_async(self.facade.reset_password, self._reset_key.text(), self._reset_pw.text(),
                      owner=self, on_success=self._show_new_key,
                      on_error=lambda exc: self._fail(self._reset_error, exc))

    def _show_new_key(self, key: str) -> None:
        self._set_busy(False)
        for edit in (self._new_pw, self._new_pw2, self._reset_pw, self._reset_pw2,
                     self._reset_key, self._login_pw):
            edit.clear()
        self._key_page.set_key(key)
        self._show(_Page.KEY)

    def _finish(self) -> None:
        self._key_page.clear_key()
        self.accept()

    # ------------------------------------------------------------ lockout after failed attempts
    def _start_lock(self, seconds: int) -> None:
        self._lock_left = max(seconds, 0)
        if self._lock_left:
            self._login_btn.setEnabled(False)
            self._login_error.setText(strings.AUTH_LOCKED_FMT.format(seconds=self._lock_left))
            self._login_error.show()
            self._lock_timer.start()
            self._fit_later()

    def _tick_lock(self) -> None:
        self._lock_left -= 1
        if self._lock_left <= 0:
            self._lock_timer.stop()
            self._lock_left = 0
            self._login_error.hide()
            self._login_btn.setEnabled(not self._busy)
            self._fit_later()
        else:
            self._login_error.setText(strings.AUTH_LOCKED_FMT.format(seconds=self._lock_left))


def authenticate(facade) -> bool:
    """Show the login window; True if the doctor logged in (False if the window was closed)."""
    return AuthDialog(facade).exec() == QDialog.DialogCode.Accepted
