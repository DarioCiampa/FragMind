# SPDX-License-Identifier: GPL-3.0-or-later
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")

import cv2
import numpy as np
import pytest

from fragmind.core.project import Project


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication

    from fragmind.ui.theme import apply_theme

    application = QApplication.instance() or QApplication([])
    apply_theme(application)
    return application


def test_window_loads_project_and_draws_block(tmp_path, app):
    cv2.imwrite(str(tmp_path / "img.png"), np.full((400, 500, 3), (90, 100, 110), dtype=np.uint8))
    project = Project.create(tmp_path / "Ui.fragmind", "UI")
    record, _ = project.add_image(tmp_path / "img.png")
    project.close()

    from fragmind.ui.main_window import MainWindow

    window = MainWindow()
    window.open_project_path(project.root)
    app.processEvents()
    assert window.current is not None
    assert window.blocks_panel.table.rowCount() == 0

    window._set_tool("vertices")
    window.canvas._draft = [(20.0, 20.0), (200.0, 20.0), (200.0, 180.0), (20.0, 180.0)]
    window.canvas._complete_draft()
    app.processEvents()
    assert len(window.blocks) == 1
    assert window.blocks_panel.table.rowCount() == 1
    reopened = Project.open(project.root)
    assert len(reopened.load_blocks(record.id)) == 1
    reopened.close()

    window.canvas.undo()
    app.processEvents()
    assert len(window.blocks) == 0
    window.canvas.redo()
    app.processEvents()
    assert len(window.blocks) == 1

    window.close()
    app.processEvents()
