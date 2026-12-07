# SPDX-License-Identifier: GPL-3.0-or-later
"""Finestra principale di FRAGMIND 2.1 – mappatura manuale dei blocchi."""

from __future__ import annotations

import logging
import math
import os
import re
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QLabel,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from fragmind import __version__
from fragmind.core.block_metrics import convert_summary, roi_summary
from fragmind.core.exporters import export_blocks_csv, export_results_excel
from fragmind.core.image_adjust import settings_from_record
from fragmind.core.imageio import to_display_rgb
from fragmind.core.models import Block, ImageRecord, Roi, filter_blocks_in_roi
from fragmind.core.project import Project, ProjectError
from fragmind.core.report import generate_pdf_report
from .charts import ChartsPanel
from .dialogs import AboutDialog, CalibrationDialog, DocumentationDialog, NewProjectDialog
from .image_view import CanvasWidget
from .panels import BlocksPanel, CalibrationPanel, DrawingPanel, ImagesPanel, ReportPanel, SummaryPanel
from .widgets import dim_label, horizontal_rule
from .workers import Task

log = logging.getLogger("fragmind.ui")


class MainWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"FRAGMIND {__version__} – Mappatura manuale dei blocchi")
        self.resize(1520, 960)
        self.setMinimumSize(1180, 760)

        self.project: Optional[Project] = None
        self.current: Optional[ImageRecord] = None
        self.blocks: list[Block] = []
        self._unit = "cm"
        self._loading = False
        self._report_task: Optional[Task] = None
        self._pending_view: dict[str, float] = {}
        self._view_timer = QTimer(self)
        self._view_timer.setSingleShot(True)
        self._view_timer.timeout.connect(self._save_view_settings)

        self._build_ui()
        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self._connect()
        self._refresh_project_state()
        self.statusBar().showMessage("Crea un progetto o aprine uno esistente per iniziare.", 8000)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self.images_panel = ImagesPanel()
        self.calibration_panel = CalibrationPanel()
        self.drawing_panel = DrawingPanel()
        self.blocks_panel = BlocksPanel()
        self.summary_panel = SummaryPanel()
        self.summary_panel.thresholdChanged.connect(lambda _value: self._update_summary())
        self.charts_panel = ChartsPanel()
        self.report_panel = ReportPanel()
        self.canvas = CanvasWidget()

        left_top = QWidget()
        left_layout = QVBoxLayout(left_top)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        left_layout.addWidget(self.images_panel)
        left_layout.addWidget(horizontal_rule())
        left_layout.addWidget(self.calibration_panel)
        left_layout.addWidget(horizontal_rule())
        left_layout.addWidget(self.drawing_panel)
        left_layout.addStretch(1)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setWidget(left_top)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left_scroll.setMinimumWidth(330)

        left_split = QSplitter(Qt.Orientation.Vertical)
        left_split.addWidget(left_scroll)
        left_split.addWidget(self.blocks_panel)
        left_split.setStretchFactor(0, 3)
        left_split.setStretchFactor(1, 2)
        left_split.setSizes([540, 330])
        left_container = QWidget()
        left_container_layout = QVBoxLayout(left_container)
        left_container_layout.setContentsMargins(0, 0, 0, 0)
        left_container_layout.addWidget(left_split)
        left_container.setMinimumWidth(400)
        left_container.setMaximumWidth(560)

        right_tabs = QTabWidget()
        right_tabs.addTab(self.summary_panel, "Riepilogo")
        right_tabs.addTab(self.charts_panel, "Grafici")
        right_tabs.addTab(self.report_panel, "Report")
        right_tabs.setMinimumWidth(330)
        right_tabs.setMaximumWidth(520)

        main_split = QSplitter(Qt.Orientation.Horizontal)
        main_split.addWidget(left_container)
        main_split.addWidget(self.canvas)
        main_split.addWidget(right_tabs)
        main_split.setStretchFactor(0, 0)
        main_split.setStretchFactor(1, 1)
        main_split.setStretchFactor(2, 0)
        main_split.setSizes([440, 680, 370])
        self.setCentralWidget(main_split)

        self.status_coords = QLabel("x –, y –")
        self.status_zoom = QLabel("Zoom –")
        self.status_count = QLabel("0 blocchi")
        self.status_scale = QLabel("Non calibrata")
        for label in (self.status_coords, self.status_zoom, self.status_count, self.status_scale):
            label.setObjectName("Muted")
            self.statusBar().addPermanentWidget(label)
        self.statusBar().showMessage("Pronto.", 3000)

    def _build_actions(self) -> None:
        self.new_action = QAction("Nuovo progetto", self)
        self.new_action.setShortcut(QKeySequence.StandardKey.New)
        self.new_action.triggered.connect(self._new_project)

        self.open_action = QAction("Apri progetto…", self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.triggered.connect(self._open_project)

        self.save_action = QAction("Salva progetto", self)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_action.triggered.connect(self._save_project)

        self.import_action = QAction("Importa immagini…", self)
        self.import_action.setShortcut(QKeySequence("Ctrl+I"))
        self.import_action.triggered.connect(self._import_images)

        self.close_action = QAction("Chiudi progetto", self)
        self.close_action.triggered.connect(self._close_project)

        self.quit_action = QAction("Esci", self)
        self.quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        self.quit_action.triggered.connect(self.close)

        self.undo_action = QAction("Annulla", self)
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.undo_action.triggered.connect(self.canvas.undo)
        self.undo_action.setEnabled(False)

        self.redo_action = QAction("Ripeti", self)
        self.redo_action.setShortcut(QKeySequence.StandardKey.Redo)
        self.redo_action.triggered.connect(self.canvas.redo)
        self.redo_action.setEnabled(False)

        self.delete_action = QAction("Elimina blocco selezionato", self)
        self.delete_action.setShortcut(QKeySequence("Del"))
        self.delete_action.triggered.connect(self.canvas.delete_selected)

        self.renumber_action = QAction("Compatta numerazione", self)
        self.renumber_action.triggered.connect(self.canvas.renumber)

        self.calibrate_action = QAction("Calibra con 2 segmenti", self)
        self.calibrate_action.triggered.connect(self._start_calibration)

        self.roi_draw_action = QAction("Disegna ROI", self)
        self.roi_draw_action.triggered.connect(self._start_roi)
        self.roi_finish_action = QAction("Chiudi ROI", self)
        self.roi_finish_action.triggered.connect(self.canvas.finish_roi)
        self.roi_clear_action = QAction("Rimuovi ROI", self)
        self.roi_clear_action.triggered.connect(self.canvas.clear_roi)

        self.export_csv_action = QAction("Esporta tabella CSV…", self)
        self.export_csv_action.triggered.connect(self._export_csv)
        self.export_excel_action = QAction("Esporta Excel…", self)
        self.export_excel_action.triggered.connect(self._export_excel)
        self.report_action = QAction("Genera report PDF…", self)
        self.report_action.setShortcut(QKeySequence("Ctrl+P"))
        self.report_action.triggered.connect(self._generate_report)

        self.fit_action = QAction("Adatta immagine", self)
        self.fit_action.triggered.connect(self.canvas.fit_image)
        self.zoom_in_action = QAction("Zoom avanti", self)
        self.zoom_in_action.setShortcut(QKeySequence.StandardKey.ZoomIn)
        self.zoom_in_action.triggered.connect(self.canvas.zoom_in)
        self.zoom_out_action = QAction("Zoom indietro", self)
        self.zoom_out_action.setShortcut(QKeySequence.StandardKey.ZoomOut)
        self.zoom_out_action.triggered.connect(self.canvas.zoom_out)
        self.zoom_reset_action = QAction("Zoom 1:1", self)
        self.zoom_reset_action.triggered.connect(self.canvas.reset_zoom)

        self.labels_action = QAction("Mostra numeri dei blocchi", self)
        self.labels_action.setCheckable(True)
        self.labels_action.setChecked(True)
        self.labels_action.toggled.connect(self.canvas.set_labels_visible)
        self.labels_action.toggled.connect(self.drawing_panel.labels_check.setChecked)

        self.docs_action = QAction("Metodologia e limitazioni", self)
        self.docs_action.setShortcut(QKeySequence.StandardKey.HelpContents)
        self.docs_action.triggered.connect(lambda: DocumentationDialog(self).exec())
        self.about_action = QAction("Informazioni su FRAGMIND", self)
        self.about_action.triggered.connect(lambda: AboutDialog(self).exec())
        self.log_action = QAction("Apri cartella del log", self)
        self.log_action.triggered.connect(self._open_log)

        self.tool_group = QActionGroup(self)
        self.tool_group.setExclusive(True)
        self.tool_actions: dict[str, QAction] = {}
        for mode, label in (("select", "Seleziona"), ("vertices", "Vertici"), ("brush", "Pennello"), ("erase", "Cancella")):
            action = QAction(label, self)
            action.setCheckable(True)
            action.triggered.connect(lambda _checked=False, m=mode: self._set_tool(m))
            self.tool_group.addAction(action)
            self.tool_actions[mode] = action
        self.tool_actions["select"].setChecked(True)

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(self.new_action)
        file_menu.addAction(self.open_action)
        file_menu.addAction(self.close_action)
        file_menu.addSeparator()
        file_menu.addAction(self.save_action)
        file_menu.addAction(self.import_action)
        file_menu.addSeparator()
        file_menu.addAction(self.export_csv_action)
        file_menu.addAction(self.export_excel_action)
        file_menu.addAction(self.report_action)
        file_menu.addSeparator()
        file_menu.addAction(self.quit_action)

        edit_menu = self.menuBar().addMenu("&Modifica")
        edit_menu.addAction(self.undo_action)
        edit_menu.addAction(self.redo_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.delete_action)
        edit_menu.addAction(self.renumber_action)

        view_menu = self.menuBar().addMenu("&Visualizza")
        view_menu.addAction(self.fit_action)
        view_menu.addAction(self.zoom_in_action)
        view_menu.addAction(self.zoom_out_action)
        view_menu.addAction(self.zoom_reset_action)
        view_menu.addSeparator()
        view_menu.addAction(self.labels_action)

        tools_menu = self.menuBar().addMenu("&Strumenti")
        for mode in ("select", "vertices", "brush", "erase"):
            tools_menu.addAction(self.tool_actions[mode])
        tools_menu.addSeparator()
        tools_menu.addAction(self.calibrate_action)
        tools_menu.addSeparator()
        tools_menu.addAction(self.roi_draw_action)
        tools_menu.addAction(self.roi_finish_action)
        tools_menu.addAction(self.roi_clear_action)

        help_menu = self.menuBar().addMenu("&Aiuto")
        help_menu.addAction(self.docs_action)
        help_menu.addAction(self.about_action)
        help_menu.addSeparator()
        help_menu.addAction(self.log_action)

    def _build_toolbar(self) -> None:
        bar = QToolBar("Principale")
        bar.setMovable(False)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.addToolBar(bar)
        bar.addAction(self.new_action)
        bar.addAction(self.open_action)
        bar.addAction(self.save_action)
        bar.addSeparator()
        bar.addAction(self.import_action)
        bar.addSeparator()
        for mode in ("select", "vertices", "brush", "erase"):
            bar.addAction(self.tool_actions[mode])
        bar.addSeparator()
        bar.addAction(self.undo_action)
        bar.addAction(self.redo_action)
        bar.addSeparator()
        bar.addAction(self.calibrate_action)
        bar.addAction(self.roi_draw_action)
        bar.addSeparator()
        bar.addAction(self.report_action)

    def _connect(self) -> None:
        self.images_panel.importRequested.connect(self._import_images)
        self.images_panel.removeRequested.connect(self._remove_image)
        self.images_panel.imageSelected.connect(self._load_image_id)

        self.calibration_panel.calibrateRequested.connect(self._start_calibration)
        self.calibration_panel.removeRequested.connect(self._remove_calibration)
        self.calibration_panel.unitChanged.connect(self._set_unit)

        self.drawing_panel.toolChanged.connect(self._set_tool)
        self.drawing_panel.undoRequested.connect(self.canvas.undo)
        self.drawing_panel.redoRequested.connect(self.canvas.redo)
        self.drawing_panel.closeBlockRequested.connect(self.canvas.finish_draft)
        self.drawing_panel.cancelDraftRequested.connect(self.canvas.cancel_draft)
        self.drawing_panel.roiDrawRequested.connect(self._start_roi)
        self.drawing_panel.roiFinishRequested.connect(self.canvas.finish_roi)
        self.drawing_panel.roiClearRequested.connect(self.canvas.clear_roi)
        self.drawing_panel.viewSettingsChanged.connect(self._on_view_settings)
        self.drawing_panel.labelsToggled.connect(self.canvas.set_labels_visible)
        self.drawing_panel.labelsToggled.connect(self.labels_action.setChecked)

        self.blocks_panel.selected.connect(self._select_block)
        self.blocks_panel.exportRequested.connect(self._export_csv)

        self.report_panel.generateRequested.connect(self._generate_report)
        self.report_panel.openFolderRequested.connect(self._open_report_folder)

        self.canvas.blockSelected.connect(self._on_block_selected)
        self.canvas.blocksChanged.connect(self._on_blocks_changed)
        self.canvas.historyChanged.connect(self._on_history)
        self.canvas.message.connect(self._show_message)
        self.canvas.roiChanged.connect(self._on_roi_changed)
        self.canvas.calibrationPoints.connect(self._on_calibration_points)
        self.canvas.pixelInfo.connect(self._on_pixel_info)
        self.canvas.zoomChanged.connect(self._on_zoom)
        self.canvas.modeChanged.connect(self._sync_tool)

    # ------------------------------------------------------------------ tools
    def _set_tool(self, mode: str) -> None:
        action = self.tool_actions.get(mode)
        if action is not None and not action.isChecked():
            action.setChecked(True)
        self.drawing_panel.set_mode(mode)
        self.canvas.set_mode(mode)
        hints = {
            "select": "Seleziona: clic su un blocco per leggerne i valori.",
            "vertices": "Vertici: clic per aggiungere vertici; avvicinati al primo per chiudere.",
            "brush": "Pennello: trascina lungo il bordo del blocco; al rilascio viene chiuso.",
            "erase": "Cancella: clic sul blocco da eliminare (Ctrl+Z per ripristinare).",
            "roi": "ROI: clic per i vertici, doppio clic o Invio per chiudere.",
            "calibrate": "Calibrazione: clic sui due estremi della distanza reale nota.",
        }
        self.statusBar().showMessage(hints.get(mode, ""), 7000)

    def _sync_tool(self, mode: str) -> None:
        action = self.tool_actions.get(mode)
        if action is not None and not action.isChecked():
            action.setChecked(True)
        self.drawing_panel.set_mode(mode)

    def _start_calibration(self) -> None:
        if self.current is None:
            self._show_message("Apri un'immagine prima di calibrare.")
            return
        self._set_tool("calibrate")
        self.statusBar().showMessage("Clicca il primo estremo della distanza reale nota.", 8000)

    def _on_calibration_points(self, p1, p2, p3=None, p4=None) -> None:
        if self.current is None:
            return
        dialog = CalibrationDialog(p1, p2, p3, p4, self)
        accepted = dialog.exec()
        self.canvas.clear_calibration_markers()
        self._set_tool("select")
        if not accepted or dialog.calibration is None:
            self.statusBar().showMessage("Calibrazione annullata.", 4000)
            return
        try:
            self.project.save_calibration(self.current, dialog.calibration)
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile salvare la calibrazione:\n{exc}")
            return
        self._refresh_tables()
        self.calibration_panel.set_context(self.current, self._unit)
        self.statusBar().showMessage("Calibrazione applicata all'immagine.", 5000)

    def _remove_calibration(self) -> None:
        if self.current is None or self.current.calibration is None:
            return
        answer = QMessageBox.question(
            self,
            "Rimuovere la calibrazione?",
            "Le misure resteranno salvate in pixel, ma non saranno più convertite in unità metriche.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.project.save_calibration(self.current, None)
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile rimuovere la calibrazione:\n{exc}")
            return
        self.calibration_panel.set_context(self.current, self._unit)
        self._refresh_tables()
        self.statusBar().showMessage("Calibrazione rimossa.", 4000)

    def _start_roi(self) -> None:
        if self.current is None:
            self._show_message("Apri un'immagine prima di disegnare la ROI.")
            return
        self._set_tool("roi")
        self.canvas.start_roi()

    def _on_roi_changed(self, points) -> None:
        if self.current is None:
            return
        roi = Roi(points) if points else None
        try:
            self.project.save_roi(self.current, roi)
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile salvare la ROI:\n{exc}")
            return
        self.canvas.set_roi(roi)
        self.drawing_panel.set_roi(roi)
        self._set_tool("select")
        self._refresh_tables()
        if roi is not None:
            self.statusBar().showMessage(f"ROI salvata: {len(roi.points)} vertici.", 5000)
        else:
            self.statusBar().showMessage("ROI rimossa: statistiche su tutta l'immagine.", 5000)

    # ------------------------------------------------------------------ blocks
    def _on_blocks_changed(self) -> None:
        self.blocks = list(self.canvas.blocks)
        if self.current is not None:
            try:
                self.project.save_blocks(self.current.id, self.blocks)
            except Exception as exc:
                QMessageBox.critical(self, "Errore di salvataggio", f"Impossibile salvare i blocchi:\n{exc}")
                log.exception("Salvataggio blocchi fallito")
                return
        self._refresh_tables()
        self._refresh_project_state()

    def _on_block_selected(self, label: int) -> None:
        self.blocks_panel.select_label(label)
        if label > 0:
            self.statusBar().showMessage(f"Blocco {label} selezionato.", 3000)
        else:
            self.statusBar().showMessage("Nessun blocco selezionato.", 3000)

    def _select_block(self, label: int) -> None:
        self.canvas.select_label(label)

    def _on_history(self, can_undo: bool, can_redo: bool) -> None:
        self.undo_action.setEnabled(can_undo)
        self.redo_action.setEnabled(can_redo)
        self.drawing_panel.set_history(can_undo, can_redo)

    # ------------------------------------------------------------------ view
    def _on_view_settings(self, settings: dict[str, float]) -> None:
        self.canvas.set_view_settings(settings)
        if self.current is not None:
            self._pending_view = dict(settings)
            self._view_timer.start(300)

    def _save_view_settings(self) -> None:
        if self.current is None or not self._pending_view:
            return
        try:
            self.project.save_view_settings(self.current, self._pending_view)
        except Exception:
            log.exception("Salvataggio regolazioni immagine fallito")

    def _on_pixel_info(self, x: int, y: int) -> None:
        self.status_coords.setText(f"x {x}, y {y} px")

    def _on_zoom(self, scale: float) -> None:
        self.status_zoom.setText(f"Zoom {scale * 100:.0f}%")

    # ------------------------------------------------------------------ project
    def _refresh_project_state(self) -> None:
        has_project = self.project is not None
        has_image = self.current is not None
        for action in (
            self.save_action,
            self.close_action,
            self.import_action,
            self.export_csv_action,
            self.export_excel_action,
            self.report_action,
            self.calibrate_action,
            self.roi_draw_action,
            self.roi_finish_action,
            self.roi_clear_action,
        ):
            action.setEnabled(has_project)
        self.images_panel.setEnabled(has_project)
        self.drawing_panel.setEnabled(has_image)
        self.blocks_panel.setEnabled(has_image)
        self.report_panel.set_context(has_image, has_image and bool(self.blocks), self._unit)
        self._update_title()

    def _update_title(self) -> None:
        name = self.project.name if self.project is not None else "Nessun progetto"
        if self.current is not None:
            self.setWindowTitle(f"FRAGMIND {__version__} – {name} – {self.current.name}")
        else:
            self.setWindowTitle(f"FRAGMIND {__version__} – Mappatura manuale dei blocchi")

    def _new_project(self) -> None:
        dialog = NewProjectDialog(self)
        if dialog.exec() != NewProjectDialog.DialogCode.Accepted or dialog.project_path is None:
            return
        try:
            project = Project.create(dialog.project_path, dialog.project_path.stem.replace(".fragmind", ""), dialog.notes)
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile creare il progetto:\n{exc}")
            return
        self._adopt_project(project)
        self.statusBar().showMessage("Progetto creato. Importa un'immagine per iniziare.", 7000)

    def _open_project(self) -> None:
        start = str(self.project.root.parent) if self.project is not None else str(Path.home())
        path = QFileDialog.getExistingDirectory(self, "Apri un progetto .fragmind", start)
        if path:
            self.open_project_path(path)

    def open_project_path(self, path: str | Path) -> None:
        try:
            project = Project.open(path)
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile aprire il progetto:\n{exc}")
            return
        self._adopt_project(project)

    def _adopt_project(self, project: Project) -> None:
        if self.project is not None:
            try:
                self.project.close()
            except Exception:
                pass
        self.project = project
        self._unit = project.display_unit()
        self.report_panel.set_unit(self._unit)
        self.current = None
        self.blocks = []
        self.canvas.clear()
        self.images_panel.set_project_name(project.name)
        records = project.list_images()
        self.images_panel.set_records(records, None)
        self._update_title()
        self._refresh_project_state()
        if records:
            self._load_image_id(records[0].id)
            self.images_panel.set_records(records, records[0].id)
        else:
            self._clear_current()
            self.statusBar().showMessage("Progetto aperto. Importa un'immagine.", 6000)

    def _save_project(self) -> None:
        if self.project is None:
            return
        try:
            self.project.commit()
            self.statusBar().showMessage("Progetto salvato.", 3000)
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile salvare:\n{exc}")

    def _close_project(self) -> None:
        if self.project is None:
            return
        if self._report_task is not None and self._report_task.isRunning():
            self._report_task.wait(3000)
        try:
            self.project.close()
        except Exception:
            log.exception("Chiusura progetto")
        self.project = None
        self._clear_current()
        self.images_panel.set_project_name("Nessun progetto")
        self.images_panel.set_records([], None)
        self._refresh_project_state()
        self.statusBar().showMessage("Progetto chiuso.", 4000)

    def _import_images(self) -> None:
        if self.project is None:
            self._new_project()
            if self.project is None:
                return
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Importa immagini",
            str(Path.home()),
            "Immagini (*.jpg *.jpeg *.png *.tif *.tiff *.bmp);;Tutti i file (*.*)",
        )
        if not paths:
            return
        imported: list[ImageRecord] = []
        errors: list[str] = []
        for path in paths:
            try:
                record, _created = self.project.add_image(path)
                imported.append(record)
            except Exception as exc:
                errors.append(f"{Path(path).name}: {exc}")
        records = self.project.list_images()
        self.images_panel.set_records(records, imported[-1].id if imported else None)
        if imported:
            self._load_image_id(imported[-1].id)
        if errors:
            QMessageBox.warning(self, "Importazione parziale", "Alcune immagini non sono state importate:\n\n" + "\n".join(errors[:12]))
        if imported:
            self.statusBar().showMessage(f"Importate {len(imported)} immagini.", 5000)

    def _remove_image(self) -> None:
        if self.project is None or self.current is None:
            return
        answer = QMessageBox.question(
            self,
            "Rimuovere l'immagine?",
            f"Rimuovere «{self.current.name}» dal progetto?\nI poligoni e la calibrazione di questa immagine saranno eliminati.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        image_id = self.current.id
        try:
            self.project.delete_image(image_id)
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile rimuovere l'immagine:\n{exc}")
            return
        records = self.project.list_images()
        self.current = None
        self.blocks = []
        self.canvas.clear()
        self.images_panel.set_records(records, records[0].id if records else None)
        if records:
            self._load_image_id(records[0].id)
        else:
            self._clear_current()
        self._refresh_project_state()

    def _load_image_id(self, image_id: str) -> None:
        if self.project is None or not image_id:
            return
        record = self.project.get_image(image_id)
        if record is None:
            self._show_message("Immagine non trovata nel progetto.")
            return
        try:
            img = self.project.load_image_array(record)
            display = to_display_rgb(img, max_side=2200)
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile caricare l'immagine:\n{exc}")
            return
        self._loading = True
        try:
            self.current = record
            self.blocks = self.project.load_blocks(record.id)
            self.canvas.set_image(display, (record.height, record.width))
            self.canvas.set_blocks(self.blocks, reset_history=True)
            self.canvas.set_roi(record.roi)
            self.canvas.set_view_settings(record.view_settings or {})
            self.drawing_panel.set_settings(record.view_settings or {})
            self.drawing_panel.set_roi(record.roi)
            self.calibration_panel.set_context(record, self._unit)
            self.report_panel.set_unit(self._unit)
            self.report_panel.set_context(True, bool(self.blocks), self._unit)
            self._refresh_tables()
        finally:
            self._loading = False
        self._update_title()
        if self.blocks and not any(b.polygon for b in self.blocks):
            self.statusBar().showMessage(
                "I blocchi appartengono a una versione precedente e non hanno poligoni: ridisegnali.",
                9000,
            )
        else:
            self.statusBar().showMessage(f"Immagine caricata: {record.name}.", 4000)

    def _clear_current(self) -> None:
        self.current = None
        self.blocks = []
        self.canvas.clear()
        self.blocks_panel.set_blocks([], None, self._unit)
        self.summary_panel.set_summary(None, None)
        self.charts_panel.set_data([], None, self._unit)
        self.report_panel.set_context(False, False, self._unit)
        self.drawing_panel.set_roi(None)
        self.calibration_panel.set_context(None, self._unit)
        self.status_count.setText("0 blocchi")
        self.status_scale.setText("Non calibrata")

    def _set_unit(self, unit: str) -> None:
        if unit not in ("mm", "cm", "m"):
            return
        self._unit = unit
        self.report_panel.set_unit(unit)
        if self.project is not None:
            self.project.set_display_unit(unit)
        self._refresh_tables()
        if self.current is not None:
            self.calibration_panel.set_context(self.current, unit)
        self.report_panel.set_context(self.current is not None, bool(self.blocks), unit)

    # ------------------------------------------------------------------ tables
    def _roi_blocks(self) -> list[Block]:
        if self.current is None:
            return []
        return filter_blocks_in_roi(self.blocks, self.current.roi)

    def _current_summary(self) -> tuple[Optional[dict[str, Any]], list[Block]]:
        if self.current is None:
            return None, []
        roi_blocks = self._roi_blocks()
        unit = self._unit if self.current.calibrated else "px"
        threshold = float(self.summary_panel.threshold_spin.value())
        raw = roi_summary(
            roi_blocks,
            self.current.roi,
            (self.current.height, self.current.width),
            unit,
            eq_threshold_px=threshold if threshold > 0 else None,
        )
        return convert_summary(raw, self.current.calibration, self._unit), roi_blocks

    def _refresh_tables(self) -> None:
        if self.current is None:
            return
        self.blocks_panel.set_blocks(self.blocks, self.current.calibration, self._unit)
        summary, roi_blocks = self._current_summary()
        self.summary_panel.set_summary(summary, self.current.roi)
        self.charts_panel.set_data(roi_blocks, self.current.calibration, self._unit, summary)
        self.report_panel.set_context(True, bool(roi_blocks), self._unit)
        self.status_count.setText(f"{len(roi_blocks)} blocchi nella ROI · {len(self.blocks)} totali")
        if self.current.calibrated:
            self.status_scale.setText(f"Calibrata · {self.current.calibration.px_per_mm:.4g} px/mm")
        else:
            self.status_scale.setText("Non calibrata · misure in px")

    # ------------------------------------------------------------------ export
    def _export_csv(self) -> None:
        if self.project is None or self.current is None:
            return
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", self.current.name)[:60] or "immagine"
        default = str(self.project.export_dir() / f"{safe}_blocchi.csv")
        path, _ = QFileDialog.getSaveFileName(self, "Esporta tabella blocchi", default, "CSV (*.csv)")
        if not path:
            return
        try:
            export_blocks_csv(path, self.blocks, self.current.calibration, self._unit)
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile esportare:\n{exc}")
            return
        self.statusBar().showMessage(f"CSV esportato: {path}", 7000)

    def _export_excel(self) -> None:
        if self.project is None or self.current is None:
            return
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", self.current.name)[:60] or "immagine"
        default = str(self.project.export_dir() / f"{safe}_risultati.xlsx")
        path, _ = QFileDialog.getSaveFileName(self, "Esporta risultati Excel", default, "Excel (*.xlsx)")
        if not path:
            return
        try:
            notes = "\n".join(part for part in (self.project.notes(), self.current.notes) if part)
            export_results_excel(
                path,
                project_name=self.project.name,
                image_name=self.current.name,
                original_name=self.current.original_name,
                image_hash=self.current.sha256,
                width=self.current.width,
                height=self.current.height,
                bit_depth=self.current.bit_depth,
                blocks=self.blocks,
                calibration=self.current.calibration,
                unit=self._unit,
                notes=notes,
                georef=self.current.georef,
                roi=self.current.roi,
                events=self.project.list_events(self.current.id, limit=200),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile esportare:\n{exc}")
            return
        self.statusBar().showMessage(f"Excel esportato: {path}", 7000)

    # ------------------------------------------------------------------ report
    def _generate_report(self, options: Optional[dict[str, Any]] = None) -> None:
        if self.project is None or self.current is None:
            self._show_message("Apri un'immagine per generare il report.")
            return
        if self._report_task is not None and self._report_task.isRunning():
            self._show_message("Il report è già in preparazione.")
            return
        options = options or {"unit": self._unit, "full_table": True}
        unit = str(options.get("unit", self._unit))
        roi_blocks = self._roi_blocks()
        if not roi_blocks:
            QMessageBox.information(self, "Nessun blocco", "Traccia almeno un blocco nella ROI per generare il report.")
            return
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", self.current.name)[:60] or "immagine"
        default = str(self.project.report_dir() / f"{safe}_report.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "Salva report PDF", default, "PDF (*.pdf)")
        if not path:
            return
        image = self.current
        image_path = self.project.image_path(image)
        blocks = list(roi_blocks)
        events = self.project.list_events(image.id, limit=200)
        project_name = self.project.name
        project_notes = self.project.notes()
        image_notes = image.notes
        full_table = bool(options.get("full_table", True))
        threshold = float(self.summary_panel.threshold_spin.value())

        def job(progress):
            return generate_pdf_report(
                path,
                project_name=project_name,
                image=image,
                image_path=image_path,
                blocks=blocks,
                unit=unit,
                include_full_table=full_table,
                eq_threshold_px=threshold,
                project_notes=project_notes,
                image_notes=image_notes,
                events=events,
                progress=progress,
            )

        task = Task(job, parent=self, label="report PDF")
        self._report_task = task
        task.progress.connect(self.report_panel.set_progress)
        task.succeeded.connect(self._report_succeeded)
        task.failed.connect(self._report_failed)
        task.finished.connect(self._report_finished)
        self.report_panel.generate_btn.setEnabled(False)
        self.report_panel.progress.setVisible(True)
        self.report_panel.progress.setValue(0)
        self.report_panel.status.setText("Preparazione del report…")
        task.start()
        self.statusBar().showMessage("Generazione del report in corso…", 6000)

    def _report_succeeded(self, path) -> None:
        path = str(path)
        self.report_panel.set_done(path)
        QMessageBox.information(self, "Report creato", f"Report PDF creato:\n{path}")
        self.statusBar().showMessage(f"Report creato: {path}", 9000)

    def _report_failed(self, message: str, traceback_text: str) -> None:
        log.error("Errore report: %s\n%s", message, traceback_text)
        self.report_panel.progress.setVisible(False)
        self.report_panel.status.setText(f"Errore: {message}")
        QMessageBox.critical(self, "Errore report", f"Impossibile creare il report:\n{message}")

    def _report_finished(self) -> None:
        task = self._report_task
        self._report_task = None
        if task is not None:
            task.deleteLater()
        if self.current is not None:
            self.report_panel.generate_btn.setEnabled(bool(self._roi_blocks()))
        self.report_panel.progress.setVisible(False)

    def _open_report_folder(self) -> None:
        if self.project is not None:
            self._open_path(self.project.report_dir())

    def _open_path(self, path: Path) -> None:
        try:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile aprire:\n{exc}")

    def _open_log(self) -> None:
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        path = Path(base) if base else Path.home() / ".fragmind"
        self._open_path(path)

    def _show_message(self, message: str) -> None:
        self.statusBar().showMessage(message, 6000)

    # ------------------------------------------------------------------ close
    def closeEvent(self, event) -> None:  # noqa: N802 - Qt
        if self._report_task is not None and self._report_task.isRunning():
            self._report_task.wait(3000)
        if self.project is not None:
            try:
                self.project.close()
            except Exception:
                pass
        super().closeEvent(event)
