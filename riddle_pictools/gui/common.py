"""Shared file list, source bar and background-task helpers."""

from __future__ import annotations

import os
import sys
import traceback

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import QCheckBox, QFileDialog, QPushButton, QWidget

from .. import pipeline
from ..formats import readable_extensions
from . import widgets as W


class FileQueue(QObject):
    """The images the user picked: files and folders, expanded into image files."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self.inputs: list[str] = []
        self.recursive = False
        self.skip_dirs: set[str] = set()
        self.items: list[tuple[str, str]] = []   # (file, base folder)

    def add(self, paths: list[str]):
        known = {os.path.normcase(os.path.abspath(p)) for p in self.inputs}
        for p in paths:
            p = os.path.abspath(p)
            if os.path.normcase(p) not in known and os.path.exists(p):
                self.inputs.append(p)
                known.add(os.path.normcase(p))
        self.rescan()

    def set_recursive(self, on: bool):
        self.recursive = on
        self.rescan()

    def clear(self):
        self.inputs = []
        self.rescan()

    def remove_files(self, files: list[str]):
        drop = {os.path.normcase(f) for f in files}
        self.inputs = [p for p in self.inputs if os.path.normcase(p) not in drop]
        self.items = [it for it in self.items if os.path.normcase(it[0]) not in drop]
        self.changed.emit()

    def renamed(self, journal: list[tuple[str, str]]):
        mapping = {os.path.normcase(o): n for o, n in journal}
        self.inputs = [mapping.get(os.path.normcase(p), p) for p in self.inputs]
        self.rescan()

    def rescan(self):
        self.inputs = [p for p in self.inputs if os.path.exists(p)]
        self.items = pipeline.collect_files(self.inputs, self.recursive, self.skip_dirs)
        self.changed.emit()

    @property
    def files(self) -> list[str]:
        return [f for f, _ in self.items]


def image_filter() -> str:
    exts = " ".join("*" + e for e in sorted(readable_extensions()))
    return f"Images ({exts});;All files (*)"


class SourceBar(QWidget):
    """Add files / Add folder / Clear / Include subfolders, plus a count."""

    def __init__(self, queue: FileQueue, parent=None):
        super().__init__(parent)
        self.queue = queue
        self.add_files_btn = QPushButton(W.icon("file", "#ECECEE"), "  Add images")
        self.add_folder_btn = QPushButton(W.icon("folder", "#ECECEE"), "  Add folder")
        self.clear_btn = QPushButton(W.icon("clear"), "")
        self.clear_btn.setObjectName("Ghost")
        self.clear_btn.setToolTip("Clear the list")
        self.sub = QCheckBox("Include subfolders")
        self.count = W.label("", "Muted")
        lay = W.row(self.add_files_btn, self.add_folder_btn, self.sub, None, self.count, self.clear_btn)
        self.setLayout(lay)
        self.add_files_btn.clicked.connect(self._add_files)
        self.add_folder_btn.clicked.connect(self._add_folder)
        self.clear_btn.clicked.connect(queue.clear)
        self.sub.toggled.connect(queue.set_recursive)
        queue.changed.connect(self._update)
        self._update()

    def _add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add images", "", image_filter())
        if files:
            self.queue.add(files)

    def _add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Add a folder of images")
        if folder:
            self.queue.add([folder])

    def _update(self):
        n = len(self.queue.items)
        self.sub.blockSignals(True)
        self.sub.setChecked(self.queue.recursive)
        self.sub.blockSignals(False)
        self.count.setText("Drop images or folders anywhere" if not n else f"{n} image{'s' if n != 1 else ''}")


# --------------------------------------------------------------- tasks
class _Dispatcher(QObject):
    """Lives in the GUI thread; results from worker threads are delivered through it."""

    deliver = Signal(object, object, object)   # callback, tag, value

    def __init__(self):
        super().__init__()
        self.deliver.connect(self._call, Qt.ConnectionType.QueuedConnection)

    @Slot(object, object, object)
    def _call(self, fn, tag, value):
        if fn is not None:
            fn(tag, value)


_dispatcher: _Dispatcher | None = None
_active: set = set()


class Job(QRunnable):
    def __init__(self, fn, on_done, on_fail, tag):
        super().__init__()
        self.fn, self.on_done, self.on_fail, self.tag = fn, on_done, on_fail, tag
        self.setAutoDelete(False)

    def run(self):
        try:
            res = self.fn()
        except Exception as exc:  # shown in the UI
            if sys.stderr:  # None in the windowed exe
                traceback.print_exc()
            _dispatcher.deliver.emit(self._finish(self.on_fail), self.tag, str(exc))
        else:
            _dispatcher.deliver.emit(self._finish(self.on_done), self.tag, res)

    def _finish(self, fn):
        job = self

        def call(tag, value):
            _active.discard(job)
            if fn is not None:
                fn(tag, value)
        return call


def start(fn, on_done=None, on_fail=None, tag=None) -> Job:
    """Run fn() in the thread pool; on_done(tag, result) / on_fail(tag, message) run in the GUI thread."""
    global _dispatcher
    if _dispatcher is None:
        _dispatcher = _Dispatcher()
    job = Job(fn, on_done, on_fail, tag)
    _active.add(job)
    QThreadPool.globalInstance().start(job)
    return job
