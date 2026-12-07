# SPDX-License-Identifier: GPL-3.0-or-later
import math

import numpy as np
import pytest

from fragmind.core.block_metrics import (
    FOLK_SIZE_CLASSES_MM,
    class_distribution,
    classify_folk_mm,
    classify_roundness,
    classify_sphericity,
    classify_size_mm,
    convert_summary,
    matrix_metrics,
    measure_polygon,
    roi_summary,
    size_class_distribution,
    simplify_polygon,
)
from fragmind.core.calibration import make_calibration
from fragmind.core.models import Roi


def _circle(cx=200, cy=200, r=60, n=180):
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def _rectangle(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def test_circle_geometry_and_shape_classes():
    block = measure_polygon(_circle(), 1, (400, 400))
    assert block is not None
    assert block.area_px == pytest.approx(math.pi * 60**2, rel=0.002)
    assert block.eq_diameter_px == pytest.approx(120.0, rel=0.002)
    assert block.feret_max_px == pytest.approx(120.0, rel=0.01)
    assert block.feret_min_px == pytest.approx(120.0, rel=0.01)
    assert math.isnan(block.minor_px)
    assert math.isnan(block.sphericity)
    assert block.riley_sphericity == pytest.approx(1.0, abs=0.01)
    assert block.roundness > 0.9
    assert block.roundness_class == "Ben arrotondato"
    assert block.label_x == pytest.approx(200.0, abs=1.0)


def test_rectangle_axes_and_wadell():
    block = measure_polygon(_rectangle(50, 50, 250, 150), 2, (300, 300))
    assert block is not None
    assert block.area_px == pytest.approx(20000.0, rel=0.01)
    assert block.major_px == pytest.approx(223.6068, rel=0.01)
    assert block.mid_px == pytest.approx(100.0, rel=0.01)
    assert math.isnan(block.minor_px)
    assert block.roundness < 0.12
    assert block.roundness_class == "Fuori scala (<0,12)"


def test_small_block_roundness_is_not_classified():
    block = measure_polygon(_rectangle(10, 10, 22, 22), 1, (100, 100))
    assert block is not None
    assert math.isnan(block.roundness)
    assert block.roundness_class == "n/d"
    assert math.isnan(block.sphericity)


def test_matrix_and_interblock_gap():
    rng = np.linspace(0, 2 * math.pi, 80, endpoint=False)
    b1 = measure_polygon(_rectangle(50, 50, 150, 150), 1, (500, 500))
    b2 = measure_polygon(_rectangle(170, 50, 270, 150), 2, (500, 500))
    roi = Roi([(0, 0), (300, 0), (300, 300), (0, 300)])
    result = matrix_metrics([b1, b2], roi, (500, 500))
    assert result["ok"]
    assert result["coverage_mode"] == "exact_geometry"
    assert result["matrix_fraction"] == pytest.approx(1 - 20000 / 90000, rel=1e-6)
    assert result["gap"]["ok"]
    assert result["gap"]["min_px"] == pytest.approx(20.0, abs=1.0)
    assert result["gap"]["n_contacts"] == 0


def test_roi_summary_mean_mode_and_classes():
    rng = np.linspace(0, 2 * math.pi, 120, endpoint=False)
    circle = measure_polygon([(100 + 30 * math.cos(a), 100 + 30 * math.sin(a)) for a in rng], 1, (300, 300))
    square = measure_polygon(_rectangle(200, 200, 260, 260), 2, (300, 300))
    roi = Roi([(0, 0), (300, 0), (300, 300), (0, 300)])
    summary = roi_summary([circle, square], roi, (300, 300), "cm")
    assert summary["n"] == 2
    assert summary["area"]["mean"] == pytest.approx((circle.area_px + square.area_px) / 2)
    assert summary["modal_sphericity_class"] == "n/d"
    assert summary["roundness_classes"]
    assert summary["matrix"]["ok"]


def test_convert_summary_to_metric_units():
    block = measure_polygon(_rectangle(0, 0, 100, 100), 1, (300, 300))
    cal = make_calibration((0, 0), (100, 0), 10.0, "cm")  # 1 px = 1 mm
    summary = roi_summary([block], None, (300, 300), "cm")
    converted = convert_summary(summary, cal, "mm")
    assert converted["unit"] == "mm"
    assert converted["area_unit"] == "mm²"
    assert converted["area"]["mean"] == pytest.approx(10000.0)
    assert converted["deq"]["mean"] == pytest.approx(2 * math.sqrt(10000 / math.pi))
    assert converted["roundness"]["mean"] == summary["roundness"]["mean"]


def test_class_boundaries_and_distribution():
    assert classify_roundness(0.10) == "Fuori scala (<0,12)"
    assert classify_roundness(0.20) == "Angoloso"
    assert classify_roundness(0.30) == "Sub-angoloso"
    assert classify_roundness(0.40) == "Sub-arrotondato"
    assert classify_roundness(0.60) == "Arrotondato"
    assert classify_roundness(0.80) == "Ben arrotondato"
    assert classify_roundness(float("nan")) == "n/d"
    assert classify_sphericity(0.70) == "Bassa sfericità"
    assert classify_sphericity(0.99) == "Alta sfericità"
    rows = class_distribution([0.1, 0.2, float("nan")], [x[1] for x in __import__("fragmind.core.block_metrics", fromlist=["ROUNDNESS_CLASSES"]).ROUNDNESS_CLASSES], classify_roundness)
    assert sum(row["n"] for row in rows) == 3


def test_simplify_brush_polygon():
    points = [(0, 0), (1, 0.2), (2, 0), (10, 0), (10, 10), (0, 10)]
    simplified = simplify_polygon(points, tolerance=1.0)
    assert len(simplified) >= 3
    assert len(simplified) <= len(points)


def test_size_classes_follow_wentworth_blair_boundaries():
    assert classify_size_mm(1.0) == "Sabbia (0,0625–2 mm)"
    assert classify_size_mm(2.0) == "Ghiaia molto fine (2–4 mm)"
    assert classify_size_mm(4.0) == "Ghiaia fine (4–8 mm)"
    assert classify_size_mm(8.0) == "Ghiaia media (8–16 mm)"
    assert classify_size_mm(16.0) == "Ghiaia grossa (16–32 mm)"
    assert classify_size_mm(32.0) == "Ghiaia molto grossa (32–64 mm)"
    assert classify_size_mm(64.0) == "Ciottoli fini (64–128 mm)"
    assert classify_size_mm(128.0) == "Ciottoli grossi (128–256 mm)"
    assert classify_size_mm(256.0) == "Massi fini (256–512 mm)"
    assert classify_size_mm(512.0) == "Massi medi (512–1.024 mm)"
    assert classify_size_mm(1024.0) == "Massi grossi (1.024–2.048 mm)"
    assert classify_size_mm(2048.0) == "Massi molto grossi (>2.048 mm)"
    assert classify_size_mm(4096.0) == "Massi molto grossi (>2.048 mm)"
    assert classify_size_mm(float("nan")) == "n/d"
    rows = size_class_distribution([1.0, 2.0, 256.0], [1.0, 2.0, 7.0])
    assert sum(row["n"] for row in rows) == 3
    assert sum(row["area_pct"] for row in rows) == pytest.approx(100.0)


def test_folk_size_classes_follow_folk_1980_boundaries():
    assert classify_folk_mm(0.001) == "Argilla (<0,0039 mm)"
    assert classify_folk_mm(0.01) == "Silt fine (0,0039–0,0156 mm)"
    assert classify_folk_mm(0.02) == "Silt medio (0,0156–0,0312 mm)"
    assert classify_folk_mm(0.04) == "Silt grosso (0,0312–0,0625 mm)"
    assert classify_folk_mm(0.09) == "Sabbia molto fine (0,0625–0,125 mm)"
    assert classify_folk_mm(0.15) == "Sabbia fine (0,125–0,25 mm)"
    assert classify_folk_mm(0.3) == "Sabbia media (0,25–0,5 mm)"
    assert classify_folk_mm(0.7) == "Sabbia grossa (0,5–1 mm)"
    assert classify_folk_mm(1.5) == "Sabbia molto grossa (1–2 mm)"
    assert classify_folk_mm(3.0) == "Granuli / granule (2–4 mm)"
    assert classify_folk_mm(20.0) == "Ciottoli / pebble (4–64 mm)"
    assert classify_folk_mm(100.0) == "Ciottoli grossi / cobble (64–256 mm)"
    assert classify_folk_mm(300.0) == "Massi / boulder (>256 mm)"
    assert classify_folk_mm(float("nan")) == "n/d"
    rows = size_class_distribution([20.0, 20.0, 300.0], [2.0, 2.0, 6.0], classes=FOLK_SIZE_CLASSES_MM)
    assert len(rows) == len(FOLK_SIZE_CLASSES_MM)
    assert sum(row["n"] for row in rows) == 3
    assert sum(row["area_pct"] for row in rows) == pytest.approx(100.0)
