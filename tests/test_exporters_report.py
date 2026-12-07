# SPDX-License-Identifier: GPL-3.0-or-later
import math

import cv2
import numpy as np
import pytest

from fragmind.core.block_metrics import convert_summary, measure_polygon, roi_summary
from fragmind.core.calibration import make_calibration
from fragmind.core.exporters import export_blocks_csv, export_results_excel
from fragmind.core.models import Calibration, ImageRecord, Roi, utc_now_iso
from fragmind.core.report import generate_pdf_report


def _blocks():
    blocks = []
    for index, (x, y) in enumerate(((40, 40), (220, 40), (40, 220)), start=1):
        polygon = [(x, y), (x + 120, y), (x + 120, y + 100), (x, y + 100)]
        blocks.append(measure_polygon(polygon, index, (500, 500)))
    return blocks


def _record(roi=True):
    cal = make_calibration((0, 0), (500, 0), 50.0, "cm")
    return ImageRecord(
        id="img1",
        name="prova",
        original_name="prova.png",
        stored_rel="images/prova.png",
        width=500,
        height=500,
        channels=3,
        bit_depth=8,
        sha256="abc",
        calibration=cal,
        roi=Roi([(0, 0), (500, 0), (500, 500), (0, 500)]) if roi else None,
    )


def test_csv_contains_metric_columns(tmp_path):
    blocks = _blocks()
    calibration = make_calibration((0, 0), (500, 0), 50.0, "cm")
    path = export_blocks_csv(tmp_path / "blocchi.csv", blocks, calibration, "mm")
    text = path.read_text(encoding="utf-8-sig")
    assert "Area (mm²)" in text
    assert "L (mm)" in text and "W (mm)" in text
    assert "Riley sqrt(Di/Dc)" in text
    assert "Classe arrotondamento" in text
    assert "Asse c" not in text and "Sfericità (0-1)" not in text
    assert "Poligono" not in text or "Vertici" in text


def test_excel_sheets_and_values(tmp_path):
    from openpyxl import load_workbook

    record = _record()
    blocks = _blocks()
    path = export_results_excel(
        tmp_path / "risultati.xlsx",
        project_name="Progetto",
        image_name=record.name,
        original_name=record.original_name,
        image_hash=record.sha256,
        width=record.width,
        height=record.height,
        bit_depth=record.bit_depth,
        blocks=blocks,
        calibration=record.calibration,
        unit="cm",
        notes="nota",
        roi=record.roi,
        events=[
            {
                "timestamp": "2026-12-07T10:00:00+00:00",
                "action": "import",
                "details": {"source": "E:\\ELABORAZIONI\\02_VALIDATION_SITES\\DJI_0610.JPG"},
            }
        ],
    )
    assert path.exists() and path.stat().st_size > 5000
    wb = load_workbook(path, read_only=True)
    assert {"Riepilogo", "Blocchi", "Granulometria", "Classi", "Matrice", "Poligoni", "Parametri"}.issubset(set(wb.sheetnames))
    ws = wb["Blocchi"]
    header = [cell.value for cell in next(ws.iter_rows(max_row=1))]
    assert "Area (cm²)" in header
    assert "Arrotondamento (0-1)" in header
    history = "\n".join(
        str(cell.value or "") for row in wb["Cronologia"].iter_rows() for cell in row
    )
    assert "DJI_0610.JPG" in history
    assert "ELABORAZIONI" not in history
    wb.close()


def test_summary_conversion_and_matrix():
    blocks = _blocks()
    roi = Roi([(0, 0), (500, 0), (500, 500), (0, 500)])
    calibration = Calibration(px_per_mm=10.0, input_unit="cm", real_distance=5.0)
    summary = convert_summary(roi_summary(blocks, roi, (500, 500), "cm"), calibration, "cm")
    assert summary["unit"] == "cm"
    assert summary["matrix"]["ok"]
    assert 0.0 <= summary["matrix"]["matrix_fraction"] <= 1.0
    assert summary["n"] == 3
    assert len(summary["roundness_classes"]) >= 6


def test_pdf_is_generated(tmp_path):
    record = _record()
    image_path = tmp_path / "prova.png"
    cv2.imwrite(str(image_path), np.full((500, 500, 3), (100, 120, 130), dtype=np.uint8))
    path = generate_pdf_report(
        tmp_path / "report.pdf",
        project_name="Progetto",
        image=record,
        image_path=image_path,
        blocks=_blocks(),
        unit="cm",
        include_full_table=True,
        project_notes="nota di progetto",
        image_notes="nota immagine",
        events=[
            {
                "timestamp": "2026-12-07T10:00:00+00:00",
                "action": "import",
                "details": {"source": "E:\\ELABORAZIONI\\02_VALIDATION_SITES\\DJI_0610.JPG"},
            }
        ],
    )
    data = path.read_bytes()
    assert data[:5] == b"%PDF-"
    assert len(data) > 20_000
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Udden" in text and "Folk" in text and "Blair" in text
    assert "Figura" in text
    assert "DJI_0610.JPG" in text
    assert "ELABORAZIONI" not in text
