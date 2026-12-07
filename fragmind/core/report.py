# SPDX-License-Identifier: GPL-3.0-or-later
"""Generazione del report scientifico PDF della mappatura manuale.

Il report contiene: copertina, metodologia, calibrazione, immagine originale e
blocchi tracciati, statistiche medie e modali della ROI, classi di
arrotondamento Powers (1953) e sfericità di proiezione Riley, grafici, matrice areale,
tabella completa dei blocchi, limitazioni e riferimenti.

La generazione avviene interamente offline su CPU e in un worker separato
quando richiamata dall'interfaccia.
"""

from __future__ import annotations

import io
import json
import math
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from xml.sax.saxutils import escape

import cv2
import matplotlib
import numpy as np
from matplotlib.figure import Figure

from fragmind import __version__
from .block_metrics import (
    FOLK_SIZE_CLASSES_MM,
    ROUNDNESS_CLASSES,
    SIZE_CLASSES_MM,
    SPHERICITY_CLASSES,
    convert_summary,
    roi_summary,
    size_class_distribution,
)
from .calibration import calibration_uncertainty
from .citations import CITATIONS_USED, references_for
from .georef import georef_summary
from .imageio import label_color, load_image, to_display_rgb
from .manual_methodology import (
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
from .models import Block, ImageRecord
from .overlaps import unresolved_overlap_fraction
from .privacy import basename, scrub_paths

ProgressFn = Optional[Callable[[int, str], None]]

TEAL = "#1e5f6b"
AMBER = "#c2761a"
INK = "#1b2430"
MUTED = "#5b6775"

_FONT = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"
_FONT_ITALIC = "Helvetica-Oblique"


def _report(progress: ProgressFn, pct: int, msg: str) -> None:
    if progress is not None:
        try:
            progress(int(pct), msg)
        except Exception:
            pass


def _register_fonts() -> None:
    global _FONT, _FONT_BOLD, _FONT_ITALIC
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        base = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        regular = base / "DejaVuSans.ttf"
        bold = base / "DejaVuSans-Bold.ttf"
        italic = base / "DejaVuSans-Oblique.ttf"
        bold_italic = base / "DejaVuSans-BoldOblique.ttf"
        if regular.exists():
            pdfmetrics.registerFont(TTFont("FM", str(regular)))
            if bold.exists():
                pdfmetrics.registerFont(TTFont("FM-Bold", str(bold)))
            if italic.exists():
                pdfmetrics.registerFont(TTFont("FM-Italic", str(italic)))
            if bold_italic.exists():
                pdfmetrics.registerFont(TTFont("FM-BoldItalic", str(bold_italic)))
            pdfmetrics.registerFontFamily(
                "FM",
                normal="FM",
                bold="FM-Bold" if bold.exists() else "FM",
                italic="FM-Italic" if italic.exists() else "FM",
                boldItalic="FM-BoldItalic" if bold_italic.exists() else ("FM-Bold" if bold.exists() else "FM"),
            )
            _FONT, _FONT_BOLD, _FONT_ITALIC = "FM", "FM-Bold" if bold.exists() else "FM", "FM-Italic" if italic.exists() else "FM"
    except Exception:
        _FONT, _FONT_BOLD, _FONT_ITALIC = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"


def _styles():
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
    from reportlab.lib.styles import ParagraphStyle

    base = ParagraphStyle(
        "Body",
        fontName=_FONT,
        fontSize=9,
        leading=12.6,
        textColor=colors.HexColor(INK),
        alignment=TA_JUSTIFY,
        spaceAfter=4,
    )
    return {
        "title": ParagraphStyle("Title", fontName=_FONT_BOLD, fontSize=26, leading=31, textColor=colors.HexColor(TEAL), spaceAfter=8),
        "subtitle": ParagraphStyle("Subtitle", fontName=_FONT, fontSize=13, leading=18, textColor=colors.HexColor(MUTED), spaceAfter=18),
        "h1": ParagraphStyle("H1", fontName=_FONT_BOLD, fontSize=15, leading=19, textColor=colors.HexColor(TEAL), spaceBefore=10, spaceAfter=7, keepWithNext=True),
        "h2": ParagraphStyle("H2", fontName=_FONT_BOLD, fontSize=10.5, leading=14, textColor=colors.HexColor(INK), spaceBefore=7, spaceAfter=3, keepWithNext=True),
        "body": base,
        "small": ParagraphStyle("Small", parent=base, fontSize=7.6, leading=10.2, alignment=0),
        "caption": ParagraphStyle("Caption", parent=base, fontSize=7.8, leading=10.4, textColor=colors.HexColor(MUTED), alignment=TA_CENTER, spaceAfter=8),
        "cell": ParagraphStyle("Cell", parent=base, fontSize=6.6, leading=8.2, alignment=0, spaceAfter=0),
        "cell_header": ParagraphStyle("CellHeader", parent=base, fontSize=6.6, leading=8.2, alignment=0, spaceAfter=0, fontName=_FONT_BOLD, textColor=colors.white),
        "cell_small": ParagraphStyle("CellSmall", parent=base, fontSize=5.9, leading=7.4, alignment=0, spaceAfter=0),
        "cover_note": ParagraphStyle("CoverNote", parent=base, fontSize=8.5, leading=12, textColor=colors.HexColor(MUTED), alignment=TA_CENTER),
    }


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "–"
    if isinstance(value, str):
        return escape(value)
    try:
        v = float(value)
    except (TypeError, ValueError):
        return escape(str(value))
    if not math.isfinite(v):
        return "–"
    if abs(v) >= 10000:
        return f"{v:,.0f}".replace(",", " ")
    if abs(v) >= 100:
        return f"{v:.{max(0, digits - 1)}f}"
    return f"{v:.{digits}f}"


def _p(text: Any, style, bold: bool = False) -> Any:
    from reportlab.platypus import Paragraph

    body = escape(str(text))
    if bold:
        body = f"<b>{body}</b>"
    return Paragraph(body, style)


def _table(rows, col_widths, styles, header: bool = True, font_size: float = 7.0):
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle

    table = Table(rows, colWidths=col_widths, repeatRows=1 if header else 0)
    commands = [
        ("FONTNAME", (0, 0), (-1, -1), _FONT),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("LEADING", (0, 0), (-1, -1), font_size + 2),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d3dc")),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    if header:
        commands += [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(TEAL)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f6f8")]),
        ]
    table.setStyle(TableStyle(commands))
    return table


def _fig_to_buffer(fig: Figure, dpi: int = 150) -> io.BytesIO:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    buf.seek(0)
    return buf


def _add_figure(story, keepalive, fig: Figure, width_cm: float = 16.5, caption: str = "", caption_style=None, dpi: int = 150) -> None:
    from reportlab.platypus import Image, KeepTogether, Spacer

    try:
        buf = _fig_to_buffer(fig, dpi=dpi)
    finally:
        fig.clear()
    keepalive.append(buf)
    w = width_cm * 28.3464567
    from PIL import Image as PILImage

    with PILImage.open(io.BytesIO(buf.getvalue())) as pil:
        ratio = pil.height / float(pil.width)
    buf.seek(0)
    height = w * ratio
    max_height = 21.0 * 28.3464567
    if height > max_height:
        w *= max_height / height
        height = max_height
    parts = [Image(buf, width=w, height=height)]
    if caption:
        parts.append(_p(caption, caption_style))
    else:
        parts.append(Spacer(1, 6))
    story.append(KeepTogether(parts))


def _add_population_note(fig: Figure, note: str) -> None:
    """Dichiara sotto la figura la popolazione usata per quel grafico."""
    if note:
        fig.text(0.5, 0.006, note, ha="center", va="bottom", fontsize=6.6, color=MUTED)


def _make_canvas(project_name: str):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    class NumberedCanvas(canvas.Canvas):
        def __init__(self, *args, **kwargs):
            canvas.Canvas.__init__(self, *args, **kwargs)
            self._saved_page_states = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self._draw_footer(total)
                canvas.Canvas.showPage(self)
            canvas.Canvas.save(self)

        def _draw_footer(self, total: int) -> None:
            width, _height = A4
            self.saveState()
            self.setStrokeColor(colors.HexColor("#c9d3dc"))
            self.setLineWidth(0.4)
            self.line(42, 34, width - 42, 34)
            self.setFont(_FONT, 6.8)
            self.setFillColor(colors.HexColor(MUTED))
            self.drawString(42, 23, f"FRAGMIND {__version__} – {project_name}")
            self.drawRightString(width - 42, 23, f"Pagina {self._pageNumber} / {total}")
            self.restoreState()

    return NumberedCanvas


def _runtime_versions() -> str:
    entries = [f"Python {sys.version.split()[0]}", f"NumPy {np.__version__}", f"OpenCV {cv2.__version__}"]
    try:
        import scipy

        entries.append(f"SciPy {scipy.__version__}")
    except Exception:
        pass
    try:
        import pandas

        entries.append(f"pandas {pandas.__version__}")
    except Exception:
        pass
    try:
        import matplotlib as mpl

        entries.append(f"Matplotlib {mpl.__version__}")
    except Exception:
        pass
    entries.append(platform.platform())
    return "; ".join(entries)


def _len_values(blocks: list[Block], field: str, calibration, unit: str) -> np.ndarray:
    values = []
    for b in blocks:
        v = float(getattr(b, field, float("nan")))
        if calibration is not None and calibration.valid:
            v = calibration.length_in(v, unit)
        values.append(v)
    return np.asarray(values, dtype=float)


def _area_values(blocks: list[Block], calibration, unit: str) -> np.ndarray:
    values = []
    for b in blocks:
        v = float(b.area_px)
        if calibration is not None and calibration.valid:
            v = calibration.area_in(v, unit)
        values.append(v)
    return np.asarray(values, dtype=float)


def _overlay_figure(image_path: Path, blocks: list[Block], roi=None, progress: ProgressFn = None) -> Figure:
    """Figura 2: ritaglio della ROI con numeri scalati sul ritaglio.

    La dimensione del testo è proporzionale alla larghezza del ritaglio, non a
    una figura fissa: su un ritaglio di 600 px e su uno di 3000 px il numero
    occupa la stessa frazione dell'immagine e quindi la stessa dimensione nel
    PDF.  Il disegno è a 1:1 pixel e senza interpolazione, così non si sfoca.
    """
    original = load_image(image_path)
    display = to_display_rgb(original, max_side=3200)
    scale = display.shape[1] / float(original.shape[1])
    h, w = display.shape[:2]
    if roi is not None and len(roi.points) >= 3:
        xs = [float(p[0]) * scale for p in roi.points]
        ys = [float(p[1]) * scale for p in roi.points]
        pad = max(8.0, 0.04 * max(max(xs) - min(xs), max(ys) - min(ys)))
        x0, x1 = max(0, int(min(xs) - pad)), min(w, int(max(xs) + pad))
        y0, y1 = max(0, int(min(ys) - pad)), min(h, int(max(ys) + pad))
    else:
        x0, y0, x1, y1 = 0, 0, w, h
    if x1 <= x0 or y1 <= y0:
        x0, y0, x1, y1 = 0, 0, w, h
    crop = display[y0:y1, x0:x1].copy()
    annotated = crop.copy()
    overlay = crop.copy()
    for block in blocks:
        if len(block.polygon) < 3:
            continue
        pts = np.round(np.asarray(block.visible_polygon or block.polygon, dtype=float) * scale - np.array([x0, y0])).astype(np.int32)
        cv2.fillPoly(overlay, [pts], label_color(int(block.label)))
    annotated = cv2.addWeighted(overlay, 0.30, annotated, 0.70, 0)

    crop_h, crop_w = annotated.shape[:2]
    # OpenCV: FONT_HERSHEY_SIMPLEX a scala 1.0 è alta circa 22 px.  Il 1,8%
    # della larghezza mantiene la stessa dimensione tipografica nel PDF.
    target_px = float(np.clip(0.018 * crop_w, 10.0, 64.0))
    font_scale = target_px / 22.0
    thickness = max(1, int(round(font_scale * 2.0)))
    border = max(1, int(round(font_scale * 3.0)))
    placed: list[tuple[int, int, int, int]] = []

    def overlaps(rect: tuple[int, int, int, int]) -> bool:
        ax0, ay0, ax1, ay1 = rect
        for bx0, by0, bx1, by1 in placed:
            if ax0 < bx1 + 3 and bx0 < ax1 + 3 and ay0 < by1 + 3 and by0 < ay1 + 3:
                return True
        return False

    for block in sorted(blocks, key=lambda b: -float(b.area_px)):
        pts = np.asarray(block.visible_polygon or block.polygon, dtype=float)
        if len(pts) < 3:
            continue
        local = np.round(pts * scale - np.array([x0, y0])).astype(np.int32)
        cv2.polylines(annotated, [local], True, (245, 245, 245), max(1, int(round(font_scale * 1.6))) + 1, cv2.LINE_AA)
        x = int(round(block.label_x * scale - x0)) if math.isfinite(block.label_x) else int(round(block.centroid_x * scale - x0))
        y = int(round(block.label_y * scale - y0)) if math.isfinite(block.label_y) else int(round(block.centroid_y * scale - y0))
        text = str(block.label)
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
        tx = max(border + 1, min(crop_w - tw - border - 1, x - tw // 2))
        base_y = max(th + border + 1, min(crop_h - border - 1, y + th // 2))
        chosen: tuple[int, int, int, int] | None = None
        for step in (0, -1, 1, -2, 2, -3, 3):
            candidate_y = base_y + int(step * (th + 4))
            if candidate_y - th < 1 or candidate_y > crop_h - 2:
                continue
            rect = (tx, candidate_y - th, tx + tw, candidate_y)
            if not overlaps(rect):
                chosen = rect
                break
        if chosen is None:
            chosen = (tx, base_y - th, tx + tw, base_y)
        placed.append(chosen)
        draw_y = chosen[3]
        cv2.putText(annotated, text, (tx, draw_y), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (10, 14, 18), thickness + border, cv2.LINE_AA)
        cv2.putText(annotated, text, (tx, draw_y), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)

    # 1:1 con il ritaglio: nessun ridimensionamento interno e nessuna
    # interpolazione che possa ammorbidire i numeri.
    fig = Figure(figsize=(crop_w / 160.0, crop_h / 160.0), dpi=160)
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(annotated, interpolation="none")
    ax.axis("off")
    return fig


def _distributions_figure(blocks: list[Block], calibration, unit: str, area_label: str, population_note: str = "") -> Figure:
    fig = Figure(figsize=(9.2, 5.4))
    fig.patch.set_facecolor("white")
    axes = fig.subplots(2, 2)
    deq = _len_values(blocks, "eq_diameter_px", calibration, unit)
    area = _area_values(blocks, calibration, unit)
    roundness = np.asarray([b.roundness for b in blocks], dtype=float)
    riley = np.asarray([b.riley_sphericity for b in blocks], dtype=float)

    def hist(ax, values, title, xlabel, color, boundaries=(), log_x=False):
        vals = values[np.isfinite(values) & (values > 0)] if log_x else values[np.isfinite(values)]
        if vals.size:
            if log_x:
                lo, hi = float(np.min(vals)), float(np.max(vals))
                if lo <= 0 or hi / lo < 1.05:
                    lo, hi = max(lo * 0.8, 1e-9), hi * 1.25
                bins = np.logspace(np.log10(lo), np.log10(hi), min(18, max(5, int(np.sqrt(vals.size)) + 1)))
            else:
                bins = min(30, max(5, int(np.sqrt(max(vals.size, 1)))))
            ax.hist(vals, bins=bins, color=color, edgecolor="white", alpha=0.88)
            ax.axvline(float(np.mean(vals)), color=INK, linewidth=0.9, linestyle="--", label="media")
            ax.axvline(float(np.median(vals)), color=MUTED, linewidth=0.9, linestyle=":", label="mediana")
            if log_x:
                ax.set_xscale("log")
        for value in boundaries:
            ax.axvline(float(value), color="#9aa7b2", linewidth=0.6, linestyle="-.")
        ax.set_title(title, fontsize=8.5, color=INK)
        ax.set_xlabel(xlabel, fontsize=7.5)
        ax.set_ylabel("Numero di blocchi", fontsize=7.5)
        ax.grid(alpha=0.22, linewidth=0.6, which="both")
        ax.tick_params(labelsize=6.5)
        if vals.size:
            ax.legend(fontsize=5.5, loc="upper right")

    hist(axes[0, 0], deq, "Diametro equivalente (scala log)", f"D_eq ({unit})", TEAL, log_x=True)
    hist(axes[0, 1], area, "Area proiettata (scala log)", f"Area ({area_label})", AMBER, log_x=True)
    hist(axes[1, 0], roundness, "Arrotondamento (apertura Wadell)", "Arrotondamento (0–1)", "#8a6fbf", [0.12, 0.17, 0.25, 0.35, 0.49, 0.70])
    hist(axes[1, 1], riley, "Sfericità di proiezione (Riley)", "sqrt(Di/Dc) (0–1)", "#3d8b62")
    fig.suptitle("Distribuzioni delle metriche 2D nella ROI", fontsize=10, color=INK)
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    _add_population_note(fig, population_note)
    return fig


def _size_class_figure(values_mm: list[float], areas_mm2: list[float]) -> Figure:
    """Distribuzione di D_eq negli schemi Udden-Wentworth/Blair e Folk."""
    fig = Figure(figsize=(9.6, 4.1))
    fig.patch.set_facecolor("white")
    panels = (
        ("Udden–Wentworth (1922) / Blair & McPherson (1999)", SIZE_CLASSES_MM),
        ("Folk (1980)", FOLK_SIZE_CLASSES_MM),
    )
    axes = fig.subplots(1, 2)
    for ax, (title, classes) in zip(axes, panels):
        rows = size_class_distribution(values_mm, areas_mm2, classes=classes)
        occupied = [i for i, row in enumerate(rows) if row["n"] > 0]
        if occupied:
            low = max(0, min(occupied) - 1)
            high = min(len(rows) - 1, max(occupied) + 1)
            rows = rows[low : high + 1]
        labels = [row["class"].split(" (")[0] for row in rows]
        x = np.arange(len(rows))
        pct = np.asarray([row["pct"] for row in rows], dtype=float)
        area_pct = np.asarray([row["area_pct"] for row in rows], dtype=float)
        ax.bar(x, pct, color=TEAL, width=0.62, edgecolor="white", alpha=0.88, label="% per numero")
        if np.isfinite(area_pct).any():
            ax.plot(x, area_pct, "o-", color=AMBER, markersize=3.8, linewidth=1.0, label="% per area proiettata")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=55 if len(rows) > 4 else 0, ha="right" if len(rows) > 4 else "center", fontsize=5.8)
        ax.set_ylabel("% sul totale dei blocchi", fontsize=7.2)
        ax.set_title(title, fontsize=8.3, color=INK)
        ax.grid(alpha=0.2, axis="y", linewidth=0.5)
        ax.tick_params(axis="y", labelsize=6.3)
        top = float(np.max(pct)) if pct.size else 0.0
        if np.isfinite(area_pct).any():
            top = max(top, float(np.nanmax(area_pct)))
        ax.set_ylim(0, max(10.0, top * 1.22))
        ax.legend(fontsize=5.6, loc="upper right", framealpha=0.9)
    fig.suptitle("Distribuzione di D_eq nelle classi granulometriche", fontsize=9.6, color=INK)
    fig.tight_layout()
    return fig


def _shape_figure(blocks: list[Block], calibration, unit: str, population_note: str = "") -> Figure:
    fig = Figure(figsize=(9.4, 3.6))
    fig.patch.set_facecolor("white")
    ax, ax_r, ax_s = fig.subplots(1, 3, gridspec_kw={"width_ratios": [1.5, 1.0, 1.0]})
    roundness = np.asarray([b.roundness for b in blocks], dtype=float)
    riley = np.asarray([b.riley_sphericity for b in blocks], dtype=float)
    deq = _len_values(blocks, "eq_diameter_px", calibration, unit)
    valid = np.isfinite(roundness) & np.isfinite(riley) & np.isfinite(deq)
    if valid.any():
        sc = ax.scatter(roundness[valid], riley[valid], c=deq[valid], s=24, cmap="viridis", alpha=0.9, edgecolors="none")
        cb = fig.colorbar(sc, ax=ax, fraction=0.05, pad=0.03)
        cb.set_label(f"D_eq ({unit})", fontsize=6.5)
        cb.ax.tick_params(labelsize=5.8)
    for value in (0.12, 0.17, 0.25, 0.35, 0.49, 0.70):
        ax.axvline(value, color="#b6c1ca", linewidth=0.6, linestyle="--")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Arrotondamento (Powers 1953)", fontsize=7.5)
    ax.set_ylabel("Sfericità di proiezione Riley", fontsize=7.5)
    ax.set_title("Forma 2D dei blocchi", fontsize=8.5, color=INK)
    ax.grid(alpha=0.15, linewidth=0.5)
    ax.tick_params(labelsize=6.5)

    def bars(axis, values, classes, title, color_map):
        names = [item[1] for item in classes]
        counts = []
        for name in names:
            counts.append(sum(1 for v in values if _class_name(v, classes) == name))
        y = np.arange(len(names))
        axis.barh(y, counts, color=[color_map(i) for i in range(len(names))], edgecolor="white", height=0.72)
        axis.set_yticks(y)
        axis.set_yticklabels(names, fontsize=5.8)
        axis.invert_yaxis()
        axis.set_xlabel("Numero di blocchi", fontsize=7)
        axis.set_title(title, fontsize=8.5, color=INK)
        axis.grid(alpha=0.18, axis="x", linewidth=0.5)
        axis.tick_params(labelsize=5.8)

    round_colors = ["#8a5a5a", "#b44b4b", "#c06a45", "#c58b41", "#a79a45", "#6f9a5b", "#3f8662"]
    bars(ax_r, roundness, ROUNDNESS_CLASSES, "Classi di arrotondamento", lambda i: round_colors[i % len(round_colors)])
    vals = riley[np.isfinite(riley)]
    ax_s.hist(vals, bins=min(16, max(5, int(np.sqrt(max(vals.size, 1))))), color="#3d8b62", edgecolor="white", alpha=0.88)
    ax_s.set_xlim(0, 1)
    ax_s.set_xlabel("Riley sqrt(Di/Dc)", fontsize=7)
    ax_s.set_ylabel("Numero di blocchi", fontsize=7)
    ax_s.set_title("Sfericità di proiezione", fontsize=8.5, color=INK)
    ax_s.grid(alpha=0.2, linewidth=0.5)
    ax_s.tick_params(labelsize=6.5)
    fig.tight_layout(rect=(0, 0.045, 1, 1))
    _add_population_note(fig, population_note)
    return fig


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


def _axes_figure(blocks: list[Block], calibration, unit: str, population_note: str = "") -> Figure:
    fig = Figure(figsize=(9.4, 3.5))
    fig.patch.set_facecolor("white")
    ax1, ax2 = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.1, 1.0]})
    L = _len_values(blocks, "feret_max_px", calibration, unit)
    W = _len_values(blocks, "feret_min_px", calibration, unit)
    bins = min(25, max(5, int(np.sqrt(max(len(blocks), 1)))))
    for values, label, color in ((L, "L (Feret massimo)", TEAL), (W, "W (Feret minimo)", AMBER)):
        vals = values[np.isfinite(values)]
        if vals.size:
            ax1.hist(vals, bins=bins, alpha=0.45, label=label, color=color, edgecolor="white")
    ax1.set_xlabel(f"Lunghezza ({unit})", fontsize=7.5)
    ax1.set_ylabel("Numero di blocchi", fontsize=7.5)
    ax1.set_title("Diametri di Feret", fontsize=8.5, color=INK)
    ax1.grid(alpha=0.2, linewidth=0.6)
    ax1.tick_params(labelsize=6.5)
    if np.isfinite(L).any():
        ax1.legend(fontsize=6, loc="upper right")

    valid = np.isfinite(L) & np.isfinite(W)
    if valid.any():
        sc = ax2.scatter(L[valid], W[valid], c=np.asarray([b.riley_sphericity for b in blocks])[valid], s=24, cmap="viridis", alpha=0.9, edgecolors="none")
        cb = fig.colorbar(sc, ax=ax2, fraction=0.05, pad=0.03)
        cb.set_label("Riley", fontsize=6.5)
        cb.ax.tick_params(labelsize=5.8)
        maxv = float(np.nanmax(np.r_[L[valid], W[valid]]))
        ax2.plot([0, maxv], [0, maxv], color="#9aa7b2", linewidth=0.7, linestyle="--")
    ax2.set_xlabel(f"L ({unit})", fontsize=7.5)
    ax2.set_ylabel(f"W ({unit})", fontsize=7.5)
    ax2.set_title("L vs W, colore = Riley", fontsize=8.5, color=INK)
    ax2.grid(alpha=0.2, linewidth=0.6)
    ax2.tick_params(labelsize=6.5)
    fig.tight_layout(rect=(0, 0.045, 1, 1))
    _add_population_note(fig, population_note)
    return fig


def _matrix_figure(summary: dict[str, Any], blocks: list[Block], population_note: str = "") -> Figure:
    fig = Figure(figsize=(9.0, 2.9))
    fig.patch.set_facecolor("white")
    ax1, ax2 = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.0, 1.4]})
    matrix = summary.get("matrix", {}) or {}
    fraction = float(matrix.get("matrix_fraction", float("nan")))
    covered = float(matrix.get("block_fraction", float("nan")))
    if math.isfinite(fraction) and math.isfinite(covered):
        ax1.barh([0], [100.0 * covered], color=AMBER, height=0.5, label="blocchi")
        ax1.barh([0], [100.0 * fraction], left=[100.0 * covered], color="#6f8fa3", height=0.5, label="matrice")
        ax1.set_xlim(0, 100)
        ax1.set_yticks([])
        ax1.set_xlabel("Percentuale dell'area della ROI (%)", fontsize=7.5)
        ax1.set_title("Copertura areale", fontsize=8.5, color=INK)
        ax1.legend(fontsize=6, loc="lower right", ncol=2)
        ax1.text(100.0 * covered / 2.0, 0, f"{100.0*covered:.1f}%", ha="center", va="center", fontsize=7, color="white")
        ax1.text(min(99.0, 100.0 * covered + 100.0 * fraction / 2.0), 0, f"{100.0*fraction:.1f}%", ha="center", va="center", fontsize=7, color="white")
    else:
        ax1.text(0.5, 0.5, "Matrice non disponibile", ha="center", va="center", transform=ax1.transAxes, fontsize=8, color=MUTED)
        ax1.axis("off")
    gap = matrix.get("gap", {}) or {}
    if gap.get("ok"):
        resolution = float(gap.get("resolution_px") or 1.0)
        mean_px = float(gap.get("mean_px", float("nan")))
        contacts = int(gap.get("n_contacts", 0))
        n_blocks = int(gap.get("n_blocks", 0))
        if math.isfinite(mean_px) and mean_px < resolution:
            ax2.text(
                0.5,
                0.5,
                f"Spazio interblocco < risoluzione\nmedia {mean_px:.2f} px · {contacts} su {n_blocks} a contatto\n"
                "misura il tracciamento, non uno spazio fisico",
                ha="center",
                va="center",
                transform=ax2.transAxes,
                fontsize=7.6,
                color=MUTED,
            )
            ax2.axis("off")
        else:
            ax2.bar(["media", "mediana", "min", "max"], [gap.get("mean", np.nan), gap.get("median", np.nan), gap.get("min", np.nan), gap.get("max", np.nan)], color=TEAL, alpha=0.8)
            ax2.set_ylabel(f"Spazio ({summary.get('unit', 'px')})", fontsize=7.5)
            ax2.set_title(f"Spazio interblocco · contatti: {contacts} su {n_blocks}", fontsize=8.5, color=INK)
            ax2.grid(alpha=0.2, axis="y", linewidth=0.6)
            ax2.tick_params(labelsize=6.5)
    else:
        ax2.text(0.5, 0.5, "Spazio interblocco non disponibile\n(serve più di un blocco)", ha="center", va="center", transform=ax2.transAxes, fontsize=8, color=MUTED)
        ax2.axis("off")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    _add_population_note(fig, population_note)
    return fig


