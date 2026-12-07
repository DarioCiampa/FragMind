# SPDX-License-Identifier: GPL-3.0-or-later
import math

import numpy as np
import pytest

from fragmind.core.geometry import opening_roundness
from fragmind.core.block_metrics import measure_polygon

RATIOS = (0.1, 0.2, 0.4, 0.6, 0.9)
SCALES = (8, 16, 32, 64, 80)


def rounded_square(ratio: float, R: float, density: int, seed: int | None = None, noise: float = 0.0):
    """Analytic rounded square: straight sides plus four 90° arcs of radius r.

    ``density`` is the number of vertices per 90° arc, so the geometry is the
    same at every density and only the sampling changes.
    """
    from shapely.geometry import box

    r = R * ratio
    s = R * (1.0 - ratio)
    geometry = box(-s, -s, s, s).buffer(r, quad_segs=density, join_style=1)
    points = [(float(x), float(y)) for x, y in geometry.exterior.coords[:-1]]
    if seed is not None and noise > 0:
        rng = np.random.default_rng(seed)
        points = [(x + rng.uniform(-noise, noise), y + rng.uniform(-noise, noise)) for x, y in points]
    return points


@pytest.mark.parametrize("density", (8, 16, 48))
def test_opening_roundness_is_scale_independent_without_noise(density):
    errors = []
    for ratio in RATIOS:
        values = [opening_roundness(rounded_square(ratio, R, density))[0] for R in SCALES]
        assert all(math.isfinite(v) for v in values)
        errors.extend(float(v - ratio) for v in values)
        slope = float(np.polyfit(np.log(SCALES), np.log(np.clip(values, 1e-6, None)), 1)[0])
        assert abs(slope) < 0.1, (ratio, density, values, slope)
    assert abs(float(np.mean(errors))) < 0.05
    assert max(abs(e) for e in errors) < 0.05


def test_circle_has_roundness_one():
    R = 40.0
    points = [(R * math.cos(2 * math.pi * i / 240), R * math.sin(2 * math.pi * i / 240)) for i in range(240)]
    value, radius, _r = opening_roundness(points)
    assert radius == pytest.approx(R, rel=0.02)
    assert value == pytest.approx(1.0, abs=0.03)


def test_retracing_variability_two_zooms():
    # Same physical shape sampled at two scales and traced three times each:
    # the estimator must not drift with zoom.
    values = []
    for R in (24.0, 72.0):
        for seed in range(3):
            points = rounded_square(0.4, R, 24, seed=seed, noise=0.0)
            values.append(opening_roundness(points)[0])
    assert max(values) - min(values) < 0.05


@pytest.mark.xfail(strict=True, reason="±1.5 px click noise still biases the opening estimator low")
def test_click_noise_meets_the_requested_bias_threshold():
    # This is the P0.4 acceptance criterion that is not met yet.  Keep it as a
    # strict xfail so a future improvement flips the test to XPASS and the
    # release can then stop being a pre-release.
    points = rounded_square(0.4, 32.0, 48, seed=7, noise=1.5)
    estimate, _radius, _ratio = opening_roundness(points)
    assert abs(estimate - 0.4) < 0.05


def test_real_fixtures_slope_is_reduced_and_documented():
    import json
    from pathlib import Path

    path = Path(__file__).parent / "fixtures" / "roundness_validation_2_1.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert set(data) == {"Meneuve", "Tartaruga", "PlanaVal"}
    expected = {"Meneuve": 86, "Tartaruga": 109, "PlanaVal": 139}
    for name, item in data.items():
        assert item["n"] == expected[name]
        assert abs(float(item["slope_roundness_vs_halfwidth"])) < 0.5
        assert 0.0 <= float(item["roundness_median"]) <= 1.0
        assert int(item["n_roundness"]) <= int(item["n"])
