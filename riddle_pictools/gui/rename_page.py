"""Rename page: rule-based batch renaming with live preview and undo."""

from __future__ import annotations

import os
import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QGridLayout, QHeaderView, QLineEdit,
                               QMessageBox, QPushButton, QScrollArea, QSpinBox, QSplitter, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ..rename import RenameRules, apply_renames, plan_renames, undo
from . import common, theme
from . import widgets as W


class RenamePage(QWidget):
    def __init__(self, queue: common.FileQueue, store):
        super().__init__()
        self.queue, self.store = queue, store
        self.plans = []
        self._loading = False

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)
        root.addWidget(W.label("Rename images", "PageTitle"))
        root.addWidget(W.label("Remove or replace text, add prefixes, fix case and number files. "
                               "Nothing changes until you click Rename, and you can undo it.", "PageSub"))
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self._build_options())
        split.addWidget(self._build_table())
        split.setSizes([400, 900])
        root.addWidget(split, 1)

        self.status = W.label("", "Muted")
        self.undo_btn = QPushButton(W.icon("undo", theme.TEXT), " Undo last rename")
        self.go = QPushButton("Rename")
        self.go.setObjectName("Primary")
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        root.addLayout(W.row(self.status, None, self.undo_btn, self.go))
        self.go.clicked.connect(self.do_rename)
        self.undo_btn.clicked.connect(self.do_undo)

        self._timer = QTimer(self, singleShot=True, interval=150, timeout=self.refresh)
        queue.changed.connect(self.refresh)
        self.load(store.rename_rules())
        for w in (self.remove, self.find, self.replace, self.prefix, self.suffix, self.template):
            w.textChanged.connect(self._changed)
        for w in (self.regex, self.ignore_case, self.only_changes):
            w.toggled.connect(self._changed)
        for w in (self.spaces, self.case, self.ext_case):
            w.currentIndexChanged.connect(self._changed)
        for w in (self.start, self.step, self.pad):
            w.valueChanged.connect(self._changed)
        self.num_card.toggled.connect(self._changed)
        self._update_undo()
        self.refresh()

    def _build_options(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 8, 0)
        col.setSpacing(12)

        c = W.Card("Remove and replace")
        self.remove = QLineEdit(); self.remove.setPlaceholderText("e.g. _resized")
        self.find = QLineEdit(); self.find.setPlaceholderText("text to find")
        self.replace = QLineEdit(); self.replace.setPlaceholderText("replace with")
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8)
        g.addWidget(W.label("Remove", "Muted"), 0, 0); g.addWidget(self.remove, 0, 1)
        g.addWidget(W.label("Find", "Muted"), 1, 0); g.addWidget(self.find, 1, 1)
        g.addWidget(W.label("Replace", "Muted"), 2, 0); g.addWidget(self.replace, 2, 1)
        c.add(g)
        self.regex = QCheckBox("Regular expression")
        self.ignore_case = QCheckBox("Ignore upper/lower case")
        c.add(W.row(self.regex, self.ignore_case, None))
        col.addWidget(c)

        c = W.Card("Add text")
        self.prefix = QLineEdit(); self.prefix.setPlaceholderText("at the start")
        self.suffix = QLineEdit(); self.suffix.setPlaceholderText("at the end")
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8)
        g.addWidget(W.label("Prefix", "Muted"), 0, 0); g.addWidget(self.prefix, 0, 1)
        g.addWidget(W.label("Suffix", "Muted"), 1, 0); g.addWidget(self.suffix, 1, 1)
        c.add(g)
        col.addWidget(c)

        c = W.Card("Clean up")
        self.spaces = QComboBox()
        for k, t in (("keep", "Keep spaces"), ("_", "Spaces to _"), ("-", "Spaces to -"), ("remove", "Remove spaces")):
            self.spaces.addItem(t, k)
        self.case = QComboBox()
        for k, t in (("keep", "Keep case"), ("lower", "lowercase"), ("upper", "UPPERCASE"), ("title", "Title Case")):
            self.case.addItem(t, k)
        self.ext_case = QComboBox()
        for k, t in (("keep", "Keep extension"), ("lower", ".png (lower)"), ("upper", ".PNG (upper)")):
            self.ext_case.addItem(t, k)
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8)
        g.addWidget(W.label("Spaces", "Muted"), 0, 0); g.addWidget(self.spaces, 0, 1)
        g.addWidget(W.label("Name case", "Muted"), 1, 0); g.addWidget(self.case, 1, 1)
        g.addWidget(W.label("Extension", "Muted"), 2, 0); g.addWidget(self.ext_case, 2, 1)
        c.add(g)
        col.addWidget(c)

        self.num_card = W.Card("Numbering", "Use {name} for the name, {n} for the number, {orig} for the original name",
                               toggle=True, checked=False)
        self.template = QLineEdit()
        self.start = QSpinBox(); self.start.setRange(0, 10_000_000)
        self.step = QSpinBox(); self.step.setRange(1, 1000)
        self.pad = QSpinBox(); self.pad.setRange(0, 10)
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8)
        g.addWidget(W.label("Pattern", "Muted"), 0, 0); g.addWidget(self.template, 0, 1, 1, 5)
        g.addWidget(W.label("Start", "Muted"), 1, 0); g.addWidget(self.start, 1, 1)
        g.addWidget(W.label("Step", "Muted"), 1, 2); g.addWidget(self.step, 1, 3)
        g.addWidget(W.label("Digits", "Muted"), 1, 4); g.addWidget(self.pad, 1, 5)
        self.num_card.add(g)
        col.addWidget(self.num_card)
        col.addStretch(1)
        scroll.setWidget(inner)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(420)  # room for the widest row plus the scrollbar
        scroll.setMaximumWidth(540)
        return scroll

    def _build_table(self):
        panel = W.Panel()
        panel.lay.addWidget(common.SourceBar(self.queue))
        self.only_changes = QCheckBox("Only show files that change")
        panel.lay.addWidget(self.only_changes)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Current name", "New name", "Status"])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(2, 220)
        self.table.verticalHeader().setDefaultSectionSize(30)
        panel.lay.addWidget(self.table, 1)
        return panel

    # ---------------------------------------------------------------
    def rules(self) -> RenameRules:
        return RenameRules(remove_text=self.remove.text(), find=self.find.text(), replace=self.replace.text(),
                           regex=self.regex.isChecked(), case_sensitive=not self.ignore_case.isChecked(),
                           prefix=self.prefix.text(), suffix=self.suffix.text(),
                           spaces=self.spaces.currentData(), case=self.case.currentData(),
                           numbering=self.num_card.is_on(), template=self.template.text() or "{name}_{n}",
                           start=self.start.value(), step=self.step.value(), pad=self.pad.value(),
                           ext_case=self.ext_case.currentData())

    def load(self, r: RenameRules):
        self._loading = True
        self.remove.setText(r.remove_text); self.find.setText(r.find); self.replace.setText(r.replace)
        self.regex.setChecked(r.regex); self.ignore_case.setChecked(not r.case_sensitive)
        self.prefix.setText(r.prefix); self.suffix.setText(r.suffix)
        self.spaces.setCurrentIndex(max(0, self.spaces.findData(r.spaces)))
        self.case.setCurrentIndex(max(0, self.case.findData(r.case)))
        self.ext_case.setCurrentIndex(max(0, self.ext_case.findData(r.ext_case)))
        self.num_card.set_on(r.numbering)
        self.template.setText(r.template); self.start.setValue(r.start); self.step.setValue(r.step); self.pad.setValue(r.pad)
        self.only_changes.setChecked(True)
        self._loading = False

    def _changed(self, *_):
        if not self._loading:
            self._timer.start()

    def refresh(self):
        rules = self.rules()
        self.store.save_rename_rules(rules)
        self.find.setStyleSheet("")
        try:
            self.plans = plan_renames(self.queue.files, rules)
        except re.error as exc:
            self.find.setStyleSheet(f"border: 1px solid {theme.ERROR};")
            self.status.setText(f"Invalid regular expression: {exc}")
            self.plans = []
            self.go.setEnabled(False)
            return
        shown = [p for p in self.plans if not (self.only_changes.isChecked() and p.status == "unchanged")]
        self.table.setRowCount(len(shown))
        for i, p in enumerate(shown):
            a = QTableWidgetItem(os.path.basename(p.old)); a.setToolTip(p.old)
            b = QTableWidgetItem(os.path.basename(p.new))
            st = QTableWidgetItem("Ready" if p.ok else p.status.replace("skipped: ", "Skip: ").capitalize())
            if p.ok:
                b.setForeground(QColor(theme.GOLD_BRIGHT))
                st.setForeground(QColor(theme.GOLD))
            else:
                b.setForeground(QColor(theme.TEXT_MUTED))
                st.setForeground(QColor(theme.TEXT_MUTED if p.status == "unchanged" else theme.WARN))
            self.table.setItem(i, 0, a); self.table.setItem(i, 1, b); self.table.setItem(i, 2, st)
        ok = sum(p.ok for p in self.plans)
        skipped = sum(1 for p in self.plans if not p.ok and p.status != "unchanged")
        if not self.plans:
            self.status.setText("Add images or a folder to start.")
        else:
            self.status.setText(f"{ok} to rename" + (f", {skipped} skipped" if skipped else "")
                                + f", {len(self.plans)} images in the list")
        self.go.setEnabled(ok > 0)
        self.go.setText(f"Rename {ok} file{'s' if ok != 1 else ''}" if ok else "Rename")

    def do_rename(self):
        ok = sum(p.ok for p in self.plans)
        if not ok or QMessageBox.question(self, "Rename", f"Rename {ok} file(s)?") != QMessageBox.StandardButton.Yes:
            return
        journal, errors = apply_renames(self.plans)
        self.store.save_journal(journal)
        self._update_undo()
        self.queue.renamed(journal)
        msg = f"Renamed {len(journal)} file(s)."
        self.status.setText(msg)
        if errors:
            QMessageBox.warning(self, "Done with errors", msg + "\n\n" + "\n".join(errors[:15]))

    def do_undo(self):
        journal = self.store.journal()
        if not journal:
            return
        if QMessageBox.question(self, "Undo", f"Put {len(journal)} file name(s) back?") != QMessageBox.StandardButton.Yes:
            return
        n, errors = undo(journal)
        self.store.save_journal([])
        self.queue.renamed([(new, old) for old, new in journal])
        self._update_undo()
        self.status.setText(f"Restored {n} file name(s).")
        if errors:
            QMessageBox.warning(self, "Undo", "\n".join(errors[:15]))

    def _update_undo(self):
        j = self.store.journal()
        self.undo_btn.setEnabled(bool(j))
        self.undo_btn.setToolTip(f"{len(j)} file(s) from the last rename" if j else "Nothing to undo")
