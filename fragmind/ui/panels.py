# SPDX-License-Identifier: GPL-3.0-or-later
"""Pannelli laterali della mappatura manuale."""

from __future__ import annotations

import math
from typing import Any, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fragmind.core.georef import georef_summary
from fragmind.core.models import Block, ImageRecord, Roi
from .theme import COLORS
from .widgets import dim_label, horizontal_rule, muted_label


def fmt(value: Optional[float], digits: int = 2) -> str:
    if value is None:
        return "–"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "–"
    if not math.isfinite(v):
        return "–"
    if abs(v) >= 10000:
        return f"{v:,.0f}".replace(",", " ")
    if abs(v) >= 100:
        return f"{v:.{max(0, digits - 1)}f}"
    return f"{v:.{digits}f}"


def _num_item(value: float, digits: int = 2) -> QTableWidgetItem:
    item = QTableWidgetItem(fmt(value, digits))
    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return item


class ImagesPanel(QWidget):
    importRequested = Signal()
    removeRequested = Signal()
    imageSelected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        self.project_label = QLabel("Nessun progetto")
        self.project_label.setObjectName("SectionTitle")
        self.project_label.setWordWrap(True)
        root.addWidget(self.project_label)
        self.list = QListWidget()
        self.list.setMinimumHeight(120)
        self.list.itemSelectionChanged.connect(self._selection_changed)
        root.addWidget(self.list, 1)
        buttons = QHBoxLayout()
        self.import_btn = QPushButton("Importa immagini")
        self.import_btn.setObjectName("primary")
        self.import_btn.clicked.connect(self.importRequested.emit)
        self.remove_btn = QPushButton("Rimuovi")
        self.remove_btn.clicked.connect(self.removeRequested.emit)
        buttons.addWidget(self.import_btn, 2)
        buttons.addWidget(self.remove_btn, 1)
        root.addLayout(buttons)
        self.info = dim_label("Importa JPG, PNG o TIFF. Gli originali vengono copiati nel progetto.")
        root.addWidget(self.info)
        self._updating = False

    def set_project_name(self, name: str) -> None:
        self.project_label.setText(name)

    def set_records(self, records: list[ImageRecord], current_id: Optional[str] = None) -> None:
        self._updating = True
        self.list.clear()
        current_item = None
        for record in records:
            suffix = "  ·  calibrata" if record.calibrated else ""
            item = QListWidgetItem(f"{record.name}{suffix}")
            item.setData(Qt.ItemDataRole.UserRole, record.id)
            tooltip = f"{record.original_name}\n{record.width} × {record.height} px · {record.bit_depth} bit"
            if record.calibration is not None and record.calibration.valid:
                tooltip += f"\n{record.calibration.describe()}"
            item.setToolTip(tooltip)
            self.list.addItem(item)
            if record.id == current_id:
                current_item = item
        if current_item is not None:
            self.list.setCurrentItem(current_item)
        elif self.list.count():
            self.list.setCurrentRow(0)
        self._updating = False
        self.remove_btn.setEnabled(self.list.count() > 0)
        self._update_info()

    def _selection_changed(self) -> None:
        if self._updating:
            return
        image_id = self.current_image_id()
        self._update_info()
        if image_id:
            self.imageSelected.emit(image_id)

    def current_image_id(self) -> Optional[str]:
        item = self.list.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole)) if item is not None else None

    def _update_info(self) -> None:
        item = self.list.currentItem()
        if item is None:
            self.info.setText("Importa JPG, PNG o TIFF. Gli originali vengono copiati nel progetto.")
            return
        self.info.setText(item.toolTip())


