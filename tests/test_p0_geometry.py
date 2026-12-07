# SPDX-License-Identifier: GPL-3.0-or-later
import json
import math
from pathlib import Path

import numpy as np
import pytest

from fragmind.core.block_metrics import matrix_metrics, measure_polygon
from fragmind.core.geometry import (
    max_feret,
    min_feret,
    opening_roundness,
    riley_projection_sphericity,
)
from fragmind.core.models import Roi


FIXTURES = Path(__file__).parent / "fixtures" / "validation_sites.json"


def _load_sites():
    return json.loads(FIXTURES.read_text(encoding="utf-8"))["sites"]


def _circle(cx=100, cy=100, r=40, n=200):
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def _ellipse(cx=100, cy=100, a=60, b=30, n=300):
    return [(cx + a * math.cos(t), cy + b * math.sin(t)) for t in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


@pytest.mark.parametrize("site", _load_sites(), ids=lambda s: s["name"])
def test_three_site_exact_matrix_and_overlap(site):
    blocks = [
        measure_polygon(item["polygon"], item["label"], (site["image"]["height"], site["image"]["width"]), compute_roundness=False)
        for item in site["blocks"]
    ]
    roi = Roi(site["roi"])
    result = matrix_metrics(blocks, roi, (site["image"]["height"], site["image"]["width"]))
    assert result["ok"]
    assert result["coverage_mode"] == "exact_geometry"
    assert 100.0 * result["matrix_fraction"] == pytest.approx(site["acceptance"]["matrix_exact_pct"], abs=0.05)
    assert result["block_area_px"] >= result["covered_area_px"]
    assert result["covered_area_px"] <= result["block_area_px"] + 1e-6
    assert 100.0 * result["overlap_fraction"] == pytest.approx(site["acceptance"]["double_area_pct"], abs=0.15)


def test_synthetic_squares_exact_matrix_error_below_0_001_percent():
    blocks = [
        measure_polygon(_rect(10, 10, 60, 60), 1, (200, 200), compute_roundness=False),
        measure_polygon(_rect(100, 10, 150, 60), 2, (200, 200), compute_roundness=False),
    ]
    roi = Roi(_rect(0, 0, 200, 100))
    result = matrix_metrics(blocks, roi, (200, 200))
    expected_matrix = 1.0 - (2500.0 + 2500.0) / 20000.0
    assert abs(result["matrix_fraction"] - expected_matrix) < 1e-7
    assert result["block_area_px"] == pytest.approx(5000.0)
    assert result["covered_area_px"] == pytest.approx(5000.0)


def test_ellipse_feret_axes_and_riley():
    pts = _ellipse(a=60, b=30)
    L, angle = max_feret(pts)
    W = min_feret(pts)
    assert L == pytest.approx(120.0, rel=0.002)
    assert W == pytest.approx(60.0, rel=0.01)
    assert 0.0 <= angle < 180.0
    # The minimum enclosing circle has radius a; the inscribed one radius b.
    assert riley_projection_sphericity(pts) == pytest.approx(math.sqrt(30 / 60), abs=0.01)


def test_riley_is_one_for_circle_and_no_third_axis_without_external_c():
    block = measure_polygon(_circle(r=40), 7, (220, 220), compute_roundness=False)
    assert block is not None
    assert block.feret_max_px == pytest.approx(80.0, rel=0.01)
    assert block.feret_min_px == pytest.approx(80.0, rel=0.01)
    assert block.riley_sphericity == pytest.approx(1.0, abs=0.01)
    assert math.isnan(block.minor_px)
    assert math.isnan(block.sphericity)
    assert block.sphericity_class == "n/d"


def test_external_c_enables_documented_legacy_sphericity():
    block = measure_polygon(_rect(10, 10, 110, 60), 1, (300, 300), compute_roundness=False, c_external_px=20.0)
    assert block is not None
    assert block.c_external_px == pytest.approx(20.0)
    expected = (block.feret_min_px * 20.0 / block.feret_max_px**2) ** (1 / 3)
    assert block.sphericity == pytest.approx(expected, rel=0.02)
    assert block.sphericity_class


def test_roundness_opening_is_scale_independent_without_noise():
    def rounded_square(R, k, n_corner=24):
        r = k * R
        c = R - r
        pts = []
        for cx, cy, start in ((c, c, 0), (-c, c, 90), (-c, -c, 180), (c, -c, 270)):
            for j in range(n_corner):
                a = math.radians(start + 90.0 * j / (n_corner - 1))
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        return pts

    estimates = []
    for R in (8, 16, 40, 80):
        for k in (0.1, 0.3, 0.5, 0.7, 0.9):
            value, radius, _r = opening_roundness(rounded_square(R, k), loss_tolerance=0.002)
            assert radius > 0
            assert value == pytest.approx(k, abs=0.05)
            estimates.append((math.log(R), math.log(max(value, 1e-6))))
    slope = np.polyfit([e[0] for e in estimates], [e[1] for e in estimates], 1)[0]
    assert abs(slope) < 0.1


def test_gap_below_resolution_is_flagged():
    b1 = measure_polygon(_rect(10, 10, 110, 110), 1, (400, 400), compute_roundness=False)
    b2 = measure_polygon(_rect(111, 10, 211, 110), 2, (400, 400), compute_roundness=False)
    result = matrix_metrics([b1, b2], Roi(_rect(0, 0, 300, 200)), (400, 400), resolution_px=2.0)
    assert result["gap"]["ok"]
    assert result["gap"]["min_px"] == pytest.approx(1.0, abs=0.2)
    assert result["gap"]["below_resolution"] is True
    assert result["gap"]["minimum_note"] == "< risoluzione"


def test_overlap_above_below_and_error_never_double_count():
    from fragmind.core.overlaps import overlap_pairs, resolve_overlap, unresolved_overlap_fraction

    a = _rect(0, 0, 100, 100)
    b = _rect(50, 0, 150, 100)
    above = resolve_overlap(b, [(1, a)], "above")
    assert above.new_occlusion_fraction == 0.0
    assert above.existing_visible[1]
    assert above.overlap_area == pytest.approx(5000.0)

    below = resolve_overlap(b, [(1, a)], "below")
    assert below.new_occlusion_fraction == pytest.approx(0.5)
    assert below.occluded_by == [1]

    error = resolve_overlap(b, [(1, a)], "error")
    assert error.new_occlusion_fraction == pytest.approx(0.5)

    block_a = measure_polygon(a, 1, (300, 300), compute_roundness=False)
    block_b = measure_polygon(b, 2, (300, 300), compute_roundness=False)
    assert overlap_pairs([block_a, block_b])
    assert unresolved_overlap_fraction([block_a, block_b]) > 0.005
    block_b.visible_polygon = _rect(100, 0, 150, 100)
    assert unresolved_overlap_fraction([block_a, block_b]) == pytest.approx(0.0)
