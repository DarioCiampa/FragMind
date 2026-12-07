# SPDX-License-Identifier: GPL-3.0-or-later
"""Calibrazione metrica a due punti.

L'utente indica due punti nell'immagine e la distanza reale nota.
Non viene mai assunta una scala implicita: senza calibrazione valida tutte
le misure restano espresse in pixel.
"""

from __future__ import annotations

import math

from .models import Calibration, UNIT_TO_MM


def pixel_distance(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    """Distanza euclidea in pixel tra due punti ``(x, y)``."""
    return math.hypot(float(p2[0]) - float(p1[0]), float(p2[1]) - float(p1[1]))


def make_calibration(
    p1: tuple[float, float],
    p2: tuple[float, float],
    real_distance: float,
    unit: str,
    *,
    p3: tuple[float, float] | None = None,
    p4: tuple[float, float] | None = None,
    real_distance_y: float = 0.0,
    distance_uncertainty: float = 0.0,
    click_uncertainty_px: float = 1.0,
) -> Calibration:
    """Build a calibration from one or two orthogonal segments.

    The second segment is optional but, when supplied, its scale is stored
    separately so that anisotropy is measured and declared instead of being
    silently averaged away.

    Raises:
        ValueError: if points coincide or a real distance is not positive.
    """
    if unit not in UNIT_TO_MM:
        raise ValueError(f"Unità non supportata: {unit!r}")
    d_px = pixel_distance(p1, p2)
    if not math.isfinite(d_px) or d_px < 1e-6:
        raise ValueError("I due punti di calibrazione sono coincidenti.")
    if not math.isfinite(real_distance) or real_distance <= 0:
        raise ValueError("La distanza reale deve essere un numero positivo.")
    if distance_uncertainty < 0:
        raise ValueError("L'incertezza della distanza non può essere negativa.")
    real_mm = float(real_distance) * UNIT_TO_MM[unit]
    px_per_mm_y = None
    if p3 is not None and p4 is not None and real_distance_y > 0:
        d_px_y = pixel_distance(p3, p4)
        if not math.isfinite(d_px_y) or d_px_y < 1e-6:
            raise ValueError("Il secondo segmento di calibrazione è degenere.")
        px_per_mm_y = d_px_y / (float(real_distance_y) * UNIT_TO_MM[unit])
    cal = Calibration(
        px_per_mm=d_px / real_mm,
        input_unit=unit,
        real_distance=float(real_distance),
        p1=(float(p1[0]), float(p1[1])),
        p2=(float(p2[0]), float(p2[1])),
        px_per_mm_y=px_per_mm_y,
        p3=(float(p3[0]), float(p3[1])) if p3 is not None else None,
        p4=(float(p4[0]), float(p4[1])) if p4 is not None else None,
        real_distance_y=float(real_distance_y),
        distance_uncertainty=float(distance_uncertainty),
        click_uncertainty_px=float(click_uncertainty_px),
    )
    if not cal.valid:
        raise ValueError("Calibrazione non valida.")
    return cal


def calibration_uncertainty(calibration: Calibration, distance_error_px: float | None = None) -> float:
    """Relative scale uncertainty (%) including clicks, distance and anisotropy.

    The terms are combined in quadrature.  Length uncertainty is 1x this
    value; area uncertainty is 2x it.
    """
    if not calibration.valid or not calibration.p1 or not calibration.p2:
        return float("nan")
    d_px = pixel_distance(calibration.p1, calibration.p2)
    if d_px <= 0:
        return float("nan")
    error_px = calibration.click_uncertainty_px if distance_error_px is None else float(distance_error_px)
    click_term = float(error_px) / d_px
    real_term = float(calibration.distance_uncertainty) / float(calibration.real_distance) if calibration.real_distance > 0 else 0.0
    anisotropy_term = float(calibration.anisotropy_ratio)
    return 100.0 * math.sqrt(click_term**2 + real_term**2 + anisotropy_term**2)


def length_uncertainty(calibration: Calibration, length_px: float) -> tuple[float, float]:
    """Return (absolute length uncertainty in the input unit, relative fraction)."""
    if not calibration.valid:
        return float("nan"), float("nan")
    relative = calibration_uncertainty(calibration) / 100.0
    value = calibration.length_in(float(length_px), calibration.input_unit)
    return abs(value) * relative, relative


def area_uncertainty(calibration: Calibration, area_px2: float) -> tuple[float, float]:
    """Return (absolute area uncertainty in input-unit², relative fraction)."""
    if not calibration.valid:
        return float("nan"), float("nan")
    relative = 2.0 * calibration_uncertainty(calibration) / 100.0
    value = calibration.area_in(float(area_px2), calibration.input_unit)
    return abs(value) * relative, relative