class CalibrationPanel(QWidget):
    calibrateRequested = Signal()
    removeRequested = Signal()
    unitChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        title = QLabel("Scala metrica dell'immagine")
        title.setObjectName("SectionTitle")
        root.addWidget(title)
        self.status = QLabel("Nessuna immagine caricata.")
        self.status.setWordWrap(True)
        self.status.setObjectName("Muted")
        root.addWidget(self.status)
        root.addWidget(horizontal_rule())
        unit_row = QHBoxLayout()
        unit_row.addWidget(QLabel("Unità"))
        self.unit_combo = QComboBox()
        self.unit_combo.addItems(["mm", "cm", "m"])
        self.unit_combo.currentTextChanged.connect(self.unitChanged.emit)
        unit_row.addWidget(self.unit_combo, 1)
        root.addLayout(unit_row)
        self.cal_btn = QPushButton("Calibra con 2 segmenti")
        self.cal_btn.setObjectName("primary")
        self.cal_btn.clicked.connect(self.calibrateRequested.emit)
        root.addWidget(self.cal_btn)
        self.remove_btn = QPushButton("Rimuovi calibrazione")
        self.remove_btn.clicked.connect(self.removeRequested.emit)
        root.addWidget(self.remove_btn)
        self.georef_label = dim_label("Georeferenziazione: n/d")
        root.addWidget(self.georef_label)
        root.addWidget(
            dim_label(
                "La calibrazione richiede due segmenti ortogonali e le distanze reali note. "
                "Senza calibrazione valida le misure restano in pixel; l'anisotropia viene dichiarata."
            )
        )
        root.addStretch(1)
        self.set_context(None, "cm")

    def set_context(self, record: Optional[ImageRecord], unit: str) -> None:
        self.unit_combo.blockSignals(True)
        self.unit_combo.setCurrentText(unit)
        self.unit_combo.blockSignals(False)
        enabled = record is not None
        self.cal_btn.setEnabled(enabled)
        self.remove_btn.setEnabled(enabled and record is not None and record.calibration is not None)
        if record is None:
            self.status.setText("Nessuna immagine caricata.")
            self.georef_label.setText("Georeferenziazione: n/d")
            return
        calibration = record.calibration
        if calibration is not None and calibration.valid:
            color = COLORS["success"]
            self.status.setText(
                f"<span style='color:{color}'><b>Calibrata</b></span><br>"
                f"GSD {calibration.gsd_cm_px:.4g} cm/px · riferimento {calibration.real_distance:g} {calibration.input_unit}<br>"
                f"1 px = {calibration.length_in(1, unit):.5g} {unit}"
                + (f" · anisotropia {100.0 * calibration.anisotropy_ratio:.2f}%" if calibration.px_per_mm_y else " · secondo segmento n/d")
            )
        else:
            self.status.setText(
                f"<span style='color:{COLORS['amber']}'><b>Non calibrata</b></span><br>"
                "Le misure restano in pixel; nessuna scala metrica viene inventata."
            )
        self.georef_label.setText(georef_summary(record.georef))


