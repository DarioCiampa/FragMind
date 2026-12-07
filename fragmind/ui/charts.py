# SPDX-License-Identifier: GPL-3.0-or-later
"""Grafici della mappatura manuale incorporati nell'interfaccia."""

from __future__ import annotations

import math
from typing import Any, Optional

import numpy as np
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from fragmind.core.block_metrics import ROUNDNESS_CLASSES, classify_roundness
from fragmind.core.models import Block
from .theme import COLORS
from .widgets import MplCanvas, apply_chart_style, dim_label

ROUND_COLORS = ["#b44b4b", "#c06a45", "#c58b41", "#a79a45", "#6f9a5b", "#3f8662"]
SPH_COLORS = ["#8a5a5a", "#a06f5a", "#b28f62", "#7e9a72", "#4d8a68"]


class ChartsPanel(QWidget):
    """Vista compatta: istogrammi e classi della ROI."""

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(6)
        title = QLabel("Grafici della ROI")
        title.setObjectName("SectionTitle")
        root.addWidget(title)
        self.canvas = MplCanvas(width=4.4, height=4.4, parent=self)
        self.canvas.setMinimumHeight(360)
        root.addWidget(self.canvas, 1)
        self.note = dim_label("Traccia i blocchi per vedere i grafici.")
        root.addWidget(self.note)
        bar = QHBoxLayout()
        bar.addStretch(1)
        self.save_btn = QPushButton("Salva PNG")
        self.save_btn.setObjectName("ghost")
        self.save_btn.clicked.connect(self._save)
        bar.addWidget(self.save_btn)
        root.addLayout(bar)
        self._draw_empty()

    def _draw_empty(self) -> None:
        fig = self.canvas.figure
        fig.clear()
        ax = fig.add_subplot(111)
        ax.set_facecolor(COLORS["panel"])
        ax.text(0.5, 0.5, "Nessun blocco nella ROI", ha="center", va="center", color=COLORS["text_muted"], fontsize=9)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_color(COLORS["border"])
        fig.tight_layout()
        self.canvas.draw_idle()

    def set_data(self, blocks: list[Block], calibration, unit: str = "cm", summary: Optional[dict[str, Any]] = None) -> None:
        blocks = [b for b in blocks if len(b.polygon) >= 3]
        if not blocks:
            self._draw_empty()
            self.note.setText("Traccia i blocchi per vedere i grafici.")
            return
        calibrated = calibration is not None and calibration.valid
        unit_label = unit if calibrated else "px"
        area_unit = f"{unit}²" if calibrated else "px²"
        deq = np.asarray([b.eq_diameter_px for b in blocks], dtype=float)
        area = np.asarray([b.area_px for b in blocks], dtype=float)
        if calibrated:
            deq = np.asarray([calibration.length_in(v, unit) for v in deq], dtype=float)
            area = np.asarray([calibration.area_in(v, unit) for v in area], dtype=float)
        roundness = np.asarray([b.roundness for b in blocks], dtype=float)
        riley = np.asarray([b.riley_sphericity for b in blocks], dtype=float)

        fig = self.canvas.figure
        fig.clear()
        fig.patch.set_facecolor(COLORS["panel"])
        axes = fig.subplots(2, 2)
        bins = min(18, max(4, int(math.sqrt(len(blocks)))))

        def hist(ax, values, title, xlabel, color, log_x=False):
            vals = values[np.isfinite(values) & (values > 0)] if log_x else values[np.isfinite(values)]
            if vals.size:
                if log_x:
                    lo, hi = float(vals.min()), float(vals.max())
                    if hi / lo < 1.05:
                        lo, hi = lo * 0.8, hi * 1.25
                    hist_bins = np.logspace(np.log10(lo), np.log10(hi), min(bins, max(4, vals.size)) + 1)
                else:
                    hist_bins = min(bins, max(4, vals.size))
                ax.hist(vals, bins=hist_bins, color=color, edgecolor=COLORS["panel"], alpha=0.9)
                if log_x:
                    ax.set_xscale("log")
                ax.axvline(float(np.mean(vals)), color=COLORS["text"], linewidth=0.8, linestyle="--", label="media")
                ax.axvline(float(np.median(vals)), color=COLORS["text_muted"], linewidth=0.8, linestyle=":", label="mediana")
                ax.legend(fontsize=5.5, facecolor=COLORS["panel"], edgecolor=COLORS["border"], labelcolor=COLORS["text_muted"], loc="upper right")
            else:
                ax.text(0.5, 0.5, "n/d", ha="center", va="center", transform=ax.transAxes, color=COLORS["text_muted"], fontsize=8)
            ax.set_title(title, fontsize=7.5, color=COLORS["text"])
            ax.set_xlabel(xlabel, fontsize=6.5, color=COLORS["text_muted"])
            ax.set_ylabel("N", fontsize=6.5, color=COLORS["text_muted"])
            ax.tick_params(labelsize=5.8)
            apply_chart_style(ax)

        hist(axes[0, 0], deq, "Diametro equivalente (log)", f"D_eq ({unit_label})", COLORS["accent"], log_x=True)
        hist(axes[0, 1], area, "Area proiettata (log)", f"Area ({area_unit})", COLORS["amber"], log_x=True)

        def class_bars(ax, values, classes, colors, title):
            names = [row[1] for row in classes]
            counts = [sum(1 for v in values if _class_name(v, classes) == name) for name in names]
            y = np.arange(len(names))
            ax.barh(y, counts, color=[colors[i % len(colors)] for i in range(len(names))], edgecolor=COLORS["panel"], height=0.7)
            ax.set_yticks(y)
            ax.set_yticklabels(names, fontsize=5.6, color=COLORS["text_muted"])
            ax.invert_yaxis()
            ax.set_title(title, fontsize=7.5, color=COLORS["text"])
            ax.set_xlabel("N", fontsize=6.5, color=COLORS["text_muted"])
            ax.tick_params(labelsize=5.8)
            apply_chart_style(ax, grid=False)

        class_bars(axes[1, 0], roundness, ROUNDNESS_CLASSES, ROUND_COLORS, "Arrotondamento")
        hist(axes[1, 1], riley, "Sfericità di proiezione (Riley)", "sqrt(Di/Dc)", "#3d8b62")
        fig.subplots_adjust(left=0.17, right=0.96, top=0.93, bottom=0.11, hspace=0.5, wspace=0.45)
        self.canvas.draw_idle()
        text = f"{len(blocks)} blocchi · {unit_label}"
        if summary and summary.get("matrix", {}).get("ok"):
            text += f" · matrice {100.0 * float(summary['matrix'].get('matrix_fraction', float('nan'))):.1f}%"
        self.note.setText(text)

    def _save(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Salva grafico", "fragmind_grafici_roi.png", "PNG (*.png)")
        if not path:
            return
        try:
            self.canvas.figure.savefig(path, dpi=220, facecolor=COLORS["panel"], bbox_inches="tight")
        except Exception as exc:
            QMessageBox.critical(self, "Errore", f"Impossibile salvare il grafico:\n{exc}")


def _class_name(value: float, classes) -> str:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "n/d"
    if not math.isfinite(v):
        return "n/d"
    for limit, italian, _english in classes:
        if v < limit:
            return italian
    return classes[-1][1]
