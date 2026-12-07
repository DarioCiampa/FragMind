# SPDX-License-Identifier: GPL-3.0-or-later
"""Dialoghi dell'applicazione FRAGMIND 2.1."""

from __future__ import annotations

import html
import math
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from fragmind import __version__
from fragmind.core.calibration import calibration_uncertainty, make_calibration, pixel_distance
from fragmind.core.manual_methodology import (
    CALIBRATION_TEXT,
    LIMITATIONS,
    MATRIX_TEXT,
    METHOD_TEXT,
    MORPHOMETRY_TEXT,
    REFERENCES,
    REPRODUCIBILITY_TEXT,
    ROUNDNESS_TEXT,
    SPHERICITY_TEXT,
    TRACING_TEXT,
)
from fragmind.core.models import Calibration
from .theme import COLORS
from .widgets import app_icon, dim_label, horizontal_rule


def default_projects_dir() -> Path:
    from PySide6.QtCore import QStandardPaths

    documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    base = Path(documents) if documents else Path.home() / "Documents"
    return base / "FRAGMIND Projects"


class NewProjectDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Nuovo progetto FRAGMIND")
        self.setMinimumWidth(620)
        self.project_path: Path | None = None
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)
        title = QLabel("Crea un nuovo progetto")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        root.addWidget(
            dim_label(
                "Il progetto è una cartella autonoma che contiene il database, le copie originali delle immagini, "
                "i poligoni tracciati e i report. Puoi spostarla o archiviarla senza perdere i dati."
            )
        )
        form = QFormLayout()
        form.setSpacing(9)
        self.name_edit = QLineEdit("Mappatura blocchi")
        self.name_edit.selectAll()
        self.location_edit = QLineEdit(str(default_projects_dir()))
        browse = QPushButton("Sfoglia…")
        browse.clicked.connect(self._browse)
        loc_row = QHBoxLayout()
        loc_row.setSpacing(6)
        loc_row.addWidget(self.location_edit, 1)
        loc_row.addWidget(browse)
        loc_widget = QWidget()
        loc_widget.setLayout(loc_row)
        loc_row.setContentsMargins(0, 0, 0, 0)
        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText("Sito, campagna, operatore, note geologiche (opzionale)")
        self.notes_edit.setFixedHeight(80)
        self.preview = QLabel()
        self.preview.setObjectName("Muted")
        self.preview.setWordWrap(True)
        form.addRow("Nome progetto", self.name_edit)
        form.addRow("Cartella", loc_widget)
        form.addRow("Note", self.notes_edit)
        form.addRow("Percorso", self.preview)
        root.addLayout(form)
        root.addWidget(horizontal_rule())
        boxes = QDialogButtonBox()
        boxes.addButton("Annulla", QDialogButtonBox.ButtonRole.RejectRole)
        create = boxes.addButton("Crea progetto", QDialogButtonBox.ButtonRole.AcceptRole)
        create.setObjectName("primary")
        boxes.rejected.connect(self.reject)
        boxes.accepted.connect(self._create)
        root.addWidget(boxes)
        self.name_edit.textChanged.connect(self._update_preview)
        self.location_edit.textChanged.connect(self._update_preview)
        self._update_preview()

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Scegli la cartella dei progetti", self.location_edit.text())
        if path:
            self.location_edit.setText(path)

    def _target(self) -> Path:
        name = self.name_edit.text().strip() or "Progetto"
        if not name.lower().endswith(".fragmind"):
            name += ".fragmind"
        return Path(self.location_edit.text().strip() or str(default_projects_dir())) / name

    def _update_preview(self) -> None:
        self.preview.setText(str(self._target()))

    def _create(self) -> None:
        target = self._target()
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Nome mancante", "Inserisci un nome per il progetto.")
            return
        if target.exists() and any(target.iterdir()):
            QMessageBox.warning(self, "Cartella occupata", f"Esiste già un contenuto in:\n{target}\nScegli un altro nome.")
            return
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile creare la cartella:\n{exc}")
            return
        self.project_path = target
        self.notes = self.notes_edit.toPlainText().strip()
        self.accept()


