# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest

from fragmind.core.image_adjust import adjust_rgb, clamp_settings, settings_from_record


def test_identity_and_shape():
    rgb = np.random.default_rng(1).integers(0, 256, (30, 40, 3), dtype=np.uint8)
    out = adjust_rgb(rgb, 0, 0, 0)
    assert np.array_equal(out, rgb)
    assert out.shape == rgb.shape


def test_adjustments_are_bounded_and_change_pixels():
    rgb = np.full((20, 20, 3), 120, dtype=np.uint8)
    out = adjust_rgb(rgb, 1.0, 0.5, 0.8)
    assert out.dtype == np.uint8
    assert out.shape == rgb.shape
    assert not np.array_equal(out, rgb)
    assert out.min() >= 0 and out.max() <= 255


def test_clamp_and_settings_from_record():
    assert clamp_settings(9, 9, 9) == pytest.approx((3.0, 1.0, 2.0))

    class Record:
        view_settings = {"exposure_ev": 0.2, "contrast": -0.1, "sharpness": 0.3}

    assert settings_from_record(Record()) == pytest.approx((0.2, -0.1, 0.3))
    Record.view_settings = None
    assert settings_from_record(Record()) == (0.0, 0.0, 0.0)