class DrawingPanel(QWidget):
    toolChanged = Signal(str)
    undoRequested = Signal()
    redoRequested = Signal()
    closeBlockRequested = Signal()
    cancelDraftRequested = Signal()
    roiDrawRequested = Signal()
    roiFinishRequested = Signal()
    roiClearRequested = Signal()
    viewSettingsChanged = Signal(dict)
    labelsToggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(7)
        title = QLabel("Disegno dei blocchi")
        title.setObjectName("SectionTitle")
        root.addWidget(title)

        tools = QGridLayout()
        tools.setSpacing(4)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.tool_buttons: dict[str, QPushButton] = {}
        for index, (mode, label) in enumerate(
            (("select", "Seleziona"), ("vertices", "Vertici"), ("brush", "Pennello"), ("erase", "Cancella"))
        ):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setToolTip(
                {
                    "select": "Clic su un blocco per leggerne i valori",
                    "vertices": "Clic per aggiungere vertici; aggancio magnetico sul primo",
                    "brush": "Trascina lungo il bordo: il tracciato viene chiuso e misurato",
                    "erase": "Clic su un blocco per eliminarlo",
                }[mode]
            )
            btn.clicked.connect(lambda _=False, m=mode: self._choose(m))
            self._group.addButton(btn)
            self.tool_buttons[mode] = btn
            tools.addWidget(btn, index // 2, index % 2)
        root.addLayout(tools)
        self.tool_buttons["select"].setChecked(True)

        edit = QHBoxLayout()
        self.undo_btn = QPushButton("Undo")
        self.undo_btn.setObjectName("ghost")
        self.undo_btn.setToolTip("Annulla l'ultimo vertice, tratto o blocco (Ctrl+Z)")
        self.undo_btn.clicked.connect(self.undoRequested.emit)
        self.redo_btn = QPushButton("Redo")
        self.redo_btn.setObjectName("ghost")
        self.redo_btn.setToolTip("Ripete l'ultima azione annullata (Ctrl+Y)")
        self.redo_btn.clicked.connect(self.redoRequested.emit)
        edit.addWidget(self.undo_btn)
        edit.addWidget(self.redo_btn)
        root.addLayout(edit)

        self.close_btn = QPushButton("Chiudi blocco")
        self.close_btn.setToolTip("Chiude il poligono in corso con i vertici tracciati (Invio)")
        self.close_btn.clicked.connect(self.closeBlockRequested.emit)
        root.addWidget(self.close_btn)
        self.cancel_btn = QPushButton("Annulla tratto in corso")
        self.cancel_btn.setObjectName("ghost")
        self.cancel_btn.clicked.connect(self.cancelDraftRequested.emit)
        root.addWidget(self.cancel_btn)

        root.addWidget(horizontal_rule())
        roi_title = QLabel("Area di interesse (ROI)")
        roi_title.setObjectName("SectionTitle")
        root.addWidget(roi_title)
        roi_row1 = QHBoxLayout()
        self.roi_draw_btn = QPushButton("Disegna ROI")
        self.roi_draw_btn.clicked.connect(self.roiDrawRequested.emit)
        self.roi_finish_btn = QPushButton("Chiudi ROI")
        self.roi_finish_btn.clicked.connect(self.roiFinishRequested.emit)
        roi_row1.addWidget(self.roi_draw_btn)
        roi_row1.addWidget(self.roi_finish_btn)
        root.addLayout(roi_row1)
        self.roi_clear_btn = QPushButton("Rimuovi ROI")
        self.roi_clear_btn.setObjectName("ghost")
        self.roi_clear_btn.clicked.connect(self.roiClearRequested.emit)
        root.addWidget(self.roi_clear_btn)
        self.roi_label = dim_label("Le statistiche sono calcolate su tutta l'immagine.")
        root.addWidget(self.roi_label)

        root.addWidget(horizontal_rule())
        adj_title = QLabel("Regolazioni immagine")
        adj_title.setObjectName("SectionTitle")
        root.addWidget(adj_title)
        root.addWidget(dim_label("Solo visualizzazione: non modificano i pixel né le misure."))
        self._sliders: dict[str, QSlider] = {}
        self._values: dict[str, QLabel] = {}
        for key, label, lo, hi, step, default in (
            ("exposure_ev", "Esposizione (EV)", -30, 30, 1, 0),
            ("contrast", "Contrasto", -100, 100, 1, 0),
            ("sharpness", "Nitidezza", 0, 200, 1, 0),
        ):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(lo, hi)
            slider.setSingleStep(step)
            slider.setValue(default)
            slider.valueChanged.connect(self._emit_settings)
            value_label = QLabel("0")
            value_label.setMinimumWidth(38)
            value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(slider, 1)
            row.addWidget(value_label)
            root.addLayout(row)
            self._sliders[key] = slider
            self._values[key] = value_label
        self.reset_view_btn = QPushButton("Reimposta regolazioni")
        self.reset_view_btn.setObjectName("ghost")
        self.reset_view_btn.clicked.connect(self.reset_view_settings)
        root.addWidget(self.reset_view_btn)

        self.labels_check = QCheckBox("Mostra numeri dei blocchi")
        self.labels_check.setChecked(True)
        self.labels_check.toggled.connect(self.labelsToggled.emit)
        root.addWidget(self.labels_check)
        root.addStretch(1)
        self._update_value_labels()

    def _choose(self, mode: str) -> None:
        self.tool_buttons[mode].setChecked(True)
        self.toolChanged.emit(mode)

    def set_mode(self, mode: str) -> None:
        btn = self.tool_buttons.get(mode)
        if btn is not None:
            btn.setChecked(True)

    def set_history(self, can_undo: bool, can_redo: bool) -> None:
        self.undo_btn.setEnabled(can_undo)
        self.redo_btn.setEnabled(can_redo)

    def set_roi(self, roi: Optional[Roi]) -> None:
        if roi is not None and roi.valid:
            self.roi_label.setText(f"ROI attiva: {len(roi.points)} vertici, {roi.area_px:,.0f} px².".replace(",", " "))
        else:
            self.roi_label.setText("Le statistiche sono calcolate su tutta l'immagine.")

    def settings(self) -> dict[str, float]:
        return {
            "exposure_ev": self._sliders["exposure_ev"].value() / 10.0,
            "contrast": self._sliders["contrast"].value() / 100.0,
            "sharpness": self._sliders["sharpness"].value() / 100.0,
        }

    def set_settings(self, settings: dict[str, Any]) -> None:
        values = {
            "exposure_ev": int(round(float(settings.get("exposure_ev", 0.0)) * 10)),
            "contrast": int(round(float(settings.get("contrast", 0.0)) * 100)),
            "sharpness": int(round(float(settings.get("sharpness", 0.0)) * 100)),
        }
        for key, slider in self._sliders.items():
            slider.blockSignals(True)
            slider.setValue(max(slider.minimum(), min(slider.maximum(), values[key])))
            slider.blockSignals(False)
        self._update_value_labels()

    def reset_view_settings(self) -> None:
        self.set_settings({})
        self._emit_settings()

    def _update_value_labels(self) -> None:
        self._values["exposure_ev"].setText(f"{self._sliders['exposure_ev'].value() / 10.0:+.1f}")
        self._values["contrast"].setText(f"{self._sliders['contrast'].value() / 100.0:+.2f}")
        self._values["sharpness"].setText(f"{self._sliders['sharpness'].value() / 100.0:.2f}")

    def _emit_settings(self) -> None:
        self._update_value_labels()
        self.viewSettingsChanged.emit(self.settings())


class BlocksPanel(QWidget):
    selected = Signal(int)
    exportRequested = Signal()

    HEADERS = ["ID", "Area", "D_eq", "a", "b", "c", "Arrot.", "Classe arrot.", "Sfer.", "Classe sfer."]

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(6)
        header = QHBoxLayout()
        title = QLabel("Blocchi misurati")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch(1)
        self.count_label = QLabel("0")
        self.count_label.setObjectName("Muted")
        header.addWidget(self.count_label)
        root.addLayout(header)
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(False)
        self.table.setWordWrap(False)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header_view.setStretchLastSection(True)
        widths = [34, 76, 62, 56, 56, 56, 46, 104, 46, 104]
        for index, width in enumerate(widths):
            self.table.setColumnWidth(index, width)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        root.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        self.export_btn = QPushButton("Esporta CSV")
        self.export_btn.setObjectName("ghost")
        self.export_btn.clicked.connect(self.exportRequested.emit)
        buttons.addWidget(self.export_btn)
        buttons.addStretch(1)
        root.addLayout(buttons)
        self.note = dim_label("Le misure sono in pixel se l'immagine non è calibrata.")
        root.addWidget(self.note)
        self._blocks: list[Block] = []
        self._updating = False
        self._unit = "px"
        self.set_blocks([], None, "cm")

    def set_blocks(self, blocks: list[Block], calibration, unit: str = "cm") -> None:
        self._blocks = list(blocks)
        self._unit = unit if calibration is not None and calibration.valid else "px"
        area_unit = f"{self._unit}²" if self._unit != "px" else "px²"
        headers = [
            "ID",
            f"Area ({area_unit})",
            f"D_eq ({self._unit})",
            f"L ({self._unit})",
            f"W ({self._unit})",
            "Riley",
            "Arrot.",
            "Classe arrot.",
            "R (px)",
            "Aff.",
        ]
        self.table.setHorizontalHeaderLabels(headers)
        self._updating = True
        self.table.setRowCount(len(blocks))
        for row, block in enumerate(blocks):
            area = calibration.area_in(block.area_px, self._unit) if self._unit != "px" else block.area_px
            deq = calibration.length_in(block.eq_diameter_px, self._unit) if self._unit != "px" else block.eq_diameter_px
            L = calibration.length_in(block.feret_max_px if math.isfinite(block.feret_max_px) else block.major_px, self._unit) if self._unit != "px" else (block.feret_max_px if math.isfinite(block.feret_max_px) else block.major_px)
            W = calibration.length_in(block.feret_min_px if math.isfinite(block.feret_min_px) else block.mid_px, self._unit) if self._unit != "px" else (block.feret_min_px if math.isfinite(block.feret_min_px) else block.mid_px)
            values = [
                (str(block.label), 0),
                (fmt(area, 1), 1),
                (fmt(deq, 1), 1),
                (fmt(L, 1), 1),
                (fmt(W, 1), 1),
                (fmt(block.riley_sphericity, 2), 2),
                (fmt(block.roundness, 2), 2),
                (block.roundness_class or "n/d", 0),
                (fmt(block.roundness_radius_px, 1), 1),
                ("sì" if block.roundness_reliable else "no", 0),
            ]
            for column, (text, digits) in enumerate(values):
                item = QTableWidgetItem(text)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if column in (0, 1, 2, 3, 4, 5, 6, 8):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, int(block.label))
                self.table.setItem(row, column, item)
        self._updating = False
        self.count_label.setText(str(len(blocks)))
        self.note.setText(
            "Le misure sono in pixel: calibra l'immagine per la scala metrica."
            if self._unit == "px"
            else f"Unità: {self._unit}. Riley e arrotondamento sono adimensionali (0–1)."
        )

    def _selection_changed(self) -> None:
        if self._updating:
            return
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            self.selected.emit(-1)
            return
        item = self.table.item(rows[0].row(), 0)
        if item is not None:
            self.selected.emit(int(item.data(Qt.ItemDataRole.UserRole)))

    def select_label(self, label: int) -> None:
        self._updating = True
        self.table.clearSelection()
        if label > 0:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item is not None and int(item.data(Qt.ItemDataRole.UserRole)) == label:
                    self.table.selectRow(row)
                    self.table.scrollToItem(item)
                    break
        self._updating = False


