"""Smoke test: the app starts, loads a folder, previews and processes it (offscreen)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from PIL import Image  # noqa: E402


def test_app_processes_folder(tmp_path, qapp_cls=None):
    from PySide6.QtCore import QCoreApplication, QSettings, QThreadPool

    from riddle_pictools.gui import app as A
    from riddle_pictools.gui import theme

    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path / "cfg"))
    Image.new("RGB", (64, 48), (255, 255, 255)).save(tmp_path / "a.png")
    qa = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    theme.apply(qa)
    w = A.MainWindow()
    w.store.q.clear()
    w.show()
    w.queue.add([str(tmp_path)])
    page = w.process_page
    page.fmt.setCurrentIndex(page.fmt.findData("webp"))
    page.refresh_plan()
    assert page.run_btn.isEnabled()
    page.refresh_preview()
    QThreadPool.globalInstance().waitForDone(10000)
    QCoreApplication.processEvents()
    page.run()
    for _ in range(200):
        QCoreApplication.processEvents()
        if not page.busy():
            break
        page._thread.wait(50)
    QCoreApplication.processEvents()
    assert (tmp_path / "a_edited.webp").exists()
    w.go_to(1)
    assert w.rename_page.table.rowCount() >= 0
    w.close()
