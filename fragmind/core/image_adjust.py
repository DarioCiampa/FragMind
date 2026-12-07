# SPDX-License-Identifier: GPL-3.0-or-later
"""Regolazioni di visualizzazione dell'immagine.

Le regolazioni sono puramente visive: non modificano i pixel originali, non
entrano nelle misure e possono essere cambiate in qualsiasi momento, anche
durante il tracciamento dei blocchi.

- esposizione: fattore moltiplicativo in stop (EV), 2**EV;
- contrasto: 0 = nessuna variazione, positivo/negativo attorno al grigio medio;
- nitidezza: unsharp mask leggera (sigma 1 px) con dosaggio 0..2.
"""

from __future__ import annotations

import cv2
import numpy as np


def clamp_settings(exposure_ev: float = 0.0, contrast: float = 0.0, sharpness: float = 0.0) -> tuple[float, float, float]:
    ev = float(np.clip(exposure_ev, -3.0, 3.0))
    co = float(np.clip(contrast, -1.0, 1.0))
    sh = float(np.clip(sharpness, 0.0, 2.0))
    return ev, co, sh


def adjust_rgb(
    rgb: np.ndarray,
    exposure_ev: float = 0.0,
    contrast: float = 0.0,
    sharpness: float = 0.0,
) -> np.ndarray:
    """Restituisce una copia RGB uint8 con esposizione, contrasto e nitidezza.

    L'input è l'anteprima RGB già ridimensionata; l'output ha la stessa forma.
    """
    if rgb is None:
        return rgb
    ev, co, sh = clamp_settings(exposure_ev, contrast, sharpness)
    if ev == 0.0 and co == 0.0 and sh == 0.0:
        return np.ascontiguousarray(rgb)

    out = rgb.astype(np.float32) / 255.0

    if ev != 0.0:
        out *= float(2.0**ev)

    if co != 0.0:
        # Curva a S morbida attorno al grigio medio: mantiene 0 e 1 ai bordi.
        # contrast > 0 aumenta la pendenza, contrast < 0 la riduce.
        gamma = float(2.0 ** (-co * 1.35))
        out = np.power(np.clip(out, 0.0, 1.0), gamma)
        # Riporta il punto medio a 0.5 per non schiarire/scurire l'intera scena.
        out = np.clip((out - 0.5) * (1.0 + 0.65 * co) + 0.5, 0.0, 1.0)

    out8 = np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)

    if sh > 0.0:
        blur = cv2.GaussianBlur(out8, (0, 0), sigmaX=1.0, sigmaY=1.0)
        out8 = cv2.addWeighted(out8, 1.0 + 0.9 * sh, blur, -0.9 * sh, 0)

    return np.ascontiguousarray(out8)


def settings_from_record(record) -> tuple[float, float, float]:
    """Estrae le tre regolazioni dai metadati dell'immagine, con default sicuri."""
    data = getattr(record, "view_settings", None) or {}
    try:
        return clamp_settings(
            float(data.get("exposure_ev", 0.0)),
            float(data.get("contrast", 0.0)),
            float(data.get("sharpness", 0.0)),
        )
    except (TypeError, ValueError):
        return 0.0, 0.0, 0.0
