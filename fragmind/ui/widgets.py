# SPDX-License-Identifier: GPL-3.0-or-later
"""Widget condivisi e helper dell'interfaccia."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from .theme import CHART_COLORS, COLORS


def resource_path(relative: str) -> Path:
    """Percorso di una risorsa anche nell'eseguibile PyInstaller."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / relative


def app_icon() -> QIcon:
    path = resource_path("assets/icon.png")
    if path.exists():
        return QIcon(str(path))
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(COLORS["accent"]))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, 60, 60, 12, 12)
    painter.setBrush(QColor(COLORS["amber"]))
    center = pix.rect().center()
    painter.drawPolygon(
        [
            center + QPoint(-16, 10),
            center + QPoint(-6, -18),
            center + QPoint(18, -12),
            center + QPoint(14, 14),
        ]
    )
    painter.end()
    return QIcon(pix)


class Card(QFrame):
    def __init__(self, title: str = "", parent: Optional[QWidget] = None, alt: bool = False):
        super().__init__(parent)
        self.setObjectName("CardAlt" if alt else "Card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(14, 12, 14, 12)
        self._layout.setSpacing(8)
        if title:
            label = QLabel(title)
            label.setObjectName("SectionTitle")
            self._layout.addWidget(label)

    def add(self, widget: QWidget, stretch: int = 0) -> None:
        self._layout.addWidget(widget, stretch)

    def add_layout(self, layout) -> None:
        self._layout.addLayout(layout)

    def layout(self):
        return self._layout


class StatCard(QFrame):
    def __init__(self, label: str, value: str = "–", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("Stat")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(2)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("Value")
        self.name_label = QLabel(label)
        self.name_label.setObjectName("Dim")
        self.name_label.setWordWrap(True)
        lay.addWidget(self.value_label)
        lay.addWidget(self.name_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


class MplCanvas(FigureCanvasQTAgg):
    def __init__(self, width: float = 5.2, height: float = 3.9, parent: Optional[QWidget] = None):
        self.figure = Figure(figsize=(width, height), dpi=100, facecolor=COLORS["panel"])
        super().__init__(self.figure)
        self.setParent(parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(260, 250)
        self.setStyleSheet("background: transparent;")
        self.figure.subplots_adjust(left=0.12, right=0.97, top=0.9, bottom=0.16)


class ChartPanel(QWidget):
    """Canvas Matplotlib con pulsante di salvataggio PNG."""

    def __init__(self, height: int = 280, parent: Optional[QWidget] = None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.canvas = MplCanvas(parent=self)
        self.canvas.setMinimumHeight(height)
        lay.addWidget(self.canvas, 1)
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.addStretch(1)
        self.save_button = QPushButton("Salva grafico PNG")
        self.save_button.setObjectName("ghost")
        self.save_button.setToolTip("Salva il grafico corrente ad alta risoluzione")
        self.save_button.clicked.connect(self._save)
        bar.addWidget(self.save_button)
        lay.addLayout(bar)

    def _save(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Salva grafico", "grafico_fragmind.png", "PNG (*.png)")
        if not path:
            return
        try:
            self.canvas.figure.savefig(path, dpi=220, facecolor=self.canvas.figure.get_facecolor(), bbox_inches="tight")
        except Exception as exc:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.critical(self, "Errore", f"Impossibile salvare il grafico:\n{exc}")


def chart_legend_colors() -> list[str]:
    return list(CHART_COLORS)


def title_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("PageTitle")
    return label


def muted_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Muted")
    label.setWordWrap(True)
    return label


def dim_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Dim")
    label.setWordWrap(True)
    return label


def horizontal_rule() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setStyleSheet(f"color: {COLORS['border']}; background: {COLORS['border']}; max-height: 1px;")
    return line


def apply_chart_style(ax, grid: bool = True) -> None:
    ax.set_facecolor(COLORS["panel"])
    ax.tick_params(colors=COLORS["text_muted"], labelsize=7.5)
    for spine in ax.spines.values():
        spine.set_color(COLORS["border"])
    ax.title.set_color(COLORS["text"])
    ax.xaxis.label.set_color(COLORS["text_muted"])
    ax.yaxis.label.set_color(COLORS["text_muted"])
    if grid:
        ax.grid(True, color=COLORS["grid"], linewidth=0.55, alpha=0.65)
        ax.set_axisbelow(True)
