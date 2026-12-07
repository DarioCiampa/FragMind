# SPDX-License-Identifier: GPL-3.0-or-later
"""Self-test offline dell'applicazione (usato anche dall'eseguibile).

Verifica in una cartella temporanea: creazione progetto, import immagine,
calibrazione, ROI, misura di poligoni manuali, salvataggio/riapertura SQLite,
statistiche della ROI, CSV, Excel, report PDF e costruzione della finestra Qt.
"""

from __future__ import annotations

import os
import tempfile
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")

import cv2
import numpy as np


def _synthetic_image() -> tuple[np.ndarray, list[list[tuple[float, float]]]]:
    """Immagine sintetica con quattro blocchi e relativi poligoni veri."""
    image = np.full((620, 920, 3), (72, 86, 94), dtype=np.uint8)
    rng = np.random.default_rng(7)
    polygons: list[list[tuple[float, float]]] = []
    specs = [
        ((90, 90), 170, 120, 0),
        ((420, 80), 150, 180, 18),
        ((120, 360), 210, 150, -12),
        ((560, 370), 180, 160, 0),
    ]
    for (cx, cy), w, h, angle in specs:
        rect = ((cx, cy), (w, h), angle)
        box = cv2.boxPoints(rect)
        box = np.round(box).astype(np.int32)
        cv2.fillPoly(image, [box], (185, 178, 160))
        cv2.polylines(image, [box], True, (25, 28, 30), 3, cv2.LINE_AA)
        polygons.append([(float(x), float(y)) for x, y in box])
    return image, polygons