def generate_pdf_report(
    output_path: str | Path,
    *,
    project_name: str,
    image: ImageRecord,
    image_path: str | Path,
    blocks: list[Block],
    unit: str = "mm",
    include_full_table: bool = True,
    eq_threshold_px: float = 20.0,
    project_notes: str = "",
    image_notes: str = "",
    events: Optional[list[dict]] = None,
    progress: ProgressFn = None,
) -> Path:
    """Genera il report PDF della mappatura manuale per una singola immagine."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import CondPageBreak, PageBreak, SimpleDocTemplate, Spacer, Table, TableStyle

    _register_fonts()
    styles = _styles()
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    calibration = image.calibration
    calibrated = calibration is not None and calibration.valid
    roi = image.roi if image.roi is not None and image.roi.valid else None

    _report(progress, 5, "Statistiche della ROI")
    raw_summary = roi_summary(
        blocks,
        roi,
        (image.height, image.width),
        unit if calibrated else "px",
        eq_threshold_px=eq_threshold_px if eq_threshold_px and eq_threshold_px > 0 else None,
    )
    raw_summary_all = roi_summary(blocks, roi, (image.height, image.width), unit if calibrated else "px")
    summary = convert_summary(raw_summary, calibration, unit)
    summary_all = convert_summary(raw_summary_all, calibration, unit)
    unit_label = summary.get("unit", "px")
    area_label = summary.get("area_unit", "px²")
    matrix = summary.get("matrix", {}) or {}
    threshold_value = float(eq_threshold_px) if eq_threshold_px and float(eq_threshold_px) > 0 else 0.0
    selected_blocks = [b for b in blocks if float(b.eq_diameter_px) >= threshold_value]
    if threshold_value > 0:
        population_note = (
            f"N = {len(selected_blocks)} blocchi con D_eq ≥ {threshold_value:g} px "
            f"su {len(blocks)} tracciati nella ROI"
        )
    else:
        population_note = f"N = {len(selected_blocks)} blocchi tracciati nella ROI (nessuna soglia D_eq)"
    all_blocks_note = f"Tutti i {len(blocks)} blocchi tracciati nella ROI; nessuna soglia applicata"

    story: list[Any] = []
    keepalive: list[io.BytesIO] = []
    figure_no = [0]

    def next_figure() -> int:
        figure_no[0] += 1
        return figure_no[0]

    generated = datetime.now(timezone.utc).astimezone().replace(microsecond=0)
    doc = SimpleDocTemplate(
        str(out),
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.55 * cm,
        bottomMargin=1.65 * cm,
        title=f"FRAGMIND – {image.name}",
        author="FRAGMIND",
        subject="Mappatura manuale dei blocchi – report scientifico",
        creator=f"FRAGMIND {__version__}",
    )
    content_width = doc.width

    # --------------------------------------------------------------- copertina
    story.append(Spacer(1, 1.2 * cm))
    story.append(_p("FRAGMIND", styles["title"]))
    story.append(_p("Mappatura manuale dei blocchi", styles["subtitle"]))
    story.append(_p("Report scientifico delle forme e della matrice", styles["h1"]))
    story.append(
        _p(
            "Misure 2D apparenti · poligoni tracciati dall'operatore · nessuna segmentazione automatica · nessuna stima di volume",
            styles["cover_note"],
        )
    )
    story.append(Spacer(1, 0.5 * cm))
    roi_text = "Nessuna – tutta l'immagine"
    if roi is not None:
        roi_text = f"{roi.area_px:,.0f} px²".replace(",", " ")
        if calibrated:
            roi_text += f" · {calibration.area_in(roi.area_px, unit):,.2f} {unit}²".replace(",", " ")
        roi_text += f" · {100.0 * roi.area_px / max(1, image.width * image.height):.1f}% dell'immagine"
    cover_rows = [
        ["Progetto", project_name],
        ["Immagine", image.name],
        ["File originale", basename(image.original_name)],
        ["Data di generazione", generated.strftime("%d/%m/%Y %H:%M:%S %Z")],
        ["Blocchi analizzati", str(len(blocks))],
        ["ROI delle statistiche", roi_text],
        ["Unità delle misure", unit_label],
        ["Calibrazione", calibration.describe() if calibrated else "Nessuna – misure in pixel"],
        ["Dimensioni immagine", f"{image.width} × {image.height} px, {image.bit_depth} bit"],
        ["Risoluzione al suolo (GSD)", f"{calibration.gsd_cm_px:.4g} cm/px" if calibrated else "n/d (immagine non calibrata)"],
        ["Incertezza di scala", f"{calibration_uncertainty(calibration):.2f} % su lunghezze, {2 * calibration_uncertainty(calibration):.2f} % su aree" if calibrated else "n/d"],
    ]
    cover_table = Table(
        [[_p(a, styles["cell"], bold=True), _p(b, styles["cell"])] for a, b in cover_rows],
        colWidths=[4.0 * cm, 10.2 * cm],
    )
    cover_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#dde4ea")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(cover_table)
    story.append(Spacer(1, 0.7 * cm))
    story.append(_p("Elaborazione locale e offline su CPU · immagini originali conservate · risultati riproducibili", styles["cover_note"]))
    story.append(PageBreak())

    # -------------------------------------------------------------- metodo
    story.append(_p("1. Metodo e limiti di lettura", styles["h1"]))
    for paragraph in METHOD_TEXT.strip().split("\n\n"):
        if paragraph.strip():
            story.append(_p(paragraph.strip().replace("\n", " "), styles["body"]))
    for title, text in (
        ("1.1 Calibrazione metrica [purinton2019]", CALIBRATION_TEXT),
        ("1.2 Tracciamento manuale e undo/redo [douglas1973]", TRACING_TEXT),
        ("1.3 Definizione delle misure [freeman1975; riley1941; barrett1980; toussaint1983]", MORPHOMETRY_TEXT),
        ("1.4 Arrotondamento e classi Powers [wadell1932; powers1953; roussillon2009]", ROUNDNESS_TEXT),
        ("1.5 Sfericità di proiezione [riley1941; krumbein1941]", SPHERICITY_TEXT),
        ("1.6 Matrice e spazio interblocco", MATRIX_TEXT),
        ("1.7 Riproducibilità [purinton2019]", REPRODUCIBILITY_TEXT),
        (
            "1.8 Classi granulometriche [wentworth1922; blair1999; folk1980]",
            "La classificazione usa i limiti Udden–Wentworth (1922) per sabbia, silt e argilla e la "
            "suddivisione della ghiaia di Blair & McPherson (1999) per ghiaia, ciottoli e massi. "
            "Per il confronto, lo schema Folk (1980) adotta gli stessi rapporti dimensionali ma "
            "denomina granuli, ciottoli, ciottoli grossi e massi e distingue cinque classi di sabbia "
            "e tre di silt. Il diametro classificato è D_eq della proiezione, non l'asse intermedio "
            "misurato su setaccio: la corrispondenza con una granulometria di campo resta indicativa.",
        ),
    ):
        story.append(_p(title, styles["h2"]))
        story.append(_p(text.strip().replace("\n", " "), styles["body"]))
    story.append(_p("Riferimenti", styles["h2"]))
    for ref in references_for(CITATIONS_USED):
        story.append(_p(f"• {ref}", styles["small"]))
    story.append(PageBreak())

    # ------------------------------------------------------------ statistiche
    _report(progress, 22, "Riepilogo della ROI")
    story.append(_p("2. Riepilogo della ROI", styles["h1"]))
    story.append(
        _p(
            f"Sono analizzati {summary.get('n', len(blocks))} blocchi nella ROI con D_eq ≥ "
            f"{eq_threshold_px:g} px; {summary.get('threshold', {}).get('n_excluded', 0)} blocchi "
            f"sono esclusi dal troncamento per risoluzione. La tabella riporta N, mediana con IC 95% "
            f"bootstrap (2000 ricampionamenti), IQR, media aritmetica, media geometrica, deviazione "
            f"standard (n−1), minimo, massimo e moda KDE. La moda delle taglie usa il logaritmo; per "
            f"forma e arrotondamento usa una KDE lineare. Le statistiche per area proiettata sono "
            f"separate e non sono volumetriche. Le Figure 3–5 usano la stessa popolazione del "
            f"riepilogo ({population_note}); la Figura 2 e la tabella della sezione 6 mostrano tutti "
            f"i blocchi tracciati. La matrice della sezione 5 è calcolata su tutti i blocchi "
            f"tracciati, non sulla sola popolazione con soglia.",
            styles["body"],
        )
    )
    summary_rows = [["Metrica", "N", "Mediana [IC 95%]", "IQR", "Media", "Media geom.", "DS", "Min", "Max", "Moda KDE [IC 95%]"]]
    for key, label in (
        ("area", f"Area ({area_label})"),
        ("deq", f"D_eq ({unit_label})"),
        ("L", f"L Feret max ({unit_label})"),
        ("W", f"W Feret min ({unit_label})"),
        ("riley", "Riley sqrt(Di/Dc) (0–1)"),
        ("roundness", "Arrotondamento (0–1)"),
    ):
        stats = summary.get(key, {}) or {}
        median_ci = stats.get("median_ci") or (float("nan"), float("nan"))
        mode_ci = stats.get("mode_ci") or (float("nan"), float("nan"))
        summary_rows.append(
            [
                label,
                str(stats.get("n", 0)),
                f"{_fmt(stats.get('median'))} [{_fmt(median_ci[0])}–{_fmt(median_ci[1])}]",
                _fmt(stats.get("iqr")),
                _fmt(stats.get("mean")),
                _fmt(stats.get("geometric_mean")),
                _fmt(stats.get("std")),
                _fmt(stats.get("min")),
                _fmt(stats.get("max")),
                f"{_fmt(stats.get('mode'))} [{_fmt(mode_ci[0])}–{_fmt(mode_ci[1])}]",
            ]
        )
    widths = [3.5, 0.8, 3.4, 1.3, 1.5, 1.6, 1.3, 1.3, 1.4, 3.4]
    scale = content_width / sum(widths) / 28.3464567
    story.append(_table([[ _p(c, styles["cell_header"]) if i == 0 else _p(c, styles["cell_small"]) for c in row] for i, row in enumerate(summary_rows)], [w * scale * 28.3464567 for w in widths], styles, font_size=5.4))
    story.append(Spacer(1, 5))
    # Percentili e confronto senza soglia
    percentile_rows = [["Metrica", "D16", "D50", "D84", "N senza soglia", "Mediana senza soglia", "Moda senza soglia"]]
    for key, label in (("area", "Area"), ("deq", "D_eq"), ("L", "L"), ("W", "W")):
        stats = summary.get(key, {}) or {}
        all_stats = summary_all.get(key, {}) or {}
        percentile_rows.append([
            label,
            _fmt(stats.get("d16")),
            _fmt(stats.get("d50")),
            _fmt(stats.get("d84")),
            str(all_stats.get("n", 0)),
            _fmt(all_stats.get("median")),
            _fmt(all_stats.get("mode")),
        ])
    widths = [3.0, 1.7, 1.7, 1.7, 2.2, 3.0, 3.0]
    scale = content_width / sum(widths) / 28.3464567
    story.append(_table([[ _p(c, styles["cell_header"]) if i == 0 else _p(c, styles["cell"]) for c in row] for i, row in enumerate(percentile_rows)], [w * scale * 28.3464567 for w in widths], styles, font_size=6.2))
    story.append(Spacer(1, 5))
    # Statistiche pesate per area proiettata
    area_rows = [["Per area proiettata", "N", "Mediana", "IQR", "Media", "DS"]]
    for key, label in (("area", f"Area ({area_label})"), ("deq", f"D_eq ({unit_label})"), ("L", f"L ({unit_label})"), ("W", f"W ({unit_label})"), ("roundness", "Arrotondamento")):
        stats = (summary.get("by_area", {}) or {}).get(key, {}) or {}
        area_rows.append([label, str(stats.get("n", 0)), _fmt(stats.get("median")), _fmt(stats.get("iqr")), _fmt(stats.get("mean")), _fmt(stats.get("std"))])
    widths = [4.5, 1.0, 2.0, 1.7, 2.0, 1.7]
    scale = content_width / sum(widths) / 28.3464567
    story.append(_table([[ _p(c, styles["cell_header"]) if i == 0 else _p(c, styles["cell"]) for c in row] for i, row in enumerate(area_rows)], [w * scale * 28.3464567 for w in widths], styles, font_size=6.2))
    story.append(
        _p(
            "La moda KDE dipende dalla banda dichiarata; gli IC bootstrap sono indicativi e non "
            "correggono il troncamento per risoluzione. La tabella «per area» pesa ogni blocco con la "
            "sua area proiettata: descrive la superficie, non il volume. Le classi Powers hanno ampiezze "
            "diverse e non si riporta una «classe modale». I valori n/d dipendono dal raggio inscritto.",
            styles["caption"],
        )
    )

    # ---------------------------------------------------------------- classi
    story.append(_p("2.1 Classi di arrotondamento", styles["h2"]))
    class_rows = [["Classe Powers", "N", "%", "Ampiezza", "Densità / unità"]]
    for item in summary.get("roundness_classes", []) or []:
        class_rows.append([
            item.get("class", ""),
            str(item.get("n", 0)),
            _fmt(item.get("pct"), 1),
            _fmt(item.get("width"), 2),
            _fmt(item.get("density"), 1),
        ])
    widths = [6.8, 1.5, 1.5, 1.8, 2.2]
    scale = content_width / sum(widths) / 28.3464567
    story.append(_table([[ _p(c, styles["cell_header"]) if i == 0 else _p(c, styles["cell"]) for c in row] for i, row in enumerate(class_rows)], [w * scale * 28.3464567 for w in widths], styles, font_size=6.8))
    story.append(Spacer(1, 4))
    story.append(
        _p(
            "Le classi Powers hanno ampiezze diverse: le densità sono normalizzate per ampiezza e non "
            "si cerca una «classe modale». I valori <0,12 sono riportati come fuori scala, non come "
            "«molto angolosi». Le classi sono descrittive e dipendono dalla risoluzione e dal tracciamento.",
            styles["caption"],
        )
    )

    # --------------------------------------------------- classi granulometriche
    if calibrated:
        story.append(_p("2.2 Classi granulometriche Udden–Wentworth / Blair & McPherson e Folk", styles["h2"]))
        threshold = float(eq_threshold_px) if eq_threshold_px and eq_threshold_px > 0 else 0.0
        selected = [b for b in blocks if float(b.eq_diameter_px) >= threshold]
        deq_mm = [calibration.length_in(float(b.eq_diameter_px), "mm") for b in selected]
        areas_mm2 = [calibration.area_in(float(b.area_px), "mm") for b in selected]
        story.append(
            _p(
                "La stessa popolazione è classificata con due schemi: Udden–Wentworth (1922) con la ghiaia "
                "suddivisa da Blair & McPherson (1999) e Folk (1980), che usa gli stessi rapporti "
                "dimensionali ma nomi e suddivisioni diverse per sabbia, silt e ghiaia. La tabella riporta "
                "lo schema Udden–Wentworth; la figura confronta le due letture per numero e per area proiettata.",
                styles["body"],
            )
        )
        size_rows = [["Classe (limiti in mm)", "N", "% numero", "% area proiettata"]]
        for item in size_class_distribution(deq_mm, areas_mm2):
            if item["n"] == 0:
                continue
            size_rows.append([
                item["class"],
                str(item["n"]),
                _fmt(item["pct"], 1),
                _fmt(item["area_pct"], 1),
            ])
        widths = [7.5, 1.5, 2.0, 2.5]
        scale = content_width / sum(widths) / 28.3464567
        story.append(_table([[ _p(c, styles["cell_header"]) if i == 0 else _p(c, styles["cell"]) for c in row] for i, row in enumerate(size_rows)], [w * scale * 28.3464567 for w in widths], styles, font_size=6.8))
        story.append(Spacer(1, 4))
        story.append(
            _p(
                "Classificazione Udden–Wentworth (1922) con suddivisione della ghiaia di Blair & McPherson "
                "(1999), limiti in mm dal prospetto USGS SIR 2019-5073. D_eq è il diametro equivalente "
                "della proiezione, non l'asse intermedio misurato su setaccio: la corrispondenza con la "
                "granulometria di campo è indicativa. Classi con N=0 omesse.",
                styles["caption"],
            )
        )
        story.append(Spacer(1, 5))
        _add_figure(
            story,
            keepalive,
            _size_class_figure(deq_mm, areas_mm2),
            16.8,
            f"Figura {next_figure()}. Distribuzione di D_eq nelle classi Udden–Wentworth/Blair & McPherson "
            "e Folk (1980): barre = percentuale per numero, linea = percentuale per area proiettata. "
            f"Sono mostrate le classi occupate e quelle immediatamente adiacenti. Popolazione: {population_note}.",
            styles["caption"],
        )

    # --------------------------------------------------------------- immagini
    _report(progress, 30, "Immagine e blocchi tracciati")
    story.append(PageBreak())
    story.append(_p("3. Immagine e blocchi tracciati", styles["h1"]))
    try:
        _add_figure(
            story,
            keepalive,
            _overlay_figure(Path(image_path), blocks, roi, progress),
            16.8,
            f"Figura {next_figure()}. Ritaglio della ROI con i poligoni visibili e la numerazione. "
            "Il riempimento è solo visivo; le misure sono calcolate sul poligono visibile. "
            f"Sono mostrati tutti i {len(blocks)} blocchi tracciati.",
            styles["caption"],
        )
    except Exception as exc:
        story.append(_p(f"Impossibile incorporare l'immagine: {exc}", styles["small"]))

    # ---------------------------------------------------------------- grafici
    _report(progress, 40, "Grafici delle distribuzioni")
    story.append(_p("4. Distribuzioni e forma", styles["h1"]))
    if selected_blocks:
        story.append(
            _p(
                f"Le Figure 3–5 usano la popolazione del riepilogo: {population_note}. "
                f"I {len(blocks) - len(selected_blocks)} blocchi esclusi dalla soglia restano nella "
                "tabella della sezione 6 e nella Figura 2, ma non entrano in queste distribuzioni. "
                "Le linee tratteggiate sono la media e la mediana della popolazione dichiarata.",
                styles["body"],
            )
        )
        _add_figure(story, keepalive, _distributions_figure(selected_blocks, calibration, unit_label, area_label, population_note), 16.8, f"Figura {next_figure()}. Distribuzioni di diametro equivalente, area, arrotondamento e sfericità di proiezione; l'asse delle taglie è logaritmico. Popolazione: {population_note}.", styles["caption"])
        _add_figure(story, keepalive, _shape_figure(selected_blocks, calibration, unit_label, population_note), 16.8, f"Figura {next_figure()}. Arrotondamento vs sfericità di proiezione di Riley (colore = D_eq) e distribuzione delle classi Powers. Popolazione: {population_note}.", styles["caption"])
        _add_figure(story, keepalive, _axes_figure(selected_blocks, calibration, unit_label, population_note), 16.8, f"Figura {next_figure()}. Diametri di Feret L e W, con colore = Riley. Sono misure 2D; il terzo asse non è misurato. Popolazione: {population_note}.", styles["caption"])
    else:
        story.append(_p("Nessun blocco disponibile per i grafici.", styles["small"]))

    # --------------------------------------------------------------- matrice
    _report(progress, 52, "Matrice e spazio interblocco")
    story.append(_p("5. Matrice e spazio interblocco", styles["h1"]))
    story.append(
        _p(
            "La matrice è la frazione areale della ROI non coperta dai blocchi. Comprende ombre, fondo e materiale fine: "
            "non è una composizione mineralogica. Lo spazio interblocco è la distanza minima bordo-bordo dal blocco più vicino.",
            styles["body"],
        )
    )
    matrix_rows = [["Voce", "Valore"]]
    if matrix.get("ok"):
        matrix_rows += [
            ["Frazione di matrice", f"{100.0 * float(matrix.get('matrix_fraction', float('nan'))):.1f} %"],
            ["Frazione coperta dai blocchi", f"{100.0 * float(matrix.get('block_fraction', float('nan'))):.1f} %"],
            [f"Area ROI ({area_label})", _fmt(matrix.get("roi_area"), 1)],
            [f"Somma aree visibili ({area_label})", _fmt(matrix.get("block_area"), 1)],
            [f"Area unione visibile ({area_label})", _fmt(matrix.get("covered_area"), 1)],
            [f"Sovrapposizione / somma aree", f"{100.0 * float(matrix.get('overlap_fraction', float('nan'))):.1f} %"],
            ["Metodo di copertura", "geometria esatta (Shapely); ROI dal poligono, non dal raster"],
            ["Invariante", "copertura ≤ somma delle aree"],
        ]
        gap = matrix.get("gap", {}) or {}
        if gap.get("ok"):
            resolution_px = float(gap.get("resolution_px") or 1.0)

            def gap_text(key: str, digits: int = 2) -> str:
                px = gap.get(f"{key}_px")
                try:
                    if px is not None and math.isfinite(float(px)) and float(px) < resolution_px:
                        return "< risoluzione"
                except (TypeError, ValueError):
                    pass
                return _fmt(gap.get(key), digits)

            minimum_text = gap_text("min")
            maximum_text = _fmt(gap.get("max"))
            if minimum_text == "< risoluzione":
                maximum_text = f"< risoluzione – {maximum_text}"
            matrix_rows += [
                [f"Spazio interblocco medio ({unit_label})", gap_text("mean")],
                [f"Spazio interblocco mediano ({unit_label})", gap_text("median")],
                [f"Spazio interblocco min–max ({unit_label})", f"{minimum_text} – {maximum_text}"],
                ["Blocchi a contatto", f"{gap.get('n_contacts', 0)} su {gap.get('n_blocks', 0)}"],
                ["Spazi sotto la risoluzione", str(gap.get("n_below_resolution", 0))],
                ["Risoluzione del tracciamento (1 px)", f"{_fmt(gap.get('resolution', resolution_px), 3)} {unit_label}"],
            ]
            contacts = int(gap.get("n_contacts", 0) or 0)
            gap_blocks = int(gap.get("n_blocks", 0) or 0)
            if gap_blocks and contacts >= 0.5 * gap_blocks:
                story.append(
                    _p(
                        f"Con {contacts} blocchi su {gap_blocks} a contatto, lo spazio interblocco misura "
                        "il criterio con cui sono stati tracciati i bordi, non una distanza fisica tra i clasti.",
                        styles["caption"],
                    )
                )
    else:
        matrix_rows.append(["Matrice", "non disponibile"])
    story.append(_table([[ _p(c, styles["cell_header"]) if i == 0 else _p(c, styles["cell"]) for c in row] for i, row in enumerate(matrix_rows)], [8.0 * cm, content_width - 8.0 * cm], styles, font_size=7.0))
    if blocks:
        story.append(Spacer(1, 4))
        _add_figure(story, keepalive, _matrix_figure(summary, blocks, all_blocks_note), 16.2, f"Figura {next_figure()}. Copertura areale della ROI e spazio interblocco. {all_blocks_note}.", styles["caption"])

    # ---------------------------------------------------------- tabella blocchi
    _report(progress, 62, "Tabella dei blocchi")
    story.append(_p("6. Tabella dei blocchi", styles["h1"]))
    story.append(
        _p(
            f"La tabella elenca tutti i {len(blocks)} blocchi tracciati nella ROI, compresi quelli "
            "esclusi dalla soglia usata per le statistiche e per le Figure 3–5.",
            styles["body"],
        )
    )
    header = ["ID", f"Area ({area_label})", f"L ({unit_label})", f"W ({unit_label})", f"D_eq ({unit_label})", "Riley", "Arrot.", "Classe arrot.", "R (px)", "Aff."]
    rows = [header]
    max_rows = len(blocks) if include_full_table else min(30, len(blocks))
    for b in blocks[:max_rows]:
        area = calibration.area_in(b.area_px, unit) if calibrated else b.area_px
        L = calibration.length_in(b.feret_max_px if math.isfinite(b.feret_max_px) else b.major_px, unit) if calibrated else (b.feret_max_px if math.isfinite(b.feret_max_px) else b.major_px)
        W = calibration.length_in(b.feret_min_px if math.isfinite(b.feret_min_px) else b.mid_px, unit) if calibrated else (b.feret_min_px if math.isfinite(b.feret_min_px) else b.mid_px)
        deq = calibration.length_in(b.eq_diameter_px, unit) if calibrated else b.eq_diameter_px
        rows.append([
            str(b.label),
            _fmt(area, 1),
            _fmt(L, 1),
            _fmt(W, 1),
            _fmt(deq, 1),
            _fmt(b.riley_sphericity, 2),
            _fmt(b.roundness, 2),
            b.roundness_class or "n/d",
            _fmt(b.roundness_radius_px, 1),
            "sì" if b.roundness_reliable else "no",
        ])
    widths = [0.9, 1.7, 1.35, 1.35, 1.55, 1.05, 1.1, 2.3, 1.0, 0.75]
    scale = content_width / sum(widths) / 28.3464567
    story.append(_table([[ _p(c, styles["cell_header"]) if i == 0 else _p(c, styles["cell_small"]) for c in row] for i, row in enumerate(rows)], [w * scale * 28.3464567 for w in widths], styles, font_size=6.0))
    if not include_full_table and len(blocks) > max_rows:
        story.append(_p(f"Mostrati i primi {max_rows} blocchi; la tabella completa è disattivata nelle opzioni del report.", styles["caption"]))
    story.append(Spacer(1, 4))
    story.append(
        _p(
            "L = diametro di Feret massimo; W = diametro di Feret minimo; D_eq = diametro del cerchio di area equivalente. "
            "Riley = sqrt(Di/Dc) con Di inscritto e Dc circoscritto. Arrotondamento = stima di Wadell per apertura "
            "morfologica (0–1), classi Powers (1953); R = raggio inscritto in pixel e Aff. = affidabilità. "
            "Nessun terzo asse è inferito dal Feret minimo.",
            styles["caption"],
        )
    )
    gaps = summary.get("id_gaps") or []
    if gaps:
        story.append(
            _p(
                "Numerazione non continua: mancano gli ID " + ", ".join(str(g) for g in gaps) + ".",
                styles["caption"],
            )
        )

    # ------------------------------------------------------------- limitazioni
    story.append(CondPageBreak(8.0 * cm))
    story.append(_p("7. Limitazioni e uso corretto", styles["h1"]))
    for limitation in LIMITATIONS:
        story.append(_p(f"• {limitation}", styles["body"]))
    unresolved_fraction = unresolved_overlap_fraction(blocks)
    if unresolved_fraction > 0.005:
        story.append(
            _p(
                f"• Sovrapposizioni non risolte: {100.0 * unresolved_fraction:.1f}% dell'area visibile. "
                "Supera la soglia del 0,5%: ricontrollare le decisioni Sopra/Sotto/Errore prima di usare "
                "matrice e statistiche.",
                styles["body"],
            )
        )
    story.append(_p("7.1 Nota interpretativa", styles["h2"]))
    story.append(
        _p(
            "FRAGMIND non ricostruisce le fratture originarie dell'ammasso e non stima volumi. "
            "I blocchi osservati sono il risultato di distacco, trasporto, impatto e alterazione; "
            "forma e matrice possono essere confrontate con ipotesi geologiche, ma non dimostrano da sole "
            "una specifica origine. I confronti tra immagini richiedono protocolli di acquisizione, "
            "calibrazione e tracciamento omogenei.",
            styles["body"],
        )
    )
    if project_notes or image_notes:
        story.append(_p("Note", styles["h2"]))
        if project_notes:
            story.append(_p(f"Progetto: {project_notes}", styles["body"]))
        if image_notes:
            story.append(_p(f"Immagine: {image_notes}", styles["body"]))

    # --------------------------------------------------------------- allegati
    if include_full_table and blocks:
        story.append(PageBreak())
        story.append(_p("Allegato A – Tabella morfometrica completa", styles["h1"]))
        header_full = ["ID", f"Area ({area_label})", f"Perim. ({unit_label})", f"D_eq ({unit_label})", f"L ({unit_label})", f"W ({unit_label})", "Riley", "Circ.", "Solid.", "Orient. (°)", "Arrot.", "R (px)", "Aff.", "Occ. %"]
        full_rows = [header_full]
        for b in blocks:
            def conv_len(v):
                return calibration.length_in(v, unit) if calibrated else v

            area = calibration.area_in(b.area_px, unit) if calibrated else b.area_px
            full_rows.append([
                str(b.label),
                _fmt(area, 2),
                _fmt(conv_len(b.perimeter_px), 2),
                _fmt(conv_len(b.eq_diameter_px), 2),
                _fmt(conv_len(b.feret_max_px if math.isfinite(b.feret_max_px) else b.major_px), 2),
                _fmt(conv_len(b.feret_min_px if math.isfinite(b.feret_min_px) else b.mid_px), 2),
                _fmt(b.riley_sphericity, 3),
                _fmt(b.circularity, 3),
                _fmt(b.solidity, 3),
                _fmt(b.orientation_deg, 1),
                _fmt(b.roundness, 3),
                _fmt(b.roundness_radius_px, 1),
                "sì" if b.roundness_reliable else "no",
                _fmt(100.0 * b.occlusion_fraction, 1),
            ])
        widths = [0.8, 1.6, 1.4, 1.35, 1.25, 1.25, 1.0, 0.95, 1.0, 1.2, 1.0, 0.9, 0.7, 0.9]
        scale = content_width / sum(widths) / 28.3464567
        story.append(_table([[ _p(c, styles["cell_header"]) if i == 0 else _p(c, styles["cell_small"]) for c in row] for i, row in enumerate(full_rows)], [w * scale * 28.3464567 for w in widths], styles, font_size=5.6))
        story.append(_p(f"Unità: {unit_label}. Valori in pixel conservati nel database del progetto. Orientazione dell'asse L nell'intervallo 0–180°.", styles["caption"]))

    story.append(PageBreak())
    story.append(_p("Allegato B – Parametri, ambiente e cronologia", styles["h1"]))
    story.append(_p(f"Unità di visualizzazione: {unit_label} · Calibrazione: {calibration.describe() if calibrated else 'non calibrata'}", styles["small"]))
    story.append(_p(f"Incertezza scala (click + distanza + anisotropia): {calibration_uncertainty(calibration):.2f} % sulle lunghezze, {2 * calibration_uncertainty(calibration):.2f} % sulle aree" if calibrated else "Incertezza scala: n/d", styles["small"]))
    story.append(_p(f"Georeferenziazione: {georef_summary(image.georef)}", styles["small"]))
    story.append(_p(f"Ambiente di esecuzione: {_runtime_versions()}", styles["small"]))
    story.append(_p(f"Data di generazione: {generated.strftime('%d/%m/%Y %H:%M:%S %Z')}", styles["small"]))
    story.append(_p("Percorsi: il report riporta solo il nome del file, mai la directory di origine.", styles["small"]))
    if events:
        ev_rows = [["Data (UTC)", "Azione", "Dettagli"]]
        for ev in events[:40]:
            details = scrub_paths(ev.get("details"))
            if isinstance(details, (dict, list)):
                details = json.dumps(details, ensure_ascii=False)
            ev_rows.append([str(ev.get("timestamp", "")).replace("T", " ")[:16], str(ev.get("action", "")), str(details or "")[:220]])
        story.append(Spacer(1, 5))
        story.append(_table([[ _p(c, styles["cell_header"]) if i == 0 else _p(c, styles["cell_small"]) for c in row] for i, row in enumerate(ev_rows)], [3.6 * cm, 2.7 * cm, 11.2 * cm], styles, font_size=5.9))
    story.append(Spacer(1, 8))
    story.append(_p("Documento generato automaticamente da FRAGMIND. I poligoni e le immagini originali restano nel progetto.", styles["caption"]))

    _report(progress, 80, "Composizione del PDF")
    doc.build(story, canvasmaker=_make_canvas(project_name))
    _report(progress, 100, "Report completato")
    return out
