"""Main window: sidebar + screen stack + Toast."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from src.app.ui import metrics, strings
from src.app.ui.qt_helpers import set_active
from src.app.ui.router import Route, Router
from src.app.ui.screens.add_session import AddSessionScreen
from src.app.ui.screens.dynamics import DynamicsScreen
from src.app.ui.screens.medical_card import MedicalCardScreen
from src.app.ui.screens.new_patient import NewPatientScreen
from src.app.ui.screens.patient_profile import PatientProfileScreen
from src.app.ui.screens.patients import PatientsScreen
from src.app.ui.screens.placeholder import PlaceholderScreen
from src.app.ui.screens.session import SessionScreen
from src.app.ui.screens.settings import SettingsScreen
from src.app.ui.widgets.toast import Toast

# Which menu item to highlight for each screen (everything else belongs to "Patients")
_NAV_GROUP = {Route.ARCHIVE: Route.ARCHIVE, Route.SETTINGS: Route.SETTINGS}


class MainWindow(QMainWindow):
    def __init__(self, facade) -> None:
        super().__init__()
        self.facade = facade
        self.setWindowTitle(strings.APP_NAME)
        self.setMinimumSize(metrics.WINDOW_MIN_WIDTH, metrics.WINDOW_MIN_HEIGHT)

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(central)

        self._nav_buttons: dict[Route, QPushButton] = {}
        root.addWidget(self._build_sidebar())

        content = QWidget()
        content.setObjectName("ContentArea")
        content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        self._activity = QPushButton()
        self._activity.setObjectName("OutlineButton")
        self._activity.setProperty("flatTop", True)
        self._activity.clicked.connect(self._open_active)
        self._activity.hide()
        content_layout.addWidget(self._activity)
        content_layout.addWidget(self.stack)
        root.addWidget(content, stretch=1)

        self.router = Router(self.stack, self)
        self.router.resolve_params = self._resolve_params
        self._register_routes()
        self.router.route_changed.connect(self._on_route_changed)

        self.toast = Toast(self)
        self.router.go_root(Route.PATIENTS)

    # ---- sidebar ----
    def _build_sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        side.setFixedWidth(metrics.SIDEBAR_WIDTH)
        col = QVBoxLayout(side)
        col.setContentsMargins(*(metrics.SIDEBAR_PADDING,) * 4)
        col.setSpacing(metrics.SPACING_SMALL)

        brand = QWidget()
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(4, 0, 4, 0)
        brand_layout.setSpacing(metrics.SPACING_SMALL)

        logo_mark = QLabel()
        logo_size = 40
        logo_mark.setFixedSize(logo_size, logo_size)
        device_pixel_ratio = self.devicePixelRatioF()
        logo_pixmap = QPixmap(
            str(Path(__file__).resolve().parent / "assets" / "square_logo.png")
        ).scaled(
            QSize(
                round(logo_size * device_pixel_ratio),
                round(logo_size * device_pixel_ratio),
            ),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        logo_pixmap.setDevicePixelRatio(device_pixel_ratio)
        logo_mark.setPixmap(logo_pixmap)
        logo_mark.setAccessibleName(f"{strings.APP_NAME} logo")
        brand_layout.addWidget(logo_mark)

        logo = QLabel(strings.APP_NAME)
        logo.setObjectName("Logo")
        brand_layout.addWidget(logo)
        col.addWidget(brand)
        col.addSpacing(metrics.SPACING)

        for route, text in ((Route.PATIENTS, strings.NAV_PATIENTS),
                            (Route.ARCHIVE, strings.NAV_ARCHIVE),
                            (Route.SETTINGS, strings.NAV_SETTINGS)):
            btn = QPushButton(text)
            btn.setObjectName("SidebarButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, r=route: self.router.go_root(r))
            self._nav_buttons[route] = btn
            col.addWidget(btn)

        col.addStretch(1)
        note = QLabel(strings.LOCAL_DATA_NOTE)
        note.setObjectName("SidebarNote")
        note.setWordWrap(True)
        col.addWidget(note)
        return side

    # ---- routes ----
    def _register_routes(self) -> None:
        """All screens are registered once. Developers should edit only their
        screens/<name>/screen.py and not return here."""
        f, r = self.facade, self.router
        screens = {
            Route.PATIENTS: PatientsScreen,
            Route.PATIENT_PROFILE: PatientProfileScreen,
            Route.NEW_PATIENT: NewPatientScreen,
            Route.ADD_SESSION: AddSessionScreen,
            Route.SESSION: SessionScreen,
            Route.MEDICAL_CARD: MedicalCardScreen,
            Route.DYNAMICS: DynamicsScreen,
            Route.SETTINGS: SettingsScreen,
        }
        for route, screen_cls in screens.items():
            self.router.register(route, lambda cls=screen_cls: cls(f, r))
        self.router.register(
            Route.ARCHIVE,
            lambda: PlaceholderScreen(strings.ARCHIVE_TITLE, f, r, show_back=False),
        )

    def set_processing_notice(self, session):
        self._activity.setVisible(session is not None)
        self._activity.setText(strings.ADD_ACTIVE.format(session=session or ""))

    def _open_active(self):
        page = self.router.screen(Route.ADD_SESSION)
        if self.router.current_route != Route.ADD_SESSION and page and page.is_processing():
            self.router.go(Route.ADD_SESSION, **page.active_route())

    def _resolve_params(self, route, params):
        page = self.router.screen(Route.ADD_SESSION)
        if route == Route.ADD_SESSION and page and page.is_processing():
            active = page.active_route()
            if (params.get("patient_id") != active["patient_id"] or
                    params.get("session_id") not in (None, active.get("session_id"))):
                self.toast.show_message(strings.ADD_BUSY)
                return None
            return active
        return params

    def closeEvent(self, event):
        page = self.router.screen(Route.ADD_SESSION)
        if page and page.is_processing():
            event.ignore()
            self.toast.show_message(strings.ADD_WAIT_CLOSE)
            return
        super().closeEvent(event)

    def _on_route_changed(self, route: Route, _params: dict) -> None:
        active = _NAV_GROUP.get(route, Route.PATIENTS)
        for nav_route, btn in self._nav_buttons.items():
            set_active(btn, nav_route == active)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.reposition()