# SPDX-License-Identifier: GPL-3.0-or-later
"""Immagini sintetiche deterministiche per test e self-test."""

from __future__ import annotations

import cv2
import numpy as np


def make_rock_pile(
    width: int = 900,
    height: int = 640,
    n_rows: int = 4,
    n_cols: int = 5,
    seed: int = 42,
) -> np.ndarray:
    """Crea un deposito sintetico di blocchi poligonali separati da fessure scure."""
    rng = np.random.default_rng(seed)
    background = 48 + rng.normal(0, 4, (height, width)).astype(np.float32)
    image = np.dstack([background, background, background]).astype(np.float32)
    cell_w = width / n_cols
    cell_h = height / n_rows
    for r in range(n_rows):
        for c in range(n_cols):
            cx = (c + 0.5) * cell_w + rng.uniform(-0.08, 0.08) * cell_w
            cy = (r + 0.5) * cell_h + rng.uniform(-0.08, 0.08) * cell_h
            radius = min(cell_w, cell_h) * rng.uniform(0.27, 0.37)
            num_vertices = int(rng.integers(6, 10))
            angles = np.sort(rng.uniform(0, 2 * np.pi, num_vertices))
            radii = radius * rng.uniform(0.78, 1.0, num_vertices)
            pts = np.column_stack([cx + radii * np.cos(angles), cy + radii * np.sin(angles)]).astype(np.int32)
            base = float(rng.uniform(150, 225))
            mask = np.zeros((height, width), dtype=np.uint8)
            cv2.fillPoly(mask, [pts], 255)
            # Sfumatura interna: luce dall'alto a sinistra.
            yy, xx = np.mgrid[0:height, 0:width]
            shade = base + 22 * (0.5 - yy / height) + 12 * (0.5 - xx / width)
            region = mask > 0
            for ch in range(3):
                image[:, :, ch][region] = shade[region] + rng.normal(0, 3, region.sum()) + (ch - 1) * 2
            # Fessura scura attorno al blocco (contorno).
            contour, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(image, contour, -1, (28, 30, 34), 2)
    image = cv2.GaussianBlur(np.clip(image, 0, 255).astype(np.uint8), (3, 3), 0.7)
    noise = rng.normal(0, 2.0, image.shape)
    return np.clip(image.astype(np.float32) + noise, 0, 255).astype(np.uint8)


def make_label_map(width: int = 400, height: int = 300, seed: int = 7) -> np.ndarray:
    """Maschera con forme geometriche note per test di morfometria."""
    labels = np.zeros((height, width), dtype=np.int32)
    cv2.circle(labels, (90, 90), 45, 1, -1)
    cv2.rectangle(labels, (200, 60), (320, 140), 2, -1)
    cv2.ellipse(labels, (100, 220), (60, 25), 20, 0, 360, 3, -1)
    pts = np.array([[230, 200], [300, 185], [340, 250], [280, 280], [220, 255]], dtype=np.int32)
    cv2.fillPoly(labels, [pts], 4)
    return labels
