"""Process page: resize + transparency + convert, with live before/after preview."""

from __future__ import annotations

import io
import os
import threading

from PySide6.QtCore import QObject, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QFileDialog, QGridLayout,
                               QHBoxLayout, QHeaderView, QLineEdit, QMessageBox, QProgressBar,
                               QPushButton, QRadioButton, QScrollArea, QSpinBox, QSplitter,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QCheckBox)

from .. import imaging, pipeline
from ..formats import available_output_formats
from . import common, theme
from . import widgets as W

RESIZE_MODES = [
    ("fit", "Fit inside a box (keep ratio)"),
    ("percent", "Scale by percent"),
    ("long", "Longest side"),
    ("short", "Shortest side"),
    ("width", "Width (keep ratio)"),
    ("height", "Height (keep ratio)"),
    ("exact", "Exact size (stretch)"),
    ("fill", "Fill box and crop"),
    ("pad", "Fit and pad to box"),
]
PRESETS = [("Custom", None), ("4K  3840×2160", (3840, 2160)), ("Full HD  1920×1080", (1920, 1080)),
           ("HD  1280×720", (1280, 720)), ("Square 1080", (1080, 1080)), ("Square 512", (512, 512)),
           ("Icon 256", (256, 256)), ("Thumbnail 300", (300, 300))]
PREVIEW_MAX_PIXELS = 4_000_000


class _ProgressBridge(QObject):
    progress = Signal(object, object)


class RunWorker(QObject):
    progress = Signal(int, int, object)
    finished = Signal(int, list)

    def __init__(self, tasks, settings):
        super().__init__()
        self.tasks, self.settings = tasks, settings
        self.cancel = threading.Event()

    def run(self):
        done, errors = pipeline.run(self.tasks, self.settings,
                                    lambda i, n, t: self.progress.emit(i, n, t), self.cancel)
        self.finished.emit(done, errors)