class CalibrationDialog(QDialog):
    def __init__(
        self,
        p1: tuple[float, float],
        p2: tuple[float, float],
        p3: tuple[float, float] | None = None,
        p4: tuple[float, float] | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Calibrazione metrica")
        self.setMinimumWidth(560)
        self.p1, self.p2, self.p3, self.p4 = p1, p2, p3, p4
        self.calibration: Calibration | None = None
        self._distance_px = pixel_distance(p1, p2)
        self._distance_y_px = pixel_distance(p3, p4) if p3 is not None and p4 is not None else float("nan")
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(10)
        title = QLabel("Due segmenti ortogonali")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        root.addWidget(
            dim_label(
                f"Segmento 1: {self._distance_px:.2f} pixel. "
                + (f"Segmento 2: {self._distance_y_px:.2f} pixel. " if math.isfinite(self._distance_y_px) else "Secondo segmento non tracciato. ")
                + "Inserisci le distanze reali note. Il secondo segmento misura l'anisotropia della proiezione."
            )
        )
        form = QFormLayout()
        form.setSpacing(8)
        self.value_spin = QDoubleSpinBox()
        self.value_spin.setDecimals(4)
        self.value_spin.setRange(0.0001, 1_000_000_000.0)
        self.value_spin.setValue(100.0)
        self.value_y_spin = QDoubleSpinBox()
        self.value_y_spin.setDecimals(4)
        self.value_y_spin.setRange(0.0001, 1_000_000_000.0)
        self.value_y_spin.setValue(100.0)
        self.unit_combo = QComboBox()
        self.unit_combo.addItems(["mm", "cm", "m"])
        self.unit_combo.setCurrentText("cm")
        for label, widget in (("Distanza reale 1", self.value_spin), ("Distanza reale 2", self.value_y_spin)):
            row = QHBoxLayout()
            row.addWidget(widget, 2)
            unit_label = QLabel(self.unit_combo.currentText())
            row.addWidget(unit_label, 1)
            wrapper = QWidget()
            wrapper.setLayout(row)
            row.setContentsMargins(0, 0, 0, 0)
            form.addRow(label, wrapper)
            if label.endswith("2"):
                self._unit_label_y = unit_label
        self.uncertainty_spin = QDoubleSpinBox()
        self.uncertainty_spin.setDecimals(4)
        self.uncertainty_spin.setRange(0.0, 1_000_000.0)
        self.uncertainty_spin.setValue(0.5)
        form.addRow("Incertezza distanza (±)", self.uncertainty_spin)
        self.click_spin = QDoubleSpinBox()
        self.click_spin.setDecimals(2)
        self.click_spin.setRange(0.1, 10.0)
        self.click_spin.setValue(1.0)
        form.addRow("Incertezza clic (± px)", self.click_spin)
        self.unit_combo.currentTextChanged.connect(lambda text: self._unit_label_y.setText(text))
        root.addLayout(form)
        self.hint = QLabel()
        self.hint.setObjectName("Muted")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)
        for widget in (self.value_spin, self.value_y_spin, self.uncertainty_spin, self.click_spin):
            widget.valueChanged.connect(self._update_hint)
        self.unit_combo.currentTextChanged.connect(self._update_hint)
        self._update_hint()
        boxes = QDialogButtonBox()
        boxes.addButton("Annulla", QDialogButtonBox.ButtonRole.RejectRole)
        ok = boxes.addButton("Applica calibrazione", QDialogButtonBox.ButtonRole.AcceptRole)
        ok.setObjectName("primary")
        boxes.rejected.connect(self.reject)
        boxes.accepted.connect(self._accept)
        root.addWidget(boxes)

    def _orthogonality(self) -> float:
        if self.p3 is None or self.p4 is None:
            return float("nan")
        v1 = (self.p2[0] - self.p1[0], self.p2[1] - self.p1[1])
        v2 = (self.p4[0] - self.p3[0], self.p4[1] - self.p3[1])
        n1 = math.hypot(*v1)
        n2 = math.hypot(*v2)
        if n1 <= 0 or n2 <= 0:
            return float("nan")
        return abs(v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)

    def _update_hint(self) -> None:
        try:
            cal = make_calibration(
                self.p1, self.p2, self.value_spin.value(), self.unit_combo.currentText(),
                p3=self.p3, p4=self.p4, real_distance_y=self.value_y_spin.value(),
                distance_uncertainty=self.uncertainty_spin.value(),
                click_uncertainty_px=self.click_spin.value(),
            )
            text = (
                f"GSD: {cal.gsd_cm_px:.4g} cm/px; secondo segmento: "
                + (f"{cal.px_per_mm_y / 10.0:.4g} cm/px" if cal.px_per_mm_y else "n/d")
                + f"; anisotropia: {100.0 * cal.anisotropy_ratio:.2f}%; incertezza scala: {calibration_uncertainty(cal):.2f}%."
            )
            cos_angle = self._orthogonality()
            if math.isfinite(cos_angle) and cos_angle > 0.20:
                text += " Attenzione: i due segmenti non sembrano ortogonali."
            self.hint.setText(text)
        except ValueError:
            self.hint.setText("Inserisci distanze reali positive e due segmenti non degeneri.")

    def _accept(self) -> None:
        try:
            self.calibration = make_calibration(
                self.p1, self.p2, self.value_spin.value(), self.unit_combo.currentText(),
                p3=self.p3, p4=self.p4, real_distance_y=self.value_y_spin.value(),
                distance_uncertainty=self.uncertainty_spin.value(),
                click_uncertainty_px=self.click_spin.value(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Calibrazione non valida", str(exc))
            return
        self.accept()


class DocumentationDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Metodologia e limitazioni – FRAGMIND")
        self.resize(900, 720)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        title = QLabel("Metodologia, formule e limiti interpretativi")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(False)
        browser.setHtml(self._html())
        root.addWidget(browser, 1)
        boxes = QDialogButtonBox()
        boxes.addButton("Chiudi", QDialogButtonBox.ButtonRole.AcceptRole)
        boxes.accepted.connect(self.accept)
        root.addWidget(boxes)

    @staticmethod
    def _html() -> str:
        def fmt(text: str) -> str:
            out = html.escape(text)
            return out.replace("&gt;=", "≥").replace("&lt;=", "≤")

        limitations = "".join(f"<li>{fmt(item)}</li>" for item in LIMITATIONS)
        references = "".join(f"<li>{fmt(item)}</li>" for item in REFERENCES)
        sections = "".join(
            f"<h2>{title}</h2><p>{fmt(text.strip()).replace(chr(10), '<br>')}</p>"
            for title, text in (
                ("Flusso di lavoro", METHOD_TEXT),
                ("Tracciamento manuale", TRACING_TEXT),
                ("Calibrazione", CALIBRATION_TEXT),
                ("Definizione delle misure", MORPHOMETRY_TEXT),
                ("Arrotondamento Powers (1953)", ROUNDNESS_TEXT),
                ("Sfericità di proiezione", SPHERICITY_TEXT),
                ("Matrice e spazio interblocco", MATRIX_TEXT),
                ("Riproducibilità", REPRODUCIBILITY_TEXT),
            )
        )
        return f"""
        <html><head><style>
        body {{ color: #20303c; font-family: 'Segoe UI', Arial; font-size: 10pt; line-height: 1.45; }}
        h1 {{ color: {COLORS['accent']}; font-size: 17pt; }}
        h2 {{ color: #1d4b58; font-size: 12.5pt; margin-top: 16px; }}
        p {{ text-align: justify; }}
        .note {{ background: #f2f6f8; border-left: 4px solid {COLORS['accent']}; padding: 8px 12px; }}
        li {{ margin-bottom: 5px; }}
        </style></head><body>
        <h1>FRAGMIND {__version__} – mappatura manuale dei blocchi</h1>
        <p class="note"><b>Ambito:</b> mappatura manuale e misure 2D apparenti su immagini UAV. Nessuna
        segmentazione automatica, nessuna stima di volume, nessuna scala inventata.</p>
        {sections}
        <h2>Limitazioni</h2><ul>{limitations}</ul>
        <h2>Riferimenti</h2><ul>{references}</ul>
        <p>Software offline su CPU: PySide6, OpenCV, NumPy, SciPy, pandas, Matplotlib, ReportLab, SQLite.</p>
        </body></html>
        """


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Informazioni su FRAGMIND")
        self.setMinimumWidth(560)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 16)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(64, 64))
        root.addWidget(logo)
        title = QLabel(f"FRAGMIND {__version__}")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        subtitle = QLabel("Mappatura manuale dei blocchi · misure 2D")
        subtitle.setObjectName("Muted")
        root.addWidget(subtitle)
        root.addWidget(horizontal_rule())
        text = QLabel(
            "Applicazione desktop scientifica per tracciare manualmente i blocchi su immagini UAV e misurarne "
            "area, diametro equivalente, L/W di Feret, arrotondamento Powers (1953) e sfericità di proiezione Riley.\n\n"
            "Funziona interamente offline su CPU, senza CUDA, servizi cloud o API a pagamento. "
            "Le immagini originali sono conservate nel progetto e non vengono modificate; le regolazioni di "
            "esposizione, contrasto e nitidezza sono solo di visualizzazione.\n\n"
                    "Il dato primo è il poligono tracciato dall'operatore: le misure sono derivate e riproducibili.\n\n"
                    "Licenza GPL-3.0-or-later. Le classi di arrotondamento sono provvisorie nella 2.1: "
                    "la validazione sotto rumore di clic non è completata."
        )
        text.setWordWrap(True)
        text.setObjectName("Muted")
        root.addWidget(text)
        root.addWidget(
            dim_label(
                "Python / PySide6 / OpenCV / NumPy / SciPy / pandas / Matplotlib / ReportLab / SQLite. "
                "Nessuna garanzia di idoneità a decisioni geotecniche senza validazione professionale."
            )
        )
        boxes = QDialogButtonBox()
        boxes.addButton("Chiudi", QDialogButtonBox.ButtonRole.AcceptRole)
        boxes.accepted.connect(self.accept)
        root.addWidget(boxes)
