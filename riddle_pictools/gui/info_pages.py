"""Formats and About pages."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, AUTHOR, PORTFOLIO_URL, REPO_URL, __version__
from ..formats import available_output_formats, load_plugins, read_format_table
from . import theme
from . import widgets as W


def _table(headers, rows, stretch_col):
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    t.verticalHeader().setDefaultSectionSize(30)
    for r, cells in enumerate(rows):
        for c, val in enumerate(cells):
            it = QTableWidgetItem(str(val))
            if val == "Yes":
                it.setForeground(QColor(theme.GOLD))
            elif val == "No":
                it.setForeground(QColor("#6A6A70"))
            t.setItem(r, c, it)
    hh = t.horizontalHeader()
    for c in range(len(headers)):
        hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Stretch if c == stretch_col
                                else QHeaderView.ResizeMode.ResizeToContents)
    return t


class FormatsPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)
        root.addWidget(W.label("Supported formats", "PageTitle"))
        reads = read_format_table()
        writes = available_output_formats()
        n_ext = sum(len(e.split()) for _, e in reads)
        root.addWidget(W.label(f"Opens {len(reads)} formats ({n_ext} file extensions) and saves {len(writes)}.",
                               "PageSub"))
        plugins = load_plugins()
        chips = QHBoxLayout()
        chips.setSpacing(8)
        for key, name in (("heif", "HEIC / HEIF"), ("avif", "AVIF"), ("jxl", "JPEG XL"), ("raw", "Camera RAW"),
                          ("svg", "SVG")):
            on = plugins.get(key)
            lb = QLabel(("●  " if on else "○  ") + name + ("" if on else "  (not installed)"))
            lb.setStyleSheet(f"padding: 5px 10px; border-radius: 6px; border: 1px solid {theme.BORDER};"
                             f"color: {theme.GOLD_BRIGHT if on else theme.TEXT_MUTED};")
            chips.addWidget(lb)
        chips.addStretch(1)
        root.addLayout(chips)
        tabs = QTabWidget()
        w_rows = [(f.label, " ".join((f.ext,) + f.extra_exts), "Yes" if f.alpha else "No",
                   "Yes" if f.animated else "No", "Yes" if f.lossy else "No", f.note) for f in writes]
        tabs.addTab(_table(["Format", "Extension", "Transparency", "Animation", "Quality", "Notes"], w_rows, 5),
                    "Save as")
        tabs.addTab(_table(["Format", "Extensions"], reads, 1), "Open")
        panel = W.Panel()
        panel.lay.addWidget(tabs)
        root.addWidget(panel, 1)


class AboutPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.addStretch(1)
        panel = W.Panel(margins=(40, 36, 40, 36), spacing=14)
        panel.setMaximumWidth(620)
        logo = QLabel()
        pm = QPixmap(theme.asset("logo.png"))
        dpr = self.devicePixelRatioF() or 1
        pm = pm.scaled(int(112 * dpr), int(112 * dpr), Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        logo.setPixmap(pm)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        panel.lay.addWidget(logo)
        t = W.label(APP_NAME, "PageTitle"); t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        panel.lay.addWidget(t)
        s = W.label(f"BY {AUTHOR.upper()}  ·  VERSION {__version__}", "BrandSub"); s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        panel.lay.addWidget(s)
        d = W.label("Free batch image tool: rename, resize, convert between 30+ formats, remove backgrounds and "
                    "edit transparency. Fast, private and offline: your images never leave your computer.",
                    "PageSub", wrap=True)
        d.setAlignment(Qt.AlignmentFlag.AlignCenter)
        panel.lay.addWidget(d)
        btns = QHBoxLayout()
        btns.addStretch(1)
        if PORTFOLIO_URL:
            p = QPushButton(W.icon("globe", "#120D05"), "  Visit riddlecoding.com")
            p.setObjectName("Primary")
            p.setCursor(Qt.CursorShape.PointingHandCursor)
            p.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(PORTFOLIO_URL)))
            btns.addWidget(p)
        g = QPushButton(W.icon("code", theme.TEXT), "  Source on GitHub")
        g.setCursor(Qt.CursorShape.PointingHandCursor)
        g.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))
        btns.addWidget(g)
        i = QPushButton("Report a problem")
        i.setObjectName("Ghost")
        i.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO_URL + "/issues")))
        btns.addWidget(i)
        btns.addStretch(1)
        panel.lay.addSpacing(6)
        panel.lay.addLayout(btns)
        panel.lay.addSpacing(6)
        f = W.label("MIT License. Built with Python, Qt (PySide6), Pillow, pillow-heif, NumPy, SciPy and ONNX Runtime. Smart background removal uses the IS-Net model (Apache 2.0). "
                    "Inter typeface under the SIL Open Font License.", "Hint", wrap=True)
        f.setAlignment(Qt.AlignmentFlag.AlignCenter)
        panel.lay.addWidget(f)
        h = QHBoxLayout()
        h.addStretch(1)
        h.addWidget(panel)
        h.addStretch(1)
        root.addLayout(h)
        root.addStretch(2)