def run_self_test() -> tuple[bool, list[str]]:
    lines: list[str] = []
    ok = True

    def log(message: str) -> None:
        lines.append(str(message))

    try:
        from fragmind import __version__

        log(f"FRAGMIND self-test {__version__}")
        log(f"Python {os.sys.version.split()[0]} – {os.sys.platform}")

        with tempfile.TemporaryDirectory(prefix="fragmind_selftest_", ignore_cleanup_errors=True) as tmp:
            tmp_path = Path(tmp)
            image, polygons = _synthetic_image()
            image_path = tmp_path / "blocchi_sintetici.png"
            cv2.imencode(".png", image)[1].tofile(str(image_path))
            log(f"[ok] immagine sintetica {image.shape[1]}x{image.shape[0]} con {len(polygons)} poligoni")

            from fragmind.core.block_metrics import (
                convert_summary,
                matrix_metrics,
                measure_manual_blocks,
                roi_summary,
            )
            from fragmind.core.calibration import make_calibration
            from fragmind.core.exporters import export_blocks_csv, export_results_excel
            from fragmind.core.models import Roi
            from fragmind.core.project import Project, SCHEMA_VERSION
            from fragmind.core.report import generate_pdf_report

            calibration = make_calibration((50, 50), (750, 50), 70.0, "cm")
            log(f"[ok] calibrazione: {calibration.px_per_mm:.4f} px/mm")

            blocks = measure_manual_blocks([(i + 1, poly) for i, poly in enumerate(polygons)], image.shape[:2])
            metrics_ok = len(blocks) == len(polygons) and all(
                b.area_px > 1000
                and b.feret_max_px >= b.feret_min_px > 0
                and 0.0 <= b.roundness <= 1.0
                and 0.0 <= b.riley_sphericity <= 1.0
                for b in blocks
            )
            log(f"[{'ok' if metrics_ok else 'FAIL'}] morfometria: {len(blocks)} blocchi, arrotondamento {blocks[0].roundness:.3f}, Riley {blocks[0].riley_sphericity:.3f}")
            ok = ok and metrics_ok

            roi = Roi([(20, 20), (900, 20), (900, 600), (20, 600)])
            raw_summary = roi_summary(blocks, roi, image.shape[:2], "cm")
            summary = convert_summary(raw_summary, calibration, "cm")
            summary_ok = summary["n"] == len(blocks) and np.isfinite(summary["area"]["mean"]) and summary["matrix"]["ok"]
            log(
                f"[{'ok' if summary_ok else 'FAIL'}] statistiche ROI: area media "
                f"{summary['area']['mean']:.2f} {summary['area_unit']}, matrice {100*summary['matrix']['matrix_fraction']:.1f}%"
            )
            ok = ok and summary_ok

            project = Project.create(tmp_path / "Selftest", "Self-test", "progetto temporaneo")
            record, created = project.add_image(image_path)
            project.save_calibration(record, calibration)
            project.save_roi(record, roi)
            project.save_blocks(record.id, blocks)
            project.log_event(record.id, "selftest")
            log(f"[{'ok' if created else 'FAIL'}] progetto SQLite: schema {SCHEMA_VERSION}, immagine {record.width}x{record.height}")
            ok = ok and created

            reopened = Project.open(project.root)
            loaded = reopened.get_image(record.id)
            reloaded = reopened.load_blocks(record.id)
            reopen_ok = (
                loaded is not None
                and len(reloaded) == len(blocks)
                and all(len(b.polygon) >= 3 for b in reloaded)
                and loaded.roi is not None
                and abs(reloaded[0].area_px - blocks[0].area_px) < 1e-6
                and reloaded[0].roundness_class == blocks[0].roundness_class
            )
            log(f"[{'ok' if reopen_ok else 'FAIL'}] riapertura progetto: {len(reloaded)} blocchi con poligoni e classi")
            ok = ok and reopen_ok

            csv_path = export_blocks_csv(tmp_path / "blocchi.csv", reloaded, calibration, "cm")
            csv_ok = csv_path.exists() and "Area (cm²)" in csv_path.read_text(encoding="utf-8-sig")
            log(f"[{'ok' if csv_ok else 'FAIL'}] CSV: {csv_path.stat().st_size if csv_path.exists() else 0} byte")
            ok = ok and csv_ok

            xlsx = export_results_excel(
                tmp_path / "selftest.xlsx",
                project_name="Self-test",
                image_name=record.name,
                original_name=record.original_name,
                image_hash=record.sha256,
                width=record.width,
                height=record.height,
                bit_depth=record.bit_depth,
                blocks=reloaded,
                calibration=calibration,
                unit="cm",
                notes="self-test",
                georef=None,
                roi=loaded.roi,
                events=reopened.list_events(record.id),
            )
            from openpyxl import load_workbook

            workbook = load_workbook(xlsx, read_only=True)
            sheets = set(workbook.sheetnames)
            xlsx_ok = xlsx.exists() and xlsx.stat().st_size > 8_000 and {"Riepilogo", "Blocchi", "Classi", "Matrice", "Poligoni"}.issubset(sheets)
            log(f"[{'ok' if xlsx_ok else 'FAIL'}] Excel: {xlsx.stat().st_size if xlsx.exists() else 0} byte, fogli {sorted(sheets)}")
            ok = ok and xlsx_ok

            pdf = generate_pdf_report(
                tmp_path / "selftest.pdf",
                project_name="Self-test",
                image=loaded,
                image_path=reopened.image_path(loaded),
                blocks=reloaded,
                unit="cm",
                include_full_table=True,
                project_notes="progetto temporaneo",
                image_notes="",
                events=reopened.list_events(record.id),
            )
            pdf_ok = pdf.exists() and pdf.stat().st_size > 20_000 and pdf.read_bytes()[:5] == b"%PDF-"
            log(f"[{'ok' if pdf_ok else 'FAIL'}] report PDF: {pdf.stat().st_size if pdf.exists() else 0} byte")
            ok = ok and pdf_ok

            reopened.close()
            project.close()

            try:
                from PySide6.QtWidgets import QApplication

                app = QApplication.instance() or QApplication([])
                from fragmind.ui.main_window import MainWindow
                from fragmind.ui.theme import apply_theme

                apply_theme(app)
                window = MainWindow()
                window.show()
                app.processEvents()
                window.close()
                app.processEvents()
                log("[ok] interfaccia Qt costruita e chiusa (offscreen)")
            except Exception as exc:
                ok = False
                log(f"[FAIL] interfaccia Qt: {exc}")
                log(traceback.format_exc())

            log("SELF-TEST " + ("OK" if ok else "FALLITO"))
            return ok, lines
    except Exception:
        ok = False
        lines.append("[FAIL] eccezione durante il self-test")
        lines.append(traceback.format_exc())
        lines.append("SELF-TEST FALLITO")
        return ok, lines
