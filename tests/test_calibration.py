# SPDX-License-Identifier: GPL-3.0-or-later
import math

import pytest

from fragmind.core.calibration import (
    area_uncertainty,
    calibration_uncertainty,
    length_uncertainty,
    make_calibration,
    pixel_distance,
)
from fragmind.core.models import Calibration


def test_pixel_distance():
    assert pixel_distance((0, 0), (3, 4)) == pytest.approx(5.0)


def test_calibration_conversions():
    # 500 px = 10 cm = 100 mm -> 5 px/mm
    cal = make_calibration((0, 0), (500, 0), 10.0, "cm")
    assert cal.px_per_mm == pytest.approx(5.0)
    assert cal.length_in(100, "mm") == pytest.approx(20.0)
    assert cal.length_in(100, "cm") == pytest.approx(2.0)
    assert cal.area_in(10000, "mm") == pytest.approx(400.0)
    assert cal.spacing_in("mm") == pytest.approx(0.2)
    assert cal.valid


def test_calibration_roundtrip():
    cal = make_calibration((10, 20), (310, 20), 30.0, "mm")
    clone = Calibration.from_dict(cal.to_dict())
    assert clone is not None
    assert clone.px_per_mm == pytest.approx(cal.px_per_mm)
    assert clone.p1 == pytest.approx(cal.p1)
    assert clone.input_unit == "mm"


def test_invalid_calibration():
    with pytest.raises(ValueError):
        make_calibration((0, 0), (0, 0), 10, "cm")
    with pytest.raises(ValueError):
        make_calibration((0, 0), (100, 0), 0, "cm")
    with pytest.raises(ValueError):
        make_calibration((0, 0), (100, 0), -5, "cm")


def test_uncalibrated_returns_nan():
    cal = Calibration(px_per_mm=float("nan"))
    assert not cal.valid
    assert math.isnan(cal.length_in(10))
    assert "non calibrata" in cal.describe().lower()


def test_uncertainty():
    cal = make_calibration((0, 0), (1000, 0), 100.0, "cm")
    assert calibration_uncertainty(cal, 1.0) == pytest.approx(0.1)


def test_orthogonal_segments_and_gsd():
    cal = make_calibration(
        (0, 0), (1000, 0), 100.0, "cm",
        p3=(0, 0), p4=(0, 500), real_distance_y=50.0,
        distance_uncertainty=0.5,
    )
    assert cal.px_per_mm == pytest.approx(1.0)
    assert cal.px_per_mm_y == pytest.approx(1.0)
    assert cal.gsd_cm_px == pytest.approx(0.1)
    assert cal.anisotropy_ratio == pytest.approx(0.0)
    # 0.1% click + 0.5% distance, no anisotropy
    assert calibration_uncertainty(cal) == pytest.approx(0.5099, rel=0.01)


def test_anisotropy_is_declared_and_propagated():
    cal = make_calibration(
        (0, 0), (1000, 0), 100.0, "cm",
        p3=(0, 0), p4=(0, 900), real_distance_y=100.0,
    )
    assert cal.anisotropy_ratio == pytest.approx(0.1)
    assert calibration_uncertainty(cal) > 10.0
    length, rel = length_uncertainty(cal, 100.0)
    area, arel = area_uncertainty(cal, 10000.0)
    assert rel == pytest.approx(calibration_uncertainty(cal) / 100.0)
    assert arel == pytest.approx(2.0 * rel)
    assert area > length