class SummaryPanel(QWidget):
    """Statistiche medie e modali della ROI."""

    thresholdChanged = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)
        title = QLabel("Riepilogo della ROI")
        title.setObjectName("SectionTitle")
        root.addWidget(title)
        self.context = QLabel("Nessun blocco.")
        self.context.setWordWrap(True)
        self.context.setObjectName("Muted")
        root.addWidget(self.context)
        threshold_row = QHBoxLayout()
        threshold_row.addWidget(QLabel("Soglia D_eq"))
        self.threshold_spin = QDoubleSpinBox()
        self.threshold_spin.setRange(0.0, 500.0)
        self.threshold_spin.setDecimals(1)
        self.threshold_spin.setSingleStep(1.0)
        self.threshold_spin.setValue(20.0)
        self.threshold_spin.setSuffix(" px")
        self.threshold_spin.setToolTip("0 disabilita il troncamento; default 20 px da validare")
        self.threshold_spin.valueChanged.connect(self.thresholdChanged.emit)
        threshold_row.addWidget(self.threshold_spin, 1)
        root.addLayout(threshold_row)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Metrica", "Mediana", "IQR", "Media"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setMaximumHeight(250)
        root.addWidget(self.table)
        self.matrix_label = QLabel("Matrice: –")
        self.matrix_label.setWordWrap(True)
        self.matrix_label.setObjectName("Muted")
        root.addWidget(self.matrix_label)
        class_title = QLabel("Classi di arrotondamento")
        class_title.setObjectName("SectionTitle")
        root.addWidget(class_title)
        self.class_table = QTableWidget(0, 3)
        self.class_table.setHorizontalHeaderLabels(["Classe", "N", "%"])
        self.class_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.class_table.verticalHeader().setVisible(False)
        self.class_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.class_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.class_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.class_table.setMaximumHeight(120)
        root.addWidget(self.class_table)
        root.addWidget(
            dim_label(
                "Statistiche non pesate: ogni blocco conta 1. La moda delle grandezze continue è stimata "
                "con KDE su scala logaritmica; le classi Powers sono normalizzate per ampiezza."
            )
        )
        root.addStretch(1)

    def set_summary(self, summary: Optional[dict[str, Any]], roi: Optional[Roi] = None) -> None:
        if not summary or not summary.get("n"):
            self.context.setText("Nessun blocco nella ROI.")
            self.table.setRowCount(0)
            self.class_table.setRowCount(0)
            self.matrix_label.setText("Matrice: –")
            return
        unit = summary.get("unit", "px")
        area_unit = summary.get("area_unit", "px²")
        n = summary.get("n", 0)
        roi_text = "tutta l'immagine" if roi is None or not roi.valid else f"ROI con {len(roi.points)} vertici"
        self.context.setText(f"{n} blocchi · {roi_text} · unità {unit}")
        threshold = summary.get("threshold", {}) or {}
        if threshold.get("n_excluded"):
            self.context.setText(
                f"{n} blocchi · {roi_text} · unità {unit} · "
                f"{threshold['n_excluded']} esclusi (D_eq < {threshold.get('eq_threshold_px'):g} px)"
            )
        rows = [
            ("Area", summary.get("area", {}), f"{area_unit}", 1),
            ("Diametro equivalente", summary.get("deq", {}), unit, 1),
            ("L Feret max", summary.get("L", {}), unit, 1),
            ("W Feret min", summary.get("W", {}), unit, 1),
            ("Riley", summary.get("riley", {}), "0–1", 2),
            ("Arrotondamento", summary.get("roundness", {}), "0–1", 2),
        ]
        self.table.setRowCount(len(rows))
        for row, (label, stats, unit_label, digits) in enumerate(rows):
            self.table.setItem(row, 0, QTableWidgetItem(f"{label} ({unit_label})" if unit_label not in ("0–1",) else label))
            self.table.setItem(row, 1, _num_item(stats.get("median"), digits))
            self.table.setItem(row, 2, _num_item(stats.get("iqr"), digits))
            self.table.setItem(row, 3, _num_item(stats.get("mean"), digits))
        matrix = summary.get("matrix", {}) or {}
        if matrix.get("ok"):
            gap = matrix.get("gap", {}) or {}
            text = f"Matrice: {100.0 * float(matrix.get('matrix_fraction', float('nan'))):.1f}% della ROI"
            if gap.get("ok"):
                median_px = gap.get("median_px")
                resolution_px = float(gap.get("resolution_px") or 1.0)
                try:
                    below = median_px is not None and float(median_px) < resolution_px
                except (TypeError, ValueError):
                    below = False
                if below:
                    text += " · spazio interblocco mediano < risoluzione"
                else:
                    text += f" · spazio interblocco mediano {fmt(gap.get('median'), 1)} {unit}"
                text += f" · contatti {gap.get('n_contacts', 0)} su {gap.get('n_blocks', 0)}"
            self.matrix_label.setText(text)
        else:
            self.matrix_label.setText("Matrice: non disponibile.")
        class_rows = list(summary.get("roundness_classes", []) or [])
        self.class_table.setRowCount(len(class_rows))
        for row, item in enumerate(class_rows):
            self.class_table.setItem(row, 0, QTableWidgetItem(str(item.get("class", ""))))
            self.class_table.setItem(row, 1, _num_item(item.get("n"), 0))
            self.class_table.setItem(row, 2, _num_item(item.get("pct"), 1))