class ProcessPage(QWidget):
    def __init__(self, queue: common.FileQueue, store):
        super().__init__()
        self.queue, self.store = queue, store
        self.tasks: list[pipeline.Task] = []
        self._loading = False
        self._preview_gen = 0
        self._preview_cache: tuple[str, imaging.Loaded] | None = None
        self._sizes: dict[str, tuple] = {}
        self._thread = None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)
        root.addWidget(W.label("Process images", "PageTitle"))
        root.addWidget(W.label("Resize, remove backgrounds, edit transparency and convert between formats in one go.",
                               "PageSub"))

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self._build_options())
        split.addWidget(self._build_files())
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([480, 900])
        root.addWidget(split, 1)
        root.addLayout(self._build_footer())

        self._plan_timer = QTimer(self, singleShot=True, interval=200, timeout=self.refresh_plan)
        self._preview_timer = QTimer(self, singleShot=True, interval=280, timeout=self.refresh_preview)
        queue.changed.connect(self._on_queue)
        self.load_settings(store.job())
        self._wire_changes()
        self._on_queue()

    # ------------------------------------------------------------ options
    def _build_options(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 8, 0)
        col.setSpacing(12)

        # background removal / transparency (first: it is the headline feature)
        self.tr_card = W.Card("Remove background", "Make the background transparent", toggle=True, checked=False)
        self.m_ai = QPushButton(W.icon("process", theme.TEXT), " Smart (AI)", objectName="Segment")
        self.m_color = QPushButton(W.icon("pick", theme.TEXT), " By color", objectName="Segment")
        seg = QButtonGroup(self)
        for b in (self.m_ai, self.m_color):
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            seg.addButton(b)
        seg_row = W.row(self.m_ai, self.m_color, spacing=6)
        seg_row.setStretch(0, 1); seg_row.setStretch(1, 1)
        self.tr_card.add(seg_row)
        self.method_hint = W.label("", "Hint", wrap=True)
        self.tr_card.add(self.method_hint)

        # one-time AI model download
        self.ai_box = QWidget()
        ab = QVBoxLayout(self.ai_box); ab.setContentsMargins(0, 0, 0, 0); ab.setSpacing(6)
        self.ai_msg = W.label("", "GoldLabel", wrap=True)
        self.ai_btn = QPushButton("Download AI model")
        self.ai_btn.setObjectName("Primary")
        self.ai_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ai_progress = QProgressBar(); self.ai_progress.hide()
        ab.addWidget(self.ai_msg)
        ab.addLayout(W.row(self.ai_btn, self.ai_progress))
        self.tr_card.add(self.ai_box)

        # color mode: what color
        self.color_box = QWidget()
        self.auto_color = QRadioButton("Detect automatically")
        self.pick_color = QRadioButton("This color")
        grp = QButtonGroup(self); grp.addButton(self.auto_color); grp.addButton(self.pick_color)
        self.key_color = W.ColorButton((255, 255, 255), title="Background color to remove")
        self.pick_btn = QPushButton(W.icon("pick", theme.TEXT), " Pick")
        self.pick_btn.setCheckable(True)
        self.pick_btn.setToolTip("Then click the background in the Before preview")
        self.color_box.setLayout(W.row(self.auto_color, self.pick_color, self.key_color, self.pick_btn, None))
        self.tr_card.add(self.color_box)

        self.strength = W.SliderSpin(0, 100, 50)
        self.tr_card.add(W.row(W.label("Strength", "Muted"), self.strength))
        self.tr_card.add(W.label("Raise it if some background is left. Lower it if parts of the subject disappear.",
                                 "Hint", wrap=True))
        self.trim = QCheckBox("Crop to the subject")
        self.trim_pad = QSpinBox(); self.trim_pad.setRange(0, 2000); self.trim_pad.setSuffix(" px margin")
        self.tr_card.add(W.row(self.trim, self.trim_pad, None))

        # extras, hidden until asked for
        self.more_btn = QPushButton("More options  ▸", objectName="Ghost")
        self.more_btn.setCheckable(True)
        self.tr_card.add(W.row(self.more_btn, None))
        self.more_box = QWidget()
        mb = QVBoxLayout(self.more_box); mb.setContentsMargins(0, 0, 0, 0); mb.setSpacing(8)
        self.contiguous = QCheckBox("Keep the same color inside the subject")
        self.contiguous.setToolTip("Only removes background that touches the image edges (white eyes on a white background stay white)")
        self.unmatte = QCheckBox("Clean color fringe on edges")
        mb.addWidget(self.contiguous); mb.addWidget(self.unmatte)
        self.flatten = QCheckBox("Put on a solid color instead")
        self.flatten_color = W.ColorButton((255, 255, 255), title="New background color")
        mb.addLayout(W.row(self.flatten, self.flatten_color, None))
        mb.addWidget(W.divider())
        self.opacity = W.SliderSpin(0, 100, 100, " %")
        self.clean_low = QSpinBox(); self.clean_low.setRange(0, 255)
        self.clean_high = QSpinBox(); self.clean_high.setRange(0, 255)
        og = QGridLayout(); og.setHorizontalSpacing(10)
        og.addWidget(W.label("Opacity", "Muted"), 0, 0); og.addWidget(self.opacity, 0, 1, 1, 3)
        og.addWidget(W.label("Alpha cleanup", "Muted"), 1, 0)
        og.addLayout(W.row(W.label("clear below", "Hint"), self.clean_low, W.label("solid above", "Hint"), self.clean_high, None), 1, 1, 1, 3)
        mb.addLayout(og)
        self.invert = QCheckBox("Invert transparency")
        mb.addWidget(self.invert)
        self.tr_card.add(self.more_box)
        col.addWidget(self.tr_card)

        # resize
        self.resize_card = W.Card("Resize", "Change the size of every image", toggle=True, checked=False)
        self.mode = QComboBox()
        for key, text in RESIZE_MODES:
            self.mode.addItem(text, key)
        self.resize_card.add(self.mode)
        self.preset = QComboBox()
        for text, _ in PRESETS:
            self.preset.addItem(text)
        self.w = QSpinBox(); self.w.setRange(0, 65000); self.w.setSuffix(" px")
        self.h = QSpinBox(); self.h.setRange(0, 65000); self.h.setSuffix(" px")
        self.side = QSpinBox(); self.side.setRange(1, 65000); self.side.setSuffix(" px")
        self.percent = W.SliderSpin(1, 400, 50, " %")
        self.box_row = QWidget()
        g = QGridLayout(self.box_row)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(8)
        self.w_label, self.h_label = W.label("Width", "Muted"), W.label("Height", "Muted")
        g.addWidget(self.w_label, 0, 0); g.addWidget(self.w, 0, 1)
        g.addWidget(self.h_label, 0, 2); g.addWidget(self.h, 0, 3)
        g.addWidget(W.label("Preset", "Muted"), 1, 0); g.addWidget(self.preset, 1, 1, 1, 3)
        self.box_hint = W.label("0 = no limit / keep ratio", "Hint")
        g.addWidget(self.box_hint, 2, 1, 1, 3)
        self.resize_card.add(self.box_row)
        self.side_row = QWidget(); self.side_row.setLayout(W.row(W.label("Size", "Muted"), self.side, None))
        self.resize_card.add(self.side_row)
        self.resize_card.add(self.percent)
        self.pad_color = W.ColorButton((0, 0, 0, 0), alpha=True, title="Padding color")
        self.pad_row = QWidget(); self.pad_row.setLayout(W.row(W.label("Padding color", "Muted"), self.pad_color, W.label("(transparent by default)", "Hint"), None))
        self.resize_card.add(self.pad_row)
        self.resample = QComboBox()
        for key, text in (("lanczos", "Lanczos (sharpest)"), ("bicubic", "Bicubic"), ("bilinear", "Bilinear"),
                          ("nearest", "Nearest (pixel art)")):
            self.resample.addItem(text, key)
        self.no_upscale = QCheckBox("Don't enlarge smaller images")
        self.resize_card.add(W.row(W.label("Quality", "Muted"), self.resample, stretch_last=False))
        self.resize_card.add(self.no_upscale)
        col.addWidget(self.resize_card)

        # output format
        self.fmt_card = W.Card("Output format", "Convert to another format or keep each file's own")
        self.fmt = QComboBox()
        self.fmt.addItem("Keep original format", "same")
        for f in available_output_formats():
            self.fmt.addItem(f"{f.label}  ({f.ext})", f.key)
        self.fmt_card.add(self.fmt)
        self.fmt_note = W.label("", "Hint", wrap=True)
        self.fmt_card.add(self.fmt_note)
        self.quality = W.SliderSpin(1, 100, 90)
        self.quality_row = QWidget(); self.quality_row.setLayout(W.row(W.label("Quality", "Muted"), self.quality))
        self.fmt_card.add(self.quality_row)
        self.lossless = QCheckBox("Lossless")
        self.optimize = QCheckBox("Extra compression (slower)")
        self.keep_meta = QCheckBox("Keep metadata (EXIF, color profile)")
        self.fmt_card.add(W.row(self.lossless, self.optimize, None))
        self.fmt_card.add(self.keep_meta)
        self.background = W.ColorButton((255, 255, 255), title="Background for formats without transparency")
        self.bg_row = QWidget(); self.bg_row.setLayout(W.row(W.label("Background for JPEG/BMP/PDF", "Muted"), self.background, None))
        self.fmt_card.add(self.bg_row)
        col.addWidget(self.fmt_card)

        # save to
        self.out_card = W.Card("Save to", "Originals are never changed unless you choose overwrite")
        self.loc_suffix = QRadioButton("Same folder, add to name")
        self.loc_sub = QRadioButton("Subfolder")
        self.loc_folder = QRadioButton("Another folder")
        self.loc_over = QRadioButton("Overwrite originals")
        lg = QButtonGroup(self)
        for b in (self.loc_suffix, self.loc_sub, self.loc_folder, self.loc_over):
            lg.addButton(b)
        self.suffix = QLineEdit(); self.suffix.setPlaceholderText("_edited")
        self.subfolder = QLineEdit(); self.subfolder.setPlaceholderText("edited")
        self.folder = QLineEdit(); self.folder.setPlaceholderText("Choose a folder")
        self.folder_btn = QPushButton("Browse")
        lgrid = QGridLayout(); lgrid.setHorizontalSpacing(8); lgrid.setVerticalSpacing(8)
        lgrid.addWidget(self.loc_suffix, 0, 0); lgrid.addWidget(self.suffix, 0, 1, 1, 2)
        lgrid.addWidget(self.loc_sub, 1, 0); lgrid.addWidget(self.subfolder, 1, 1, 1, 2)
        lgrid.addWidget(self.loc_folder, 2, 0); lgrid.addWidget(self.folder, 2, 1); lgrid.addWidget(self.folder_btn, 2, 2)
        lgrid.addWidget(self.loc_over, 3, 0, 1, 3)
        self.out_card.add(lgrid)
        self.replace_existing = QCheckBox("Replace output files that already exist")
        self.out_card.add(self.replace_existing)
        col.addWidget(self.out_card)

        col.addStretch(1)
        scroll.setWidget(inner)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(472)  # room for the widest row plus the scrollbar
        scroll.setMaximumWidth(592)
        self.folder_btn.clicked.connect(self._choose_folder)
        self.preset.activated.connect(self._apply_preset)
        self.pick_btn.toggled.connect(lambda on: self.before.set_picking(on))
        self.more_btn.toggled.connect(lambda *_: self._sync_visibility())
        self.ai_btn.clicked.connect(self._download_model)
        return scroll

    def _build_files(self) -> QWidget:
        panel = W.Panel()
        panel.lay.addWidget(common.SourceBar(self.queue))
        vs = QSplitter(Qt.Orientation.Vertical)
        vs.setChildrenCollapsible(False)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["File", "Size", "Saves as", "Status"])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for i, w in ((1, 105), (3, 150)):
            hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)
            self.table.setColumnWidth(i, w)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.itemSelectionChanged.connect(lambda: self._preview_timer.start())
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
        from PySide6.QtGui import QAction
        act = QAction("Remove from list", self.table)
        act.triggered.connect(self._remove_selected)
        self.table.addAction(act)
        vs.addWidget(self.table)

        prev = QWidget()
        ph = QHBoxLayout(prev); ph.setContentsMargins(0, 0, 0, 0); ph.setSpacing(10)
        self.before = W.PreviewView("Before")
        self.after = W.PreviewView("After")
        self.before.picked.connect(self._picked)
        ph.addWidget(self.before); ph.addWidget(self.after)
        vs.addWidget(prev)
        vs.setSizes([300, 320])
        panel.lay.addWidget(vs, 1)
        return panel

    def _build_footer(self):
        self.status = W.label("", "Muted")
        self.progress = QProgressBar(); self.progress.setFixedWidth(220); self.progress.hide()
        self.cancel_btn = QPushButton("Cancel"); self.cancel_btn.hide()
        self.run_btn = QPushButton("Process"); self.run_btn.setObjectName("Primary")
        self.run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn = QPushButton(W.icon("folder", theme.TEXT), " Open output"); self.open_btn.hide()
        self.run_btn.clicked.connect(self.run)
        self.cancel_btn.clicked.connect(self._cancel)
        self.open_btn.clicked.connect(self._open_output)
        return W.row(self.status, None, self.open_btn, self.progress, self.cancel_btn, self.run_btn)

    # ----------------------------------------------------------- settings
    def _wire_changes(self):
        def changed(*_):
            if not self._loading:
                self._sync_visibility()
                self._plan_timer.start()
                self._preview_timer.start()
        for w in (self.mode, self.resample, self.fmt):
            w.currentIndexChanged.connect(changed)
        for w in (self.w, self.h, self.side, self.clean_low, self.clean_high, self.trim_pad):
            w.valueChanged.connect(changed)
        for w in (self.percent, self.strength, self.opacity, self.quality):
            w.valueChanged.connect(changed)
        for w in (self.no_upscale, self.m_ai, self.m_color, self.auto_color, self.pick_color, self.contiguous,
                  self.unmatte, self.invert, self.trim, self.flatten, self.lossless, self.optimize,
                  self.keep_meta, self.loc_suffix, self.loc_sub, self.loc_folder, self.loc_over,
                  self.replace_existing):
            w.toggled.connect(changed)
        for w in (self.suffix, self.subfolder, self.folder):
            w.textChanged.connect(changed)
        for w in (self.key_color, self.flatten_color, self.background, self.pad_color):
            w.colorChanged.connect(changed)
        for c in (self.resize_card, self.tr_card):
            c.toggled.connect(changed)
        self.w.valueChanged.connect(lambda *_: self.preset.setCurrentIndex(0) if not self._loading else None)
        self.h.valueChanged.connect(lambda *_: self.preset.setCurrentIndex(0) if not self._loading else None)

    def _sync_visibility(self):
        mode = self.mode.currentData()
        self.box_row.setVisible(mode in ("fit", "exact", "fill", "pad", "width", "height"))
        self.w.setVisible(mode != "height"); self.w_label.setVisible(mode != "height")
        self.h.setVisible(mode != "width"); self.h_label.setVisible(mode != "width")
        self.box_hint.setVisible(mode in ("fit", "exact"))
        self.side_row.setVisible(mode in ("long", "short"))
        self.percent.setVisible(mode == "percent")
        self.pad_row.setVisible(mode == "pad")
        self.no_upscale.setVisible(mode not in ("fill", "pad"))
        ai_mode = self.m_ai.isChecked()
        self.method_hint.setText(
            "Finds the subject on its own. Best for photos: people, products, animals, cars." if ai_mode else
            "Removes the color around the edges. Best for logos, icons, screenshots and green screens.")
        self._sync_ai_box()
        self.color_box.setVisible(not ai_mode)
        self.contiguous.setVisible(not ai_mode)
        self.key_color.setEnabled(self.pick_color.isChecked())
        self.pick_btn.setEnabled(self.pick_color.isChecked() and not ai_mode)
        if not self.pick_btn.isEnabled():
            self.pick_btn.setChecked(False)
        self.more_box.setVisible(self.more_btn.isChecked())
        self.more_btn.setText("More options  ▾" if self.more_btn.isChecked() else "More options  ▸")
        self.trim_pad.setVisible(self.trim.isChecked())
        self.flatten_color.setEnabled(self.flatten.isChecked())
        key = self.fmt.currentData()
        fmts = {f.key: f for f in available_output_formats()}
        f = fmts.get(key)
        if f:
            self.fmt_note.setText(f.note + ("" if f.alpha else "  Transparent areas use the background color below."))
        else:
            self.fmt_note.setText("Each image is saved in its own format. Formats Riddle-PicTools can't write "
                                  "(SVG, RAW, PSD...) are saved as PNG.")
        lossy = f.lossy if f else True
        self.quality_row.setVisible(lossy)
        self.lossless.setVisible(bool(f and f.lossless_option) or key == "same")
        self.quality.setEnabled(not (self.lossless.isChecked() and self.lossless.isVisible()))
        self.bg_row.setVisible(not f or not f.alpha)
        self.suffix.setEnabled(self.loc_suffix.isChecked())
        self.subfolder.setEnabled(self.loc_sub.isChecked())
        self.folder.setEnabled(self.loc_folder.isChecked())
        self.folder_btn.setEnabled(self.loc_folder.isChecked())

    def settings(self) -> pipeline.JobSettings:
        s = pipeline.JobSettings()
        r = s.resize
        r.enabled = self.resize_card.is_on()
        r.mode = self.mode.currentData()
        r.percent, r.width, r.height, r.side = self.percent.value(), self.w.value(), self.h.value(), self.side.value()
        r.no_upscale, r.resample, r.pad_color = self.no_upscale.isChecked(), self.resample.currentData(), self.pad_color.color()
        t = s.transparency
        t.enabled = self.tr_card.is_on()
        t.remove_bg, t.auto_color, t.color = True, self.auto_color.isChecked(), self.key_color.color()
        t.method = "ai" if self.m_ai.isChecked() else "color"
        t.strength = self.strength.value()
        t.contiguous, t.unmatte = self.contiguous.isChecked(), self.unmatte.isChecked()
        t.clean_low, t.clean_high, t.opacity = self.clean_low.value(), self.clean_high.value(), self.opacity.value()
        t.invert, t.trim, t.trim_padding = self.invert.isChecked(), self.trim.isChecked(), self.trim_pad.value()
        t.flatten, t.flatten_color = self.flatten.isChecked(), self.flatten_color.color()
        o = s.output
        o.format, o.quality = self.fmt.currentData(), int(self.quality.value())
        o.lossless, o.optimize, o.keep_metadata = self.lossless.isChecked(), self.optimize.isChecked(), self.keep_meta.isChecked()
        o.background = self.background.color()
        o.location = ("suffix" if self.loc_suffix.isChecked() else "subfolder" if self.loc_sub.isChecked()
                      else "folder" if self.loc_folder.isChecked() else "overwrite")
        o.suffix = self.suffix.text() or "_edited"
        o.subfolder = self.subfolder.text().strip() or "edited"
        o.folder = self.folder.text().strip()
        o.replace_existing = self.replace_existing.isChecked()
        return s

    def load_settings(self, s: pipeline.JobSettings):
        self._loading = True
        r, t, o = s.resize, s.transparency, s.output
        self.resize_card.set_on(r.enabled)
        self.mode.setCurrentIndex(max(0, self.mode.findData(r.mode)))
        self.percent.setValue(r.percent); self.w.setValue(r.width); self.h.setValue(r.height); self.side.setValue(r.side)
        self.no_upscale.setChecked(r.no_upscale)
        self.resample.setCurrentIndex(max(0, self.resample.findData(r.resample)))
        self.pad_color.set_color(r.pad_color)
        self.tr_card.set_on(t.enabled)
        (self.m_ai if t.method == "ai" else self.m_color).setChecked(True)
        self.strength.setValue(t.strength)
        (self.auto_color if t.auto_color else self.pick_color).setChecked(True)
        self.key_color.set_color(t.color)
        self.contiguous.setChecked(t.contiguous); self.unmatte.setChecked(t.unmatte)
        self.clean_low.setValue(t.clean_low); self.clean_high.setValue(t.clean_high); self.opacity.setValue(t.opacity)
        self.invert.setChecked(t.invert); self.trim.setChecked(t.trim); self.trim_pad.setValue(t.trim_padding)
        self.flatten.setChecked(t.flatten); self.flatten_color.set_color(t.flatten_color)
        idx = self.fmt.findData(o.format)
        self.fmt.setCurrentIndex(idx if idx >= 0 else 0)
        self.quality.setValue(o.quality); self.lossless.setChecked(o.lossless); self.optimize.setChecked(o.optimize)
        self.keep_meta.setChecked(o.keep_metadata); self.background.set_color(o.background)
        {"suffix": self.loc_suffix, "subfolder": self.loc_sub, "folder": self.loc_folder,
         "overwrite": self.loc_over}.get(o.location, self.loc_suffix).setChecked(True)
        self.suffix.setText(o.suffix); self.subfolder.setText(o.subfolder); self.folder.setText(o.folder)
        self.replace_existing.setChecked(o.replace_existing)
        self._loading = False
        self._sync_visibility()

    def _apply_preset(self, idx):
        size = PRESETS[idx][1]
        if size:
            self._loading = True
            self.w.setValue(size[0]); self.h.setValue(size[1])
            self._loading = False
            if self.mode.currentData() in ("percent", "long", "short", "width", "height"):
                self.mode.setCurrentIndex(self.mode.findData("fit"))
            self._plan_timer.start(); self._preview_timer.start()

    def _choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Save processed images to")
        if d:
            self.folder.setText(d)

    # --------------------------------------------------------------- plan
    def _on_queue(self):
        s = self.settings()
        self.queue.skip_dirs = {s.output.subfolder} if s.output.location == "subfolder" else set()
        self.table.setRowCount(len(self.queue.items))
        for i, (f, base) in enumerate(self.queue.items):
            rel = os.path.relpath(f, base) if base else os.path.basename(f)
            it = QTableWidgetItem(rel)
            it.setToolTip(f)
            it.setIcon(W.icon("image", theme.TEXT_MUTED, 16))
            self.table.setItem(i, 0, it)
            size = self._sizes.get(f)
            self.table.setItem(i, 1, QTableWidgetItem(f"{size[0]} × {size[1]}" if size else "…"))
        if self.queue.items and not self.table.selectedItems():
            self.table.selectRow(0)
        self.refresh_plan()
        self._preview_timer.start()
        missing = [f for f in self.queue.files if f not in self._sizes]
        if missing:
            common.start(lambda: {f: imaging.image_size(f) for f in missing}, self._sizes_loaded)

    def _sizes_loaded(self, _tag, sizes):
        self._sizes.update({k: v for k, v in sizes.items() if v})
        index = {f: i for i, f in enumerate(self.queue.files)}
        for f, size in sizes.items():
            i = index.get(f)
            if i is not None:
                self.table.setItem(i, 1, QTableWidgetItem(f"{size[0]} × {size[1]}" if size else "unreadable"))

    def refresh_plan(self):
        if self._thread:
            return
        s = self.settings()
        self.store.save_job(s)
        self.tasks = pipeline.plan(self.queue.items, s)
        for i, t in enumerate(self.tasks):
            dst = os.path.basename(t.dst) if t.dst else "-"
            if t.ok and s.output.location == "subfolder":
                dst = os.path.join(s.output.subfolder, dst)
            item = QTableWidgetItem(dst)
            item.setToolTip(t.dst)
            self.table.setItem(i, 2, item)
            st = QTableWidgetItem("Ready" if t.ok else t.status.replace("skipped: ", "Skip: "))
            st.setForeground(Qt.GlobalColor.white if t.ok else Qt.GlobalColor.gray)
            if t.ok:
                from PySide6.QtGui import QColor
                st.setForeground(QColor(theme.GOLD))
            self.table.setItem(i, 3, st)
        ok = sum(t.ok for t in self.tasks)
        skipped = len(self.tasks) - ok
        if not self.tasks:
            self.status.setText("Add images or a folder to start. You can also drag them onto the window.")
        else:
            self.status.setText(f"{ok} to process" + (f", {skipped} skipped" if skipped else ""))
        self.run_btn.setEnabled(ok > 0)
        self.run_btn.setText(f"Process {ok} image{'s' if ok != 1 else ''}" if ok else "Process")

    def _remove_selected(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        files = [self.queue.items[r][0] for r in rows if r < len(self.queue.items)]
        self.queue.remove_files(files)

    # ------------------------------------------------------------ preview
    def _current_file(self) -> str | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if rows and rows[0].row() < len(self.queue.items):
            return self.queue.items[rows[0].row()][0]
        return self.queue.items[0][0] if self.queue.items else None

    def refresh_preview(self):
        path = self._current_file()
        if not path:
            self.before.set_message("Add images to see a preview")
            self.after.set_message("")
            return
        self._preview_gen += 1
        gen = self._preview_gen
        s = self.settings()
        cache = self._preview_cache
        self.after.set_busy(True)

        def work():
            if cache and cache[0] == path:
                loaded = cache[1]
            else:
                loaded = imaging.open_image(path, first_frame_only=True)
            orig_size = loaded.size
            src = loaded
            scale = 1.0
            if orig_size[0] * orig_size[1] > PREVIEW_MAX_PIXELS:  # keep the preview fast
                scale = (PREVIEW_MAX_PIXELS / (orig_size[0] * orig_size[1])) ** 0.5
                small = loaded.frames[0].resize((max(1, int(orig_size[0] * scale)), max(1, int(orig_size[1] * scale))),
                                                imaging.Image.Resampling.BILINEAR)
                src = imaging.Loaded([small], info=loaded.info, grayscale=loaded.grayscale)
            ps = pipeline.JobSettings.from_dict(s.to_dict())
            if scale != 1.0 and ps.resize.enabled:
                # resize relative to the downscaled copy, report the real size below
                if ps.resize.mode in ("percent",):
                    pass
                else:
                    ps.resize.width = int(ps.resize.width * scale)
                    ps.resize.height = int(ps.resize.height * scale)
                    ps.resize.side = max(1, int(ps.resize.side * scale))
            from .. import ai
            fmt = pipeline.target_format(path, s.output)
            try:
                result = pipeline.process(src, ps)
            except ai.ModelMissing as exc:
                return (path, loaded, W.pil_to_qimage(src.frames[0]), None, orig_size, None, str(exc), "", "")
            final_size = result.size
            if scale != 1.0:
                final_size = (int(round(result.size[0] / scale)), int(round(result.size[1] / scale)))
            shown = result.frames[0]
            if not fmt.alpha and imaging.has_transparency(shown):
                shown = imaging.flatten(shown, s.output.background)
            est = ""
            if scale == 1.0:
                buf = io.BytesIO()
                try:
                    imaging.encode(result, fmt, pipeline.save_options(s.output), buf)
                    est = pipeline._human(len(buf.getvalue()))
                except Exception:
                    est = ""
            try:
                src_bytes = pipeline._human(os.path.getsize(path))
            except OSError:
                src_bytes = ""
            return (path, loaded, W.pil_to_qimage(src.frames[0]), W.pil_to_qimage(shown),
                    orig_size, final_size, fmt.label, est, src_bytes)

        def done(tag, res):
            if tag != self._preview_gen:
                return
            path_, loaded, qb, qa, osz, fsz, label, est, sbytes = res
            self._preview_cache = (path_, loaded)
            self.before.set_image(qb, f"{osz[0]} × {osz[1]}" + (f"  ·  {sbytes}" if sbytes else ""))
            if qa is None:  # AI model not downloaded yet
                self.after.set_message("Download the AI model to see the result")
                return
            self.after.set_image(qa, f"{fsz[0]} × {fsz[1]}  ·  {label}" + (f"  ·  {est}" if est else ""))

        def failed(tag, msg):
            if tag == self._preview_gen:
                self.before.set_message("Can't preview this file")
                self.after.set_message(msg[:120])

        common.start(work, done, failed, tag=gen)

    def _picked(self, x, y):
        if not self._preview_cache:
            return
        img = self.before._img
        c = img.pixelColor(x, y)
        self.key_color.set_color((c.red(), c.green(), c.blue()))
        self.m_color.setChecked(True)
        self.pick_color.setChecked(True)
        self.pick_btn.setChecked(False)

    # ---------------------------------------------------------------- run
    def run(self):
        self.refresh_plan()
        ok = [t for t in self.tasks if t.ok]
        if not ok:
            return
        s = self.settings()
        if s.output.location == "overwrite":
            if QMessageBox.warning(self, "Overwrite originals",
                                   f"{len(ok)} original file(s) will be replaced. This cannot be undone.\n\nContinue?",
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
                return
        if s.output.location == "folder" and not s.output.folder:
            QMessageBox.information(self, "Choose a folder", "Pick the folder to save into first.")
            return
        self._set_running(True)
        self.progress.setRange(0, len(ok)); self.progress.setValue(0)
        self._row_of = {id(t): i for i, t in enumerate(self.tasks)}
        self._thread = QThread(self)
        self._worker = RunWorker(self.tasks, s)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._thread.start()

    def _set_running(self, on: bool):
        self.run_btn.setEnabled(not on)
        self.progress.setVisible(on)
        self.cancel_btn.setVisible(on)
        self.open_btn.hide()

    def _cancel(self):
        if self._worker:
            self._worker.cancel.set()
            self.status.setText("Cancelling...")

    def _on_progress(self, i, n, task):
        self.progress.setValue(i)
        self.status.setText(f"Processing {i} / {n}")
        row = self._row_of.get(id(task))
        if row is not None:
            from PySide6.QtGui import QColor
            it = QTableWidgetItem(task.result.capitalize())
            it.setForeground(QColor(theme.ERROR if task.result.startswith("error") else theme.OK))
            it.setToolTip(task.result)
            self.table.setItem(row, 3, it)

    def _on_finished(self, done, errors):
        self._thread.quit(); self._thread.wait()
        self._thread = None
        self._set_running(False)
        self._last_output = next((t.dst for t in self.tasks if t.result.startswith("done")), None)
        self.open_btn.setVisible(bool(self._last_output))
        self._sizes.clear()
        self._preview_cache = None
        msg = f"Processed {done} image{'s' if done != 1 else ''}."
        self.status.setText(msg + (f" {len(errors)} failed." if errors else ""))
        if errors:
            QMessageBox.warning(self, "Done with errors", msg + "\n\nErrors:\n" + "\n".join(errors[:15]))
        s = self.settings()
        if s.output.location == "subfolder":
            self.queue.skip_dirs = {s.output.subfolder}
        QTimer.singleShot(1500, self._after_run_refresh)

    def _after_run_refresh(self):
        if not self._thread:
            # keep the results visible, just refresh what would happen next time
            self.run_btn.setEnabled(True)

    def _open_output(self):
        if getattr(self, "_last_output", None):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self._last_output)))

    # --------------------------------------------------------- AI model
    def _sync_ai_box(self):
        from .. import ai
        show = self.m_ai.isChecked() and not ai.ready()
        self.ai_box.setVisible(show or self.ai_progress.isVisible())
        if not ai.runtime_available():
            self.ai_msg.setText("Smart mode needs the onnxruntime library. Run Start.bat again to install it.")
            self.ai_btn.hide()
        elif show and not self.ai_progress.isVisible():
            self.ai_msg.setText(f"Smart mode needs a one-time download of the AI model ({ai.MODEL_MB} MB). "
                                "After that it works offline.")
            self.ai_btn.show()

    def _download_model(self):
        from .. import ai
        if getattr(self, "_dl_cancel", None):  # second click = cancel
            self._dl_cancel.set()
            return
        self._dl_cancel = threading.Event()
        self.ai_btn.setText("Cancel")
        self.ai_btn.setObjectName("")
        self.ai_btn.style().unpolish(self.ai_btn); self.ai_btn.style().polish(self.ai_btn)
        self.ai_progress.setRange(0, 100); self.ai_progress.setValue(0); self.ai_progress.show()
        self.ai_msg.setText("Downloading the AI model...")
        bridge = _ProgressBridge(self)
        bridge.progress.connect(lambda d, t: (self.ai_progress.setValue(int(d * 100 / t) if t else 0),
                                              self.ai_msg.setText(f"Downloading the AI model... {d // 1048576} / {t // 1048576} MB")))
        cancel = self._dl_cancel

        def work():
            return ai.download(lambda d, t: bridge.progress.emit(d, t), cancel)

        def finish(ok, msg=""):
            self._dl_cancel = None
            self.ai_btn.setText("Download AI model")
            self.ai_btn.setObjectName("Primary")
            self.ai_btn.style().unpolish(self.ai_btn); self.ai_btn.style().polish(self.ai_btn)
            self.ai_progress.hide()
            if not ok and "cancelled" not in msg:
                QMessageBox.warning(self, "Download failed", f"The AI model could not be downloaded:\n{msg}")
            self._sync_visibility()
            self.refresh_plan()
            self._preview_timer.start()

        common.start(work, lambda *_: finish(True), lambda _t, m: finish(False, m))

    def busy(self) -> bool:
        return self._thread is not None
