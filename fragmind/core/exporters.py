# SPDX-License-Identifier: GPL-3.0-or-later
"""Esportazione dei risultati della mappatura manuale in CSV ed Excel.

Le tabelle riportano sempre metodo, unità, calibrazione e criteri di inclusione
della ROI, per evitare interpretazioni improprie. Le misure sono proiezioni 2D
apparenti: nessun volume viene stimato.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd

from fragmind import __version__
from .block_metrics import convert_summary, roi_summary, size_class_distribution
from .calibration import calibration_uncertainty
from .georef import georef_summary
from .models import Block, Calibration, Roi
from .privacy import basename, scrub_paths

UNIT_SYMBOL = {"mm": "mm", "cm": "cm", "m": "m"}


def _clean_value(value: Any) -> Any:
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _fmt_len(value: float, calibration: Optional[Calibration], unit: str) -> float:
    if calibration is not None and calibration.valid:
        return calibration.length_in(value, unit)
    return float(value)


def _fmt_area(value: float, calibration: Optional[Calibration], unit: str) -> float:
    if calibration is not None and calibration.valid:
        return calibration.area_in(value, unit)
    return float(value)


def blocks_dataframe(
    blocks: list[Block],
    calibration: Optional[Calibration] = None,
    unit: str = "mm",
) -> pd.DataFrame:
    """Tabella morfometrica con misure metriche (se calibrate) e in pixel."""
    calibrated = calibration is not None and calibration.valid
    rows = []
    for b in blocks:
        row: dict[str, Any] = {
            "ID": int(b.label),
            "Area (px²)": b.area_px,
            "Perimetro (px)": b.perimeter_px,
            "D_eq (px)": b.eq_diameter_px,
            "L Feret max (px)": b.feret_max_px,
            "W Feret min (px)": b.feret_min_px,
            "Di inscritto (px)": b.inscribed_diameter_px,
            "Dc circoscritto (px)": b.circumscribed_diameter_px,
            "Riley sqrt(Di/Dc)": b.riley_sphericity,
            "Arrotondamento (0-1)": b.roundness,
            "Classe arrotondamento": b.roundness_class,
            "R raggio inscritto (px)": b.roundness_radius_px,
            "Affidabile": "sì" if b.roundness_reliable else "no",
            "Flag arrotondamento": b.roundness_flag,
            "Arrotondamento apertura": b.roundness_opening,
            "Arrotondamento locale (controllo)": b.roundness_local,
            "Orientazione L (° 0-180)": b.orientation_deg,
            "Circolarità": b.circularity,
            "Solidità": b.solidity,
            "Convessità": b.convexity,
            "Allungamento W/L": b.elongation,
            "Occlusione (frazione area)": b.occlusion_fraction,
            "Occlusione perimetro": b.perimeter_occluded_fraction,
            "Coperto da": ",".join(str(v) for v in b.occluded_by),
            "Decisione sovrapposizione": b.overlap_decision,
            "X baricentro (px)": b.centroid_x,
            "Y baricentro (px)": b.centroid_y,
            "Vertici": len(b.polygon),
        }
        if calibrated:
            row[f"Area ({unit}²)"] = _fmt_area(b.area_px, calibration, unit)
            row[f"Perimetro ({unit})"] = _fmt_len(b.perimeter_px, calibration, unit)
            row[f"D_eq ({unit})"] = _fmt_len(b.eq_diameter_px, calibration, unit)
            row[f"L ({unit})"] = _fmt_len(b.feret_max_px, calibration, unit)
            row[f"W ({unit})"] = _fmt_len(b.feret_min_px, calibration, unit)
        if any(math.isfinite(float(getattr(x, "c_external_px", float("nan")))) for x in blocks):
            row["c esterno (px)"] = b.c_external_px
            if math.isfinite(float(b.c_external_px)):
                row["c esterno (" + unit + ")"] = _fmt_len(b.c_external_px, calibration, unit) if calibrated else b.c_external_px
            row["Sfericità Krumbein (con c esterno)"] = b.sphericity
            row["Fonte c esterno"] = b.c_external_source
        rows.append(row)
    return pd.DataFrame(rows)


def metadata_dataframe(
    *,
    project_name: str,
    image_name: str,
    original_name: str,
    image_hash: str,
    width: int,
    height: int,
    bit_depth: int,
    blocks: list[Block],
    calibration: Optional[Calibration],
    unit: str,
    notes: str = "",
    georef: Optional[dict] = None,
    roi: Optional[Roi] = None,
) -> pd.DataFrame:
    rows: list[tuple[str, Any]] = [
        ("Software", f"FRAGMIND {__version__}"),
        ("Metodo", "Mappatura manuale dei blocchi; nessuna segmentazione automatica"),
        ("Data esportazione (UTC)", datetime.now(timezone.utc).replace(microsecond=0).isoformat()),
        ("Progetto", project_name),
        ("Immagine", image_name),
        ("File originale", basename(original_name)),
        ("Hash SHA-256", image_hash),
        ("Dimensioni immagine", f"{width} x {height} px"),
        ("Risoluzione al suolo (GSD)", f"{calibration.gsd_cm_px:.4g} cm/px" if calibration is not None and calibration.valid else "n/d (non calibrata)"),
        ("Profondità di bit", bit_depth),
        ("N blocchi misurati", len(blocks)),
        ("Unità di misura", unit if calibration is not None and calibration.valid else "px (non calibrata)"),
        (
            "Calibrazione",
            calibration.describe() if calibration is not None and calibration.valid else "Nessuna calibrazione: misure in pixel",
        ),
        (
            "Incertezza scala (click + distanza reale + anisotropia)",
            f"{calibration_uncertainty(calibration):.2f} % sulle lunghezze; {2 * calibration_uncertainty(calibration):.2f} % sulle aree" if calibration is not None and calibration.valid else "n/d",
        ),
        (
            "ROI delle statistiche",
            f"{len(roi.points)} vertici, {roi.area_px:.1f} px² ({100.0 * roi.area_px / max(1, width * height):.1f}% dell'immagine)"
            if roi is not None and roi.valid
            else "Nessuna: tutta l'immagine",
        ),
        ("Criterio di inclusione ROI", "Centroide del blocco dentro il poligono" if roi is not None and roi.valid else "n/d"),
        ("Georeferenziazione", georef_summary(georef)),
        ("Note", notes),
                ("Limite",
            "Misure 2D: L e W sono diametri di Feret; il terzo asse non è visibile senza c_esterno. "
            "La matrice è una frazione areale, non una composizione mineralogica.",
        ),
    ]
    return pd.DataFrame(rows, columns=["Parametro", "Valore"])


def summary_dataframe(summary: dict[str, Any]) -> pd.DataFrame:
    """Riepilogo medio/mediano/modale delle metriche della ROI."""
    unit = summary.get("unit", "px")
    area_unit = summary.get("area_unit", "px²")
    rows = []
    labels = [
        ("area", f"Area ({area_unit})"),
        ("deq", f"Diametro equivalente ({unit})"),
        ("L", f"L Feret massimo ({unit})"),
        ("W", f"W Feret minimo ({unit})"),
        ("riley", "Sfericità di proiezione Riley (0-1)"),
        ("roundness", "Arrotondamento (0-1)"),
    ]
    for key, label in labels:
        stats = summary.get(key, {}) or {}
        median_ci = stats.get("median_ci") or (float("nan"), float("nan"))
        mode_ci = stats.get("mode_ci") or (float("nan"), float("nan"))
        rows.append(
            {
                "Metrica": label,
                "N": stats.get("n", summary.get("n", 0)),
                "Mediana": stats.get("median"),
                "Mediana IC95 inf": median_ci[0],
                "Mediana IC95 sup": median_ci[1],
                "IQR": stats.get("iqr"),
                "Media": stats.get("mean"),
                "Media geometrica": stats.get("geometric_mean"),
                "DS (n-1)": stats.get("std"),
                "Min": stats.get("min"),
                "Max": stats.get("max"),
                "D16": stats.get("d16"),
                "D50": stats.get("d50"),
                "D84": stats.get("d84"),
                "Moda KDE": stats.get("mode"),
                "Moda IC95 inf": mode_ci[0],
                "Moda IC95 sup": mode_ci[1],
                "Banda KDE": stats.get("bandwidth"),
            }
        )
    rows.append(
        {
            "Metrica": "Frazione di matrice (%)",
            "Media": 100.0 * float(summary.get("matrix", {}).get("matrix_fraction", float("nan"))),
            "N": summary.get("n", 0),
        }
    )
    return pd.DataFrame(rows)


def classes_dataframe(summary: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for item in summary.get("roundness_classes", []) or []:
        rows.append(
            {
                "Scala": "Arrotondamento (Powers 1953)",
                "Classe": item.get("class"),
                "N": item.get("n"),
                "Percentuale": item.get("pct"),
                "Densità per unità di classe": item.get("density"),
            }
        )
    return pd.DataFrame(rows)


def matrix_dataframe(summary: dict[str, Any]) -> pd.DataFrame:
    matrix = summary.get("matrix", {}) or {}
    if not matrix.get("ok"):
        return pd.DataFrame([{"Voce": "Matrice", "Valore": "non disponibile"}])
    unit = summary.get("unit", "px")
    area_unit = summary.get("area_unit", "px²")
    gap = matrix.get("gap", {}) or {}
    rows = [
        {"Voce": "Frazione di matrice (%)", "Valore": 100.0 * float(matrix.get("matrix_fraction", float("nan")))},
        {"Voce": "Frazione coperta dai blocchi (%)", "Valore": 100.0 * float(matrix.get("block_fraction", float("nan")))},
        {"Voce": f"Area ROI ({area_unit})", "Valore": matrix.get("roi_area")},
        {"Voce": f"Somma aree visibili ({area_unit})", "Valore": matrix.get("block_area")},
        {"Voce": f"Area unione visibile ({area_unit})", "Valore": matrix.get("covered_area")},
        {"Voce": f"Area sovrapposta ({area_unit})", "Valore": matrix.get("overlap_area")},
        {"Voce": "Sovrapposizione / somma aree (%)", "Valore": 100.0 * float(matrix.get("overlap_fraction", float("nan")))},
        {"Voce": "Metodo copertura", "Valore": "geometria esatta (Shapely), ROI dal poligono"},
    ]
    if gap.get("ok"):
        resolution = float(gap.get("resolution_px") or 1.0)

        def gap_value(key: str) -> Any:
            px = gap.get(f"{key}_px")
            try:
                if px is not None and math.isfinite(float(px)) and float(px) < resolution:
                    return "< risoluzione"
            except (TypeError, ValueError):
                pass
            return gap.get(key)

        minimum, maximum = gap_value("min"), gap_value("max")
        if minimum == "< risoluzione" and isinstance(maximum, (int, float)):
            maximum = f"< risoluzione – {maximum:g}"
        for key, label, value in (
            ("mean", f"Spazio interblocco medio ({unit})", gap_value("mean")),
            ("median", f"Spazio interblocco mediano ({unit})", gap_value("median")),
            ("min", f"Spazio interblocco minimo ({unit})", minimum),
            ("max", f"Spazio interblocco massimo ({unit})", maximum),
            ("n_contacts", "Blocchi a contatto", f"{gap.get('n_contacts', 0)} su {gap.get('n_blocks', 0)}"),
            ("resolution", "Risoluzione del tracciamento", gap.get("resolution", resolution)),
        ):
            rows.append({"Voce": label, "Valore": value})
    return pd.DataFrame(rows)


def polygons_dataframe(blocks: list[Block]) -> pd.DataFrame:
    rows = []
    for b in blocks:
        rows.append(
            {
                "ID": int(b.label),
                "N vertici": len(b.polygon),
                "Poligono (x,y in px)": json.dumps([[float(x), float(y)] for x, y in b.polygon], ensure_ascii=False),
            }
        )
    return pd.DataFrame(rows)


def export_blocks_csv(path: str | Path, blocks: list[Block], calibration: Optional[Calibration] = None, unit: str = "mm") -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    blocks_dataframe(blocks, calibration, unit).to_csv(out, index=False, encoding="utf-8-sig")
    return out


def export_results_excel(
    path: str | Path,
    *,
    project_name: str,
    image_name: str,
    original_name: str = "",
    image_hash: str = "",
    width: int,
    height: int,
    bit_depth: int = 8,
    blocks: list[Block],
    calibration: Optional[Calibration] = None,
    unit: str = "mm",
    notes: str = "",
    georef: Optional[dict] = None,
    roi: Optional[Roi] = None,
    events: Optional[list[dict]] = None,
) -> Path:
    """Esporta un workbook Excel con misure, classi, matrice e poligoni."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw_summary = roi_summary(blocks, roi, (height, width), unit if calibration is not None and calibration.valid else "px")
    summary = convert_summary(raw_summary, calibration, unit)
    summary_df = summary_dataframe(summary)

    metadata = metadata_dataframe(
        project_name=project_name,
        image_name=image_name,
        original_name=original_name,
        image_hash=image_hash,
        width=width,
        height=height,
        bit_depth=bit_depth,
        blocks=blocks,
        calibration=calibration,
        unit=unit,
        notes=notes,
        georef=georef,
        roi=roi,
    )
    param_rows = [
        {"Parametro": "metodo", "Valore": "mappatura manuale dei blocchi"},
        {"Parametro": "calibrazione", "Valore": calibration.describe() if calibration is not None and calibration.valid else "non calibrata"},
        {"Parametro": "calibrazione_px_per_mm", "Valore": calibration.px_per_mm if calibration is not None and calibration.valid else None},
        {"Parametro": "georeferenziazione", "Valore": georef_summary(georef)},
        {"Parametro": "roi", "Valore": f"{len(roi.points)} vertici" if roi is not None and roi.valid else "nessuna"},
        {
            "Parametro": "nota_assi",
            "Valore": "L = Feret massimo; W = Feret minimo; Di/Dc = diametri inscritto/circoscritto; il terzo asse non è misurabile in una proiezione.",
        },
        {
            "Parametro": "nota_arrotondamento",
            "Valore": "Wadell, stimatore per apertura morfologica: r/R; classi Powers (1953); valori <0,12 fuori scala.",
        },
        {
            "Parametro": "nota_sfericita_proiezione",
            "Valore": "Riley (1941): sqrt(Di/Dc), solo geometria 2D.",
        },
        {
            "Parametro": "nota_terzo_asse",
            "Valore": "c_esterno, se presente, abilita la sfericità di Krumbein; non è mai inferito dal Feret minimo e non compare nei report senza quella misura esterna.",
        },
        {"Parametro": "nota_matrice", "Valore": "Frazione areale della ROI non coperta dai blocchi; non è una composizione mineralogica."},
    ]
    events_rows = []
    for ev in events or []:
        events_rows.append(
            {
                "Data (UTC)": ev.get("timestamp"),
                "Azione": ev.get("action"),
                "Dettagli": json.dumps(scrub_paths(ev.get("details")), ensure_ascii=False) if ev.get("details") is not None else "",
            }
        )

    sheets: list[tuple[str, pd.DataFrame]] = [
        ("Riepilogo", pd.concat([metadata, pd.DataFrame([{"Parametro": "", "Valore": ""}]), summary_df], ignore_index=True)),
        ("Blocchi", blocks_dataframe(blocks, calibration, unit)),
        ("Classi", classes_dataframe(summary)),
        ("Matrice", matrix_dataframe(summary)),
        ("Poligoni", polygons_dataframe(blocks)),
        ("Parametri", pd.DataFrame(param_rows)),
        ("Cronologia", pd.DataFrame(events_rows) if events_rows else pd.DataFrame([{"Nota": "Nessun evento registrato"}])),
    ]
    if calibration is not None and calibration.valid:
        deq_mm = [calibration.length_in(float(b.eq_diameter_px), "mm") for b in blocks]
        areas_mm2 = [calibration.area_in(float(b.area_px), "mm") for b in blocks]
        size_rows = [
            {
                "Classe Udden-Wentworth / Blair & McPherson": item["class"],
                "N": item["n"],
                "% numero": item["pct"],
                "% area proiettata": item["area_pct"],
            }
            for item in size_class_distribution(deq_mm, areas_mm2)
            if item["n"] > 0
        ]
        sheets.insert(3, ("Granulometria", pd.DataFrame(size_rows)))

    def clean_frame(df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame()
        return df.replace([np.inf, -np.inf], np.nan)

    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        used: set[str] = set()
        for name, df in sheets:
            safe = name[:31]
            counter = 1
            while safe in used:
                suffix = f"_{counter}"
                safe = name[: 31 - len(suffix)] + suffix
                counter += 1
            used.add(safe)
            clean_frame(df).to_excel(writer, sheet_name=safe, index=False)

    _style_workbook(out)
    return out


def _style_workbook(path: Path) -> None:
    try:
        from openpyxl import load_workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except Exception:
        return
    wb = load_workbook(path)
    header_fill = PatternFill("solid", fgColor="1E5F6B")
    header_font = Font(color="FFFFFF", bold=True)
    for ws in wb.worksheets:
        ws.freeze_panes = "A2"
        if ws.max_row >= 1:
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(vertical="center", wrap_text=True)
            ws.auto_filter.ref = ws.dimensions
        for column_cells in ws.columns:
            max_len = 0
            letter = get_column_letter(column_cells[0].column)
            for cell in column_cells[:200]:
                value = "" if cell.value is None else str(cell.value)
                max_len = max(max_len, len(value))
            ws.column_dimensions[letter].width = min(48, max(10, max_len + 2))
    wb.save(path)


def export_comparison_csv(path: str | Path, dataframe: pd.DataFrame) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    dataframe.to_csv(out, index=False, encoding="utf-8-sig")
    return out