class ReportPanel(QWidget):
    generateRequested = Signal(dict)
    openFolderRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)
        title = QLabel("Report PDF")
        title.setObjectName("SectionTitle")
        root.addWidget(title)
        root.addWidget(
            dim_label(
                "Il report include copertina, metodo, calibrazione, immagine con i blocchi, "
                "statistiche mediane e modali (KDE), classi Powers, grafici, matrice esatta e tabella completa."
            )
        )
        form = QFormLayout()
        form.setSpacing(6)
        self.unit_combo = QComboBox()
        self.unit_combo.addItems(["mm", "cm", "m"])
        self.unit_combo.setCurrentText("cm")
        form.addRow("Unità di stampa", self.unit_combo)
        root.addLayout(form)
        self.full_table = QCheckBox("Includi tabella completa in allegato")
        self.full_table.setChecked(True)
        root.addWidget(self.full_table)
        self.generate_btn = QPushButton("Genera report PDF")
        self.generate_btn.setObjectName("primary")
        self.generate_btn.clicked.connect(self._emit_generate)
        root.addWidget(self.generate_btn)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setVisible(False)
        root.addWidget(self.progress)
        self.status = QLabel("Pronto.")
        self.status.setWordWrap(True)
        self.status.setObjectName("Muted")
        root.addWidget(self.status)
        self.open_btn = QPushButton("Apri cartella report")
        self.open_btn.setObjectName("ghost")
        self.open_btn.clicked.connect(self.openFolderRequested.emit)
        root.addWidget(self.open_btn)
        root.addStretch(1)

    def _emit_generate(self) -> None:
        self.generateRequested.emit(
            {
                "unit": self.unit_combo.currentText(),
                "full_table": self.full_table.isChecked(),
            }
        )

    def set_unit(self, unit: str) -> None:
        """Aggiorna l'unità di stampa solo quando cambia l'unità del progetto."""
        self.unit_combo.blockSignals(True)
        self.unit_combo.setCurrentText(unit)
        self.unit_combo.blockSignals(False)

    def set_context(self, has_image: bool, has_blocks: bool, unit: str = "cm") -> None:
        self.generate_btn.setEnabled(has_image and has_blocks)
        self.open_btn.setEnabled(has_image)
        if not has_image:
            self.status.setText("Apri un'immagine per generare il report.")
        elif not has_blocks:
            self.status.setText("Traccia almeno un blocco per generare il report.")
        elif self.status.text() in ("Apri un'immagine per generare il report.", "Traccia almeno un blocco per generare il report."):
            self.status.setText("Pronto.")

    def set_progress(self, pct: int, message: str = "") -> None:
        self.progress.setVisible(0 < pct < 100)
        self.progress.setValue(int(pct))
        if message:
            self.status.setText(message)

    def set_done(self, path: str) -> None:
        self.progress.setVisible(False)
        self.progress.setValue(100)
        self.status.setText(f"Report creato: {path}")
