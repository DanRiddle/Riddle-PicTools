"""Main window."""

from __future__ import annotations

import json
import os
import sys

from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, AUTHOR, PORTFOLIO_URL, REPO_URL, __version__, pipeline
from ..formats import load_plugins
from ..rename import RenameRules
from . import common, theme
from . import widgets as W


class Store:
    """Remembers settings between runs."""

    def __init__(self):
        self.q = QSettings("RiddleCoding", APP_NAME)

    def _get(self, key, default):
        raw = self.q.value(key)
        if not raw:
            return default
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return default

    def job(self) -> pipeline.JobSettings:
        return pipeline.JobSettings.from_dict(self._get("job", {}))

    def save_job(self, s: pipeline.JobSettings):
        self.q.setValue("job", json.dumps(s.to_dict()))

    def rename_rules(self) -> RenameRules:
        return RenameRules.from_dict(self._get("rename", {}))

    def save_rename_rules(self, r: RenameRules):
        self.q.setValue("rename", json.dumps(r.to_dict()))

    def journal(self):
        return [tuple(x) for x in self._get("journal", [])]

    def save_journal(self, journal):
        self.q.setValue("journal", json.dumps(journal))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME}  ·  {AUTHOR}")
        self.setWindowIcon(QIcon(theme.asset("icon.ico")))
        self.setAcceptDrops(True)
        self.resize(1360, 860)
        self.setMinimumSize(1080, 680)
        self.store = Store()
        self.queue = common.FileQueue()

        from .info_pages import AboutPage, FormatsPage
        from .process_page import ProcessPage
        from .rename_page import RenamePage

        root = QWidget(objectName="Root")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.stack = QStackedWidget()
        self.process_page = ProcessPage(self.queue, self.store)
        self.rename_page = RenamePage(self.queue, self.store)
        pages = [("process", "Process", self.process_page), ("rename", "Rename", self.rename_page),
                 ("formats", "Formats", FormatsPage()), ("about", "About", AboutPage())]
        h.addWidget(self._sidebar(pages))
        h.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        geo = self.store.q.value("geometry")
        if geo:
            self.restoreGeometry(geo)

    def _sidebar(self, pages):
        side = QFrame(objectName="Sidebar")
        side.setFixedWidth(232)
        v = QVBoxLayout(side)
        v.setContentsMargins(16, 20, 16, 18)
        v.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        dpr = self.devicePixelRatioF() or 1
        pm = QPixmap(theme.asset("logo.png")).scaled(int(44 * dpr), int(44 * dpr), Qt.AspectRatioMode.KeepAspectRatio,
                                                     Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        logo.setPixmap(pm)
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(W.label("Riddle-PicTools", "BrandTitle"))
        names.addWidget(W.label("RIDDLE CODING", "BrandSub"))
        brand.addLayout(names)
        brand.addStretch(1)
        v.addLayout(brand)
        v.addSpacing(22)
        v.addWidget(W.label("TOOLS", "SideCaption"))
        v.addSpacing(2)

        group = QButtonGroup(self)
        group.setExclusive(True)
        for i, (key, text, page) in enumerate(pages):
            if key == "formats":
                v.addSpacing(12)
                v.addWidget(W.label("INFO", "SideCaption"))
                v.addSpacing(2)
            b = QPushButton(W.dual_icon(key), "   " + text, objectName="NavButton")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setIconSize(b.iconSize().expandedTo(b.iconSize()))
            group.addButton(b, i)
            v.addWidget(b)
            self.stack.addWidget(page)
            if i == 0:
                b.setChecked(True)
        group.idClicked.connect(self.stack.setCurrentIndex)
        self.nav = group
        v.addStretch(1)

        if PORTFOLIO_URL:
            p = QPushButton(W.icon("globe", theme.GOLD_BRIGHT), "  Visit my portfolio", objectName="Portfolio")
            p.setToolTip(PORTFOLIO_URL)
            p.setCursor(Qt.CursorShape.PointingHandCursor)
            p.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(PORTFOLIO_URL)))
            v.addWidget(p)
            site = W.label(PORTFOLIO_URL.split("//")[-1].rstrip("/"), "Version")
            site.setAlignment(Qt.AlignmentFlag.AlignCenter)
            v.addWidget(site)
        v.addSpacing(6)
        gh = QPushButton(W.icon("code"), "  GitHub", objectName="Ghost")
        gh.setCursor(Qt.CursorShape.PointingHandCursor)
        gh.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))
        ver = W.label(f"v{__version__}", "Version")
        v.addLayout(W.row(gh, None, ver))
        return side

    # ---------------------------------------------------- drag and drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.queue.add(paths)
            if self.stack.currentIndex() > 1:
                self.go_to(0)

    def go_to(self, index: int):
        self.stack.setCurrentIndex(index)
        self.nav.button(index).setChecked(True)

    def closeEvent(self, e):
        if self.process_page.busy():
            if QMessageBox.question(self, "Still working", "Images are still being processed. Quit anyway?") \
                    != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            self.process_page._cancel()
        self.store.q.setValue("geometry", self.saveGeometry())
        super().closeEvent(e)


def _dark_title_bar(win):
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = int(win.winId())
        dwm = ctypes.windll.dwmapi
        on = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))      # dark mode
        color = ctypes.c_int(0x00141414)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(color), ctypes.sizeof(color))  # caption color
    except Exception:
        pass


def run(argv=None) -> int:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RiddleCoding.RiddlePicTools")
        except Exception:
            pass
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("RiddleCoding")
    app.setApplicationVersion(__version__)
    load_plugins()
    theme.apply(app)
    win = MainWindow()
    _dark_title_bar(win)
    win.show()
    if len(sys.argv) > 1 and all(os.path.exists(p) for p in sys.argv[1:]):
        win.queue.add(sys.argv[1:])  # "Open with" / drag onto the exe
    return app.exec()
