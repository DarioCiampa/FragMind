# SPDX-License-Identifier: GPL-3.0-or-later
"""Morfometria 2D dei blocchi tracciati manualmente.

Il dato primo è il poligono chiuso disegnato dall'operatore. Da esso derivano
tutte le grandezze, senza segmentazione automatica e senza inventare scale.

Definizioni (unità native: pixel dell'immagine originale)
---------------------------------------------------------
Area A
    Area del poligono con la formula di Gauss (shoelace).
Perimetro P
    Somma delle lunghezze dei lati del poligono chiuso.
Diametro equivalente Deq
    Deq = 2 * sqrt(A / pi): diametro del cerchio di pari area.
Grandezze 2D
    L = diametro massimo di Feret; W = diametro minimo di Feret; A = area;
    P = perimetro; Deq = 2*sqrt(A/pi); Di = diametro del cerchio inscritto
    massimo; Dc = diametro del cerchio circoscritto minimo.
    In una singola proiezione il terzo asse non è misurabile. Per questo il
    campo legacy c (Feret minimo) non viene più usato come asse e la
    sfericità di Krumbein viene calcolata solo se l'utente importa un valore
    esterno c_external (campo o DSM).
Arrotondamento (Wadell 1932, stimatore per apertura)
    R = raggio del cerchio inscritto massimo. Si cerca il massimo raggio r
    per cui l'apertura morfologica del poligono non rimuove più di 0,2%
    dell'area; r/R è la stima di Wadell. L'apertura è calcolata sul poligono
    vettoriale, non sul reticolo di pixel, e quindi non dipende dalla
    densità dei vertici. Lo stimatore locale di curvatura resta disponibile
    come controllo. Le classi sono quelle di Powers (1953): valori sotto
    0,12 sono fuori scala e non vengono chiamati «molto angolosi».
Sfericità di proiezione (Riley 1941)
    sqrt(Di/Dc), adimensionale. Per un cerchio vale 1.
Matrice
    Frazione areale esatta della ROI non coperta dall'unione dei poligoni
    visibili. Comprende ombre, fondo e materiale fine: è una misura areale,
    non una stima composizionale o volumetrica. Lo spazio interblocco è la
    distanza minima bordo-bordo tra le parti visibili dei blocchi.
"""

from __future__ import annotations

import math
from typing import Any, Iterable, Optional, Sequence

import cv2
import numpy as np
from scipy.optimize import least_squares

from .geometry import (
    clipped,
    max_feret,
    min_feret,
    opening_roundness,
    polygon as exact_polygon,
    riley_projection_sphericity,
    shape_metrics,
    union_area,
)
from .models import Block, Calibration, Roi

# Soglia di classificabilità determinata dalla suite sintetica P0.4.
# Sotto questo raggio inscritto la risoluzione non permette di distinguere
# uno spigolo da una faccia rettilinea.
ROUNDNESS_MIN_RADIUS_PX = 8.0

# --------------------------------------------------------------------- classi
ROUNDNESS_CLASSES: tuple[tuple[float, str, str], ...] = (
    (0.12, "Fuori scala (<0,12)", "Out of scale"),
    (0.17, "Molto angoloso", "Very angular"),
    (0.25, "Angoloso", "Angular"),
    (0.35, "Sub-angoloso", "Sub-angular"),
    (0.49, "Sub-arrotondato", "Sub-rounded"),
    (0.70, "Arrotondato", "Rounded"),
    (1.01, "Ben arrotondato", "Well-rounded"),
)

SPHERICITY_CLASSES: tuple[tuple[float, str, str], ...] = (
    (0.81, "Bassa sfericità", "Low sphericity"),
    (0.89, "Sotto la media", "Below average"),
    (0.94, "Media", "Average"),
    (0.98, "Sopra la media", "Above average"),
    (1.01, "Alta sfericità", "High sphericity"),
)

# Udden-Wentworth (1922) con suddivisione della ghiaia di Blair & McPherson
# (1999), limiti in mm dal prospetto USGS SIR 2019-5073.  La classe è
# [limite inferiore, limite superiore).  I nomi seguono un'unica serie di
# aggettivi (molto fine, fine, media, grossa, molto grossa; fini, grossi;
# fini, medi, grossi, molto grossi) e non mescolano «fini/grossi» con
# «piccoli/grandi».  Oltre 2.048 mm Blair & McPherson non definiscono un
# grado ulteriore, quindi le classi superiori restano raggruppate.
SIZE_CLASSES_MM: tuple[tuple[float, float, str], ...] = (
    (0.0, 0.0039, "Argilla (<0,0039 mm)"),
    (0.0039, 0.0625, "Silt (0,0039–0,0625 mm)"),
    (0.0625, 2.0, "Sabbia (0,0625–2 mm)"),
    (2.0, 4.0, "Ghiaia molto fine (2–4 mm)"),
    (4.0, 8.0, "Ghiaia fine (4–8 mm)"),
    (8.0, 16.0, "Ghiaia media (8–16 mm)"),
    (16.0, 32.0, "Ghiaia grossa (16–32 mm)"),
    (32.0, 64.0, "Ghiaia molto grossa (32–64 mm)"),
    (64.0, 128.0, "Ciottoli fini (64–128 mm)"),
    (128.0, 256.0, "Ciottoli grossi (128–256 mm)"),
    (256.0, 512.0, "Massi fini (256–512 mm)"),
    (512.0, 1024.0, "Massi medi (512–1.024 mm)"),
    (1024.0, 2048.0, "Massi grossi (1.024–2.048 mm)"),
    (2048.0, float("inf"), "Massi molto grossi (>2.048 mm)"),
)

# Folk (1980): stessi rapporti dimensionali della scala Udden-Wentworth, ma
# denominazione classica delle classi (granule/pebble/cobble/boulder; sabbia
# in cinque classi e silt in tre).  La classe è [limite inferiore, superiore).
FOLK_SIZE_CLASSES_MM: tuple[tuple[float, float, str], ...] = (
    (0.0, 0.0039, "Argilla (<0,0039 mm)"),
    (0.0039, 0.0156, "Silt fine (0,0039–0,0156 mm)"),
    (0.0156, 0.0312, "Silt medio (0,0156–0,0312 mm)"),
    (0.0312, 0.0625, "Silt grosso (0,0312–0,0625 mm)"),
    (0.0625, 0.125, "Sabbia molto fine (0,0625–0,125 mm)"),
    (0.125, 0.25, "Sabbia fine (0,125–0,25 mm)"),
    (0.25, 0.5, "Sabbia media (0,25–0,5 mm)"),
    (0.5, 1.0, "Sabbia grossa (0,5–1 mm)"),
    (1.0, 2.0, "Sabbia molto grossa (1–2 mm)"),
    (2.0, 4.0, "Granuli / granule (2–4 mm)"),
    (4.0, 64.0, "Ciottoli / pebble (4–64 mm)"),
    (64.0, 256.0, "Ciottoli grossi / cobble (64–256 mm)"),
    (256.0, float("inf"), "Massi / boulder (>256 mm)"),
)


def classify_roundness(value: float) -> str:
    """Classe Powers (1953); i valori <0,12 sono fuori scala."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "n/d"
    if not math.isfinite(v):
        return "n/d"
    for limit, italian, _english in ROUNDNESS_CLASSES:
        if v < limit:
            return italian
    return ROUNDNESS_CLASSES[-1][1]


def classify_sphericity(value: float) -> str:
    """Classe di Folk per la sfericità di Krumbein."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "n/d"
    if not math.isfinite(v):
        return "n/d"
    for limit, italian, _english in SPHERICITY_CLASSES:
        if v < limit:
            return italian
    return SPHERICITY_CLASSES[-1][1]


def roundness_class_order() -> list[str]:
    return [item[1] for item in ROUNDNESS_CLASSES]


def sphericity_class_order() -> list[str]:
    return [item[1] for item in SPHERICITY_CLASSES]


def _classify_size(value: float, classes: Iterable[tuple[float, float, str]]) -> str:
    """Classe dimensionale per un diametro in mm secondo lo schema dato."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "n/d"
    if not math.isfinite(v) or v <= 0:
        return "n/d"
    classes = tuple(classes)
    for low, high, label in classes:
        if low <= v < high:
            return label
    return classes[-1][2]


def classify_size_mm(value: float) -> str:
    """Classe Udden-Wentworth/Blair & McPherson per un diametro in mm."""
    return _classify_size(value, SIZE_CLASSES_MM)


def classify_folk_mm(value: float) -> str:
    """Classe Folk (1980) per un diametro in mm."""
    return _classify_size(value, FOLK_SIZE_CLASSES_MM)


def size_class_distribution(
    values_mm: Iterable[float],
    areas: Iterable[float] | None = None,
    classes: Iterable[tuple[float, float, str]] = SIZE_CLASSES_MM,
) -> list[dict[str, Any]]:
    """Conteggi e percentuali per numero e per area proiettata nello schema dato."""
    values = [float(v) for v in values_mm]
    area_values = [max(0.0, float(a)) for a in areas] if areas is not None else []
    if areas is not None and len(area_values) != len(values):
        area_values = []
    total = len(values)
    total_area = sum(area_values)
    classes = tuple(classes)
    classifier = (lambda v: _classify_size(v, classes))
    labels = [classifier(v) for v in values]
    rows = []
    for _low, _high, label in classes:
        idx = [i for i, name in enumerate(labels) if name == label]
        n = len(idx)
        area = sum(area_values[i] for i in idx) if area_values else float("nan")
        rows.append(
            {
                "class": label,
                "n": n,
                "pct": 100.0 * n / total if total else 0.0,
                "area_pct": 100.0 * area / total_area if total_area > 0 else float("nan"),
            }
        )
    return rows


# ------------------------------------------------------------------ geometria
def polygon_array(points: Sequence[tuple[float, float]]) -> np.ndarray:
    arr = np.asarray(points, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] != 2:
        raise ValueError("Il poligono deve essere una sequenza di punti (x, y).")
    return arr


def polygon_area(points: Sequence[tuple[float, float]]) -> float:
    """Area con formula di Gauss (sempre positiva)."""
    arr = polygon_array(points)
    if len(arr) < 3:
        return 0.0
    x = arr[:, 0]
    y = arr[:, 1]
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2.0)


def polygon_perimeter(points: Sequence[tuple[float, float]]) -> float:
    arr = polygon_array(points)
    if len(arr) < 2:
        return 0.0
    diff = np.roll(arr, -1, axis=0) - arr
    return float(np.linalg.norm(diff, axis=1).sum())


def polygon_centroid(points: Sequence[tuple[float, float]]) -> tuple[float, float]:
    arr = polygon_array(points)
    if len(arr) == 0:
        return 0.0, 0.0
    if len(arr) < 3:
        return float(arr[:, 0].mean()), float(arr[:, 1].mean())
    x = arr[:, 0]
    y = arr[:, 1]
    cross = x * np.roll(y, -1) - np.roll(x, -1) * y
    area6 = float(cross.sum())
    if abs(area6) < 1e-12:
        return float(x.mean()), float(y.mean())
    cx = float(((x + np.roll(x, -1)) * cross).sum() / (3.0 * area6))
    cy = float(((y + np.roll(y, -1)) * cross).sum() / (3.0 * area6))
    return cx, cy


def convex_hull(points: Sequence[tuple[float, float]]) -> np.ndarray:
    arr = np.asarray(points, dtype=np.float32).reshape(-1, 1, 2)
    hull = cv2.convexHull(arr)
    if hull is None or len(hull) < 3:
        return np.asarray(points, dtype=np.float64)
    return hull.reshape(-1, 2).astype(np.float64)


def _min_area_rectangle(hull: np.ndarray) -> tuple[float, float, float, float, float]:
    """Rettangolo minimo orientato.

    Restituisce ``(a, b, c, orientation_deg, area)`` dove a >= b sono i lati
    del rettangolo e c è il diametro minimo di Feret (calibro minimo).
    """
    n = len(hull)
    if n < 3:
        return float("nan"), float("nan"), float("nan"), float("nan"), float("inf")
    best_area = float("inf")
    best_long = 0.0
    best_short = 0.0
    best_angle = 0.0
    min_caliper = float("inf")
    for i in range(n):
        p = hull[i]
        q = hull[(i + 1) % n]
        edge = q - p
        length = float(np.hypot(edge[0], edge[1]))
        if length < 1e-9:
            continue
        ux, uy = edge[0] / length, edge[1] / length
        # Estensione lungo il lato e perpendicolare ad esso.
        along = hull[:, 0] * ux + hull[:, 1] * uy
        perp = -hull[:, 0] * uy + hull[:, 1] * ux
        w = float(along.max() - along.min())
        h = float(perp.max() - perp.min())
        width, height = max(w, h), min(w, h)
        area = width * height
        if area < best_area - 1e-9 or (abs(area - best_area) <= 1e-9 and width > best_long):
            best_area = area
            best_long = width
            best_short = height
            best_angle = math.degrees(math.atan2(uy, ux)) if w >= h else math.degrees(math.atan2(ux, -uy))
        min_caliper = min(min_caliper, h)
    if not math.isfinite(best_area):
        return float("nan"), float("nan"), float("nan"), float("nan"), float("inf")
    # Angolo dell'asse maggiore in convenzione matematica (y verso l'alto).
    angle = -best_angle
    while angle <= -90.0:
        angle += 180.0
    while angle > 90.0:
        angle -= 180.0
    return best_long, best_short, min_caliper, angle, best_area


def _polygon_raster(
    points: Sequence[tuple[float, float]],
    shape: Optional[tuple[int, int]] = None,
    pad: int = 3,
) -> tuple[np.ndarray, int, int, float]:
    """Rasterizza il poligono nel suo bbox; restituisce maschera, origine e R."""
    arr = polygon_array(points)
    if shape is None:
        shape = (int(math.ceil(float(arr[:, 1].max()))) + pad + 1, int(math.ceil(float(arr[:, 0].max()))) + pad + 1)
    h, w = int(shape[0]), int(shape[1])
    x0 = max(0, int(math.floor(float(arr[:, 0].min()))) - pad)
    y0 = max(0, int(math.floor(float(arr[:, 1].min()))) - pad)
    x1 = min(w, int(math.ceil(float(arr[:, 0].max()))) + pad + 1)
    y1 = min(h, int(math.ceil(float(arr[:, 1].max()))) + pad + 1)
    if x1 <= x0 or y1 <= y0:
        return np.zeros((1, 1), np.uint8), x0, y0, float("nan")
    mask = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
    local = np.round(arr - np.array([x0, y0])).astype(np.int32)
    cv2.fillPoly(mask, [local], 1)
    if not mask.any():
        return mask, x0, y0, float("nan")
    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    radius = float(dist.max())
    return mask, x0, y0, radius


def interior_point(
    points: Sequence[tuple[float, float]],
    shape: Optional[tuple[int, int]] = None,
) -> tuple[float, float]:
    """Punto interno al poligono, vicino al baricentro, per la numerazione.

    Per poligoni concavi il baricentro può cadere fuori: si sceglie il punto
    di massima distanza dal bordo, che è sempre interno.
    """
    mask, x0, y0, _radius = _polygon_raster(points, shape=shape)
    if mask.size == 0 or not mask.any():
        return polygon_centroid(points)
    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    cy, cx = np.unravel_index(int(np.argmax(dist)), dist.shape)
    return float(cx + x0 + 0.5), float(cy + y0 + 0.5)


def _circumradius(p0: np.ndarray, p1: np.ndarray, p2: np.ndarray) -> np.ndarray:
    a = np.linalg.norm(p1 - p0, axis=-1)
    b = np.linalg.norm(p2 - p1, axis=-1)
    c = np.linalg.norm(p2 - p0, axis=-1)
    cross = np.abs((p1[..., 0] - p0[..., 0]) * (p2[..., 1] - p0[..., 1]) - (p1[..., 1] - p0[..., 1]) * (p2[..., 0] - p0[..., 0]))
    with np.errstate(divide="ignore", invalid="ignore"):
        radius = (a * b * c) / (2.0 * cross)
    return radius


def _smooth_contour(contour: np.ndarray, passes: int = 2) -> np.ndarray:
    """Media mobile circolare leggera per ridurre la scaletta dei pixel."""
    out = contour.astype(np.float64)
    n = len(out)
    if n < 5:
        return out
    for _ in range(max(0, int(passes))):
        out = (np.roll(out, 1, axis=0) + 2.0 * out + np.roll(out, -1, axis=0)) / 4.0
    return out


def _fit_circle_geometric(points: np.ndarray) -> tuple[float, float]:
    """Fit geometrico di un cerchio a un arco di contorno.

    Il fit algebrico (Kasa) sottostima gli archi corti; qui si minimizzano le
    distanze radiali con un piccolo Least Squares, inizializzato da Kasa.
    Restituisce ``(raggio, residuo_RMS)``.
    """
    if len(points) < 5:
        return float("nan"), float("nan")
    x = points[:, 0].astype(float)
    y = points[:, 1].astype(float)
    A = np.column_stack([x, y, np.ones(len(x))])
    b = x * x + y * y
    try:
        sol, *_ = np.linalg.lstsq(A, b, rcond=None)
        cx, cy = sol[0] / 2.0, sol[1] / 2.0
        r0 = math.sqrt(max(sol[2] + cx * cx + cy * cy, 1e-12))
    except Exception:
        return float("nan"), float("nan")

    def residual(params: np.ndarray) -> np.ndarray:
        return np.hypot(x - params[0], y - params[1]) - params[2]

    try:
        result = least_squares(residual, [cx, cy, r0], method="lm", max_nfev=120)
        radius = abs(float(result.x[2]))
        rms = float(np.sqrt(np.mean(residual(result.x) ** 2)))
        if not math.isfinite(radius) or radius <= 0:
            return float("nan"), float("nan")
        return radius, rms
    except Exception:
        return r0, float("nan")


def _local_corner_radii(
    contour: np.ndarray,
    approx: np.ndarray,
    window: int,
    radius: float,
) -> list[float]:
    """Raggi di curvatura locali nei vertici del contorno semplificato."""
    n = len(contour)
    radii: list[float] = []
    for vertex in approx:
        idx = int(np.argmin(((contour - vertex) ** 2).sum(axis=1)))
        idxs = np.arange(idx - window, idx + window + 1) % n
        r, _rms = _fit_circle_geometric(contour[idxs])
        if math.isfinite(r) and 0.2 < r <= radius * 3.0:
            radii.append(float(min(r, radius)))
    return radii


def wadell_roundness(
    points: Sequence[tuple[float, float]],
    shape: Optional[tuple[int, int]] = None,
) -> float:
    """Stima di Wadell: media dei raggi di curvatura degli spigoli / R.

    Il raggio locale è stimato con un fit geometrico di cerchio su una finestra
    adattiva: si parte da pochi pixel e si allarga la finestra in funzione del
    raggio trovato. Una finestra troppo piccola è dominata dalla scaletta dei
    pixel; una troppo grande supera l'arco dello spigolo e ne sovrastima il
    raggio. Il criterio ``0.35 * r`` converge al raggio dell'arco sia per un
    cerchio sia per uno spigolo arrotondato.

    Restituisce NaN per blocchi troppo piccoli (R < 8 px) o degeneri: in quel
    caso la classificazione non è affidabile e viene dichiarata "n/d".
    """
    mask, _x0, _y0, radius = _polygon_raster(points, shape=shape)
    if not math.isfinite(radius) or radius < 8.0 or not mask.any():
        return float("nan")
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return float("nan")
    contour = max(contours, key=cv2.contourArea).reshape(-1, 2)
    n = len(contour)
    if n < 12:
        return float("nan")
    smooth = _smooth_contour(contour, passes=2)
    perimeter = float(cv2.arcLength(contour.reshape(-1, 1, 2), True))
    if perimeter <= 0:
        return float("nan")
    epsilon = max(1.0, 0.009 * perimeter)
    approx = cv2.approxPolyDP(
        smooth.astype(np.float32).reshape(-1, 1, 2), epsilon, True
    ).reshape(-1, 2)
    if len(approx) < 3:
        return float("nan")

    window = int(np.clip(round(0.03 * perimeter), 3, 8))
    max_window = int(max(3, min(40, round(0.45 * radius))))
    best_radii: list[float] = []
    for _ in range(4):
        radii = _local_corner_radii(smooth, approx, window, radius)
        if not radii:
            break
        best_radii = radii
        median_r = float(np.median(radii))
        next_window = int(np.clip(round(0.35 * median_r), 3, max_window))
        if next_window == window:
            break
        window = next_window
    if not best_radii:
        return float("nan")
    # Media di Wadell, con esclusione degli outlier dovuti a vertici di
    # semplificazione caduti su tratti rettilinei.
    values = np.asarray(best_radii, dtype=float)
    median = float(np.median(values))
    values = values[(values >= 0.25 * median) & (values <= 2.0 * median)]
    if values.size == 0:
        values = np.asarray(best_radii, dtype=float)
    value = float(np.mean(values) / radius)
    return float(np.clip(value, 0.0, 1.0))


def krumbein_sphericity(a: float, b: float, c: float) -> float:
    """Sfericità di Krumbein (1941) sulla terna apparente a >= b >= c."""
    try:
        a, b, c = float(a), float(b), float(c)
    except (TypeError, ValueError):
        return float("nan")
    if not all(math.isfinite(v) and v > 0 for v in (a, b, c)):
        return float("nan")
    if b > a:
        a, b = b, a
    if c > b:
        b, c = c, b
    if c > b:
        b, c = c, b
    return float(np.clip((b * c / (a * a)) ** (1.0 / 3.0), 0.0, 1.0))


# ------------------------------------------------------------------ misura
def measure_polygon(
    points: Sequence[tuple[float, float]],
    label: int,
    shape: tuple[int, int],
    compute_roundness: bool = True,
    c_external_px: float = float("nan"),
    c_external_source: str = "",
    visible_polygon: Optional[Sequence[tuple[float, float]]] = None,
    occlusion_fraction: float = 0.0,
    perimeter_occluded_fraction: float = 0.0,
    occluded_by: Optional[Sequence[int]] = None,
    overlap_decision: str = "",
    inferred_polygon: Optional[Sequence[tuple[float, float]]] = None,
    z_level: int = 0,
    confidence: str = "",
) -> Optional[Block]:
    """Misura un poligono chiuso e restituisce un :class:`Block` 2D.

    ``points`` è il contorno originale dell'operatore; ``visible_polygon`` è
    la parte non coperta da altri blocchi. Le grandezze geometriche sono
    calcolate sulla parte visibile, mentre il contorno originale resta nel
    campo ``polygon`` per la traccia e per la diagnostica delle occlusioni.
    """
    arr = polygon_array(points)
    if len(arr) < 3:
        return None
    visible = polygon_array(visible_polygon) if visible_polygon is not None and len(visible_polygon) >= 3 else arr
    try:
        metrics = shape_metrics(visible)
        outline_metrics = shape_metrics(arr)
    except Exception:
        return None
    if not metrics:
        return None
    area = float(metrics["area_px"])
    if not math.isfinite(area) or area < 1.0:
        return None
    perimeter = float(metrics["perimeter_px"])
    if not math.isfinite(perimeter) or perimeter <= 0:
        return None
    L = float(metrics["feret_max_px"])
    W = float(metrics["feret_min_px"])
    if not (math.isfinite(L) and math.isfinite(W) and L > 0 and W > 0):
        return None
    cx, cy = polygon_centroid(visible)
    lx, ly = interior_point(visible, shape=shape)
    minx, miny = float(visible[:, 0].min()), float(visible[:, 1].min())
    maxx, maxy = float(visible[:, 0].max()), float(visible[:, 1].max())
    h, w = shape
    bbox = (
        max(0, min(h, int(math.floor(miny)))),
        max(0, min(w, int(math.floor(minx)))),
        max(0, min(h, int(math.ceil(maxy)) + 1)),
        max(0, min(w, int(math.ceil(maxx)) + 1)),
    )
    roundness = float("nan")
    roundness_local = float("nan")
    roundness_radius = float(metrics.get("inscribed_radius_px", float("nan")))
    roundness_reliable = False
    roundness_flag = "n/d"
    if compute_roundness and perimeter_occluded_fraction <= 0.20:
        roundness, roundness_radius, _r_px = opening_roundness(visible)
        roundness_local = wadell_roundness(visible, shape=shape)
        roundness_reliable = bool(
            math.isfinite(roundness)
            and math.isfinite(roundness_radius)
            and roundness_radius >= ROUNDNESS_MIN_RADIUS_PX
        )
        if not roundness_reliable:
            roundness = float("nan")
            roundness_flag = f"n/d (R < {ROUNDNESS_MIN_RADIUS_PX:g} px)"
        elif roundness < 0.12:
            roundness_flag = "fuori scala (<0,12)"
        else:
            roundness_flag = "ok"
    elif perimeter_occluded_fraction > 0.20:
        roundness_flag = "n/d (perimetro occluso >20%)"
    roundness_class = classify_roundness(roundness) if roundness_reliable else "n/d"
    c_ext = float(c_external_px)
    has_c = math.isfinite(c_ext) and c_ext > 0
    sphericity = krumbein_sphericity(L, W, c_ext) if has_c else float("nan")
    sphericity_class = classify_sphericity(sphericity) if has_c else "n/d"
    visible_pts = [(float(x), float(y)) for x, y in visible]
    outline_pts = [(float(x), float(y)) for x, y in arr]
    return Block(
        label=int(label),
        area_px=float(area),
        perimeter_px=float(perimeter),
        eq_diameter_px=float(metrics["eq_diameter_px"]),
        major_px=float(L),
        minor_px=float(c_ext) if has_c else float("nan"),
        orientation_deg=float(metrics["orientation_deg"]),
        solidity=float(metrics["solidity"]),
        convexity=float(metrics["convexity"]),
        circularity=float(metrics["circularity"]),
        elongation=float(metrics["elongation"]),
        shape_index=float(metrics["shape_index"]),
        centroid_x=float(cx),
        centroid_y=float(cy),
        bbox=bbox,
        mid_px=float(W),
        roundness=float(roundness),
        roundness_class=roundness_class,
        sphericity=float(sphericity),
        sphericity_class=sphericity_class,
        polygon=outline_pts,
        label_x=float(lx),
        label_y=float(ly),
        feret_max_px=float(L),
        feret_min_px=float(W),
        inscribed_diameter_px=float(metrics["inscribed_diameter_px"]),
        circumscribed_diameter_px=float(metrics["circumscribed_diameter_px"]),
        riley_sphericity=float(metrics["riley_sphericity"]),
        roundness_radius_px=float(roundness_radius),
        roundness_reliable=roundness_reliable,
        roundness_method="opening_morphology",
        roundness_opening=float(roundness),
        roundness_local=float(roundness_local),
        roundness_flag=roundness_flag,
        c_external_px=float(c_ext) if has_c else float("nan"),
        c_external_source=c_external_source if has_c else "",
        visible_polygon=visible_pts,
        outline_polygon=outline_pts,
        occlusion_fraction=float(max(0.0, min(1.0, occlusion_fraction))),
        perimeter_occluded_fraction=float(max(0.0, min(1.0, perimeter_occluded_fraction))),
        occluded_by=[int(v) for v in (occluded_by or [])],
        overlap_decision=overlap_decision,
        inferred_polygon=[(float(x), float(y)) for x, y in (inferred_polygon or [])],
        z_level=int(z_level),
        confidence=confidence,
    )


def simplify_polygon(points: Sequence[tuple[float, float]], tolerance: float = 1.5) -> list[tuple[float, float]]:
    """Semplifica un tracciato a mano libera (Douglas-Peucker)."""
    arr = polygon_array(points).astype(np.float32)
    if len(arr) < 3:
        return [(float(x), float(y)) for x, y in arr]
    closed = cv2.approxPolyDP(arr.reshape(-1, 1, 2), max(0.1, float(tolerance)), True)
    if closed is None or len(closed) < 3:
        return [(float(x), float(y)) for x, y in arr]
    return [(float(x), float(y)) for x, y in closed.reshape(-1, 2)]


# ------------------------------------------------------------------- matrice
def _scaled_polygon(points: Sequence[tuple[float, float]], scale: float) -> np.ndarray:
    return np.round(polygon_array(points) * scale).astype(np.int32)


def _bboxes_overlap(blocks: Sequence[Block]) -> bool:
    """True se due bounding box dei blocchi si sovrappongono."""
    boxes = [b.bbox for b in blocks if len(b.polygon) >= 3]
    for i in range(len(boxes)):
        r0, c0, r1, c1 = boxes[i]
        for j in range(i + 1, len(boxes)):
            s0, d0, s1, d1 = boxes[j]
            if c0 < d1 and d0 < c1 and r0 < s1 and s0 < r1:
                return True
    return False


def matrix_metrics(
    blocks: Sequence[Block],
    roi: Optional[Roi],
    shape: tuple[int, int],
    resolution_px: Optional[float] = 1.0,
) -> dict[str, Any]:
    """Exact areal matrix fraction and visible inter-block gaps.

    Matrix = 1 - area(union of visible polygons ∩ ROI) / area(ROI).  The ROI
    area always comes from its polygon.  Sum of visible areas and union area
    are reported separately so that ``coverage <= sum(areas)`` is explicit.
    No raster approximation is used here.
    """
    h, w = int(shape[0]), int(shape[1])
    if h <= 0 or w <= 0:
        return {"ok": False}
    valid_blocks = [b for b in blocks if len(b.visible_polygon or b.polygon) >= 3]
    if not valid_blocks:
        return {"ok": False, "reason": "nessun poligono visibile nel progetto"}
    roi_geom = exact_polygon(roi.points) if roi is not None and roi.valid else None
    if roi_geom is not None and not roi_geom.is_empty and roi_geom.area > 0:
        roi_area = float(roi_geom.area)
    else:
        roi_geom = None
        roi_area = float(h * w)
    visible: list[Any] = []
    for block in valid_blocks:
        points = block.visible_polygon or block.polygon
        geom = clipped(points, roi.points if roi is not None and roi.valid else None)
        if not geom.is_empty and geom.area > 0:
            visible.append(geom)
    block_area = float(sum(g.area for g in visible))
    covered_area = union_area(visible)
    # Clipping can only reduce the union; the invariant is checked explicitly.
    covered_area = min(covered_area, block_area, roi_area)
    covered_ratio = float(covered_area / max(roi_area, 1e-12))
    block_ratio = float(block_area / max(roi_area, 1e-12))
    overlap_area = max(0.0, block_area - covered_area)
    matrix_fraction = float(np.clip(1.0 - covered_ratio, 0.0, 1.0))

    gaps: list[float] = []
    for i, block in enumerate(valid_blocks):
        geom = clipped(block.visible_polygon or block.polygon, roi.points if roi is not None and roi.valid else None)
        if geom.is_empty:
            continue
        best = float("inf")
        for j, other in enumerate(valid_blocks):
            if i == j:
                continue
            other_geom = clipped(other.visible_polygon or other.polygon, roi.points if roi is not None and roi.valid else None)
            if other_geom.is_empty:
                continue
            best = min(best, float(geom.distance(other_geom)))
        if math.isfinite(best):
            gaps.append(best)
    resolution = (
        float(resolution_px)
        if resolution_px is not None and math.isfinite(float(resolution_px)) and float(resolution_px) > 0
        else 1.0
    )
    gap_stats: dict[str, Any] = {"ok": bool(gaps)}
    if gaps:
        values = np.asarray(gaps, dtype=float)
        below = int(np.count_nonzero(values < resolution)) if math.isfinite(resolution) else 0
        contact_threshold = max(1.0, resolution if math.isfinite(resolution) else 2.0)
        gap_stats.update(
            {
                "mean_px": float(np.mean(values)),
                "median_px": float(np.median(values)),
                "min_px": float(np.min(values)),
                "max_px": float(np.max(values)),
                "n_blocks": int(values.size),
                "n_contacts": int(np.count_nonzero(values <= contact_threshold)),
                "contact_threshold_px": float(contact_threshold),
                "n_below_resolution": below,
                "resolution_px": float(resolution),
                "below_resolution": bool(below),
                "minimum_note": "< risoluzione" if below else "",
            }
        )
    return {
        "ok": True,
        "coverage_mode": "exact_geometry",
        "roi_area_px": float(roi_area),
        "block_area_px": float(block_area),
        "covered_area_px": float(covered_area),
        "overlap_area_px": float(overlap_area),
        "block_fraction": covered_ratio,
        "sum_fraction": block_ratio,
        "overlap_fraction": float(overlap_area / max(block_area, 1e-12)),
        "matrix_fraction": matrix_fraction,
        "resolution_px": float(resolution),
        "gap": gap_stats,
    }


# ------------------------------------------------------------------ statistiche
def _finite(values: Iterable[float]) -> np.ndarray:
    arr = np.asarray(list(values), dtype=float)
    return arr[np.isfinite(arr)]


def _mode_bin(values: np.ndarray) -> tuple[float, int, float, float]:
    """Moda di una variabile continua come centro della classe più frequente.

    Il numero di classi segue la regola di Freedman-Diaconis, con limiti
    5-30 per evitare istogrammi illeggibili su campioni piccoli o enormi.
    Restituisce (centro, frequenza, limite_inferiore, limite_superiore).
    """
    if values.size == 0:
        return float("nan"), 0, float("nan"), float("nan")
    if values.size == 1 or float(np.max(values) - np.min(values)) < 1e-12:
        v = float(np.mean(values))
        return v, int(values.size), v, v
    q25, q75 = np.percentile(values, (25, 75))
    iqr = float(q75 - q25)
    span = float(np.max(values) - np.min(values))
    if iqr > 1e-12:
        width = 2.0 * iqr / (values.size ** (1.0 / 3.0))
        bins = int(np.clip(math.ceil(span / max(width, 1e-12)), 5, 30))
    else:
        bins = int(np.clip(math.ceil(math.sqrt(values.size)), 5, 30))
    counts, edges = np.histogram(values, bins=bins)
    idx = int(np.argmax(counts))
    center = float((edges[idx] + edges[idx + 1]) / 2.0)
    return center, int(counts[idx]), float(edges[idx]), float(edges[idx + 1])


def _weighted_quantile(values: np.ndarray, weights: np.ndarray | None, q: float) -> float:
    if values.size == 0:
        return float("nan")
    if weights is None or weights.size != values.size or float(weights.sum()) <= 0:
        return float(np.quantile(values, q))
    order = np.argsort(values)
    vals = values[order]
    w = weights[order]
    cumulative = np.cumsum(w)
    cutoff = q * float(cumulative[-1])
    index = int(np.searchsorted(cumulative, cutoff, side="left"))
    return float(vals[min(index, len(vals) - 1)])


def _kde_mode(values: np.ndarray, log_scale: bool) -> tuple[float, float]:
    """KDE mode and bandwidth; dimensional variables use log space."""
    arr = values[np.isfinite(values)]
    if arr.size < 2:
        return float(arr[0]) if arr.size else float("nan"), float("nan")
    if log_scale:
        arr = arr[arr > 0]
        if arr.size < 2:
            return float("nan"), float("nan")
        work = np.log(arr)
    else:
        work = arr
    try:
        from scipy.stats import gaussian_kde

        kde = gaussian_kde(work)
        spread = float(np.std(work, ddof=1)) if work.size > 1 else 0.0
        bandwidth = float(kde.factor * spread)
        low, high = float(np.min(work)), float(np.max(work))
        if high - low < 1e-9:
            return float(np.exp(work[0])) if log_scale else float(work[0]), bandwidth
        grid = np.linspace(low - 0.5 * spread, high + 0.5 * spread, 512)
        peak = float(grid[int(np.argmax(kde(grid)))])
        return (float(np.exp(peak)) if log_scale else peak), bandwidth
    except Exception:
        return float(np.median(arr)), float("nan")


def _bootstrap_ci(values: np.ndarray, stat, n_boot: int = 2000, seed: int = 20261205) -> tuple[float, float]:
    arr = values[np.isfinite(values)]
    if arr.size < 3 or n_boot <= 0:
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    samples = np.empty(int(n_boot), dtype=float)
    for i in range(int(n_boot)):
        draw = rng.choice(arr, size=arr.size, replace=True)
        samples[i] = stat(draw)
    finite = samples[np.isfinite(samples)]
    if finite.size == 0:
        return float("nan"), float("nan")
    return float(np.quantile(finite, 0.025)), float(np.quantile(finite, 0.975))


def _stats(
    values: Iterable[float],
    *,
    weights: Iterable[float] | None = None,
    dimensional: bool = False,
    bootstrap: int = 2000,
) -> dict[str, Any]:
    """Descriptive statistics with explicit definitions and bootstrap CIs.

    ``dimensional`` selects the log-scale KDE mode for lengths and areas;
    shape and roundness variables use a linear KDE.  The median and the mode
    carry a 95% percentile bootstrap interval on the same weights.
    """
    arr = _finite(values)
    weight_arr = _finite(weights) if weights is not None else None
    if weight_arr is not None and weight_arr.size != arr.size:
        weight_arr = None
    if arr.size == 0:
        return {
            "n": 0, "mean": float("nan"), "median": float("nan"), "std": float("nan"),
            "min": float("nan"), "max": float("nan"), "mode": float("nan"),
            "mode_n": 0, "mode_low": float("nan"), "mode_high": float("nan"),
            "total": float("nan"), "q1": float("nan"), "q3": float("nan"), "iqr": float("nan"),
            "geometric_mean": float("nan"), "d16": float("nan"), "d50": float("nan"),
            "d84": float("nan"), "median_ci": (float("nan"), float("nan")),
            "mode_ci": (float("nan"), float("nan")), "bandwidth": float("nan"),
            "rho_mean": float("nan"),
        }
    mode, bandwidth = _kde_mode(arr, log_scale=dimensional)
    positive = arr[arr > 0]
    geometric_mean = float(np.exp(np.mean(np.log(positive)))) if positive.size == arr.size and arr.size else float("nan")
    rho_mean = float(2.0 ** (-np.mean(-np.log2(positive)))) if positive.size == arr.size and arr.size else float("nan")
    q1 = _weighted_quantile(arr, weight_arr, 0.25)
    q3 = _weighted_quantile(arr, weight_arr, 0.75)
    if weight_arr is not None and float(weight_arr.sum()) > 0:
        mean = float(np.average(arr, weights=weight_arr))
        var = float(np.average((arr - mean) ** 2, weights=weight_arr)) * arr.size / max(1, arr.size - 1)
    else:
        mean = float(np.mean(arr))
        var = float(np.var(arr, ddof=1)) if arr.size > 1 else 0.0
    median_ci = _bootstrap_ci(arr, np.median, bootstrap)
    mode_ci = _bootstrap_ci(arr, lambda draw: _kde_mode(draw, log_scale=dimensional)[0], min(bootstrap, 500))
    return {
        "n": int(arr.size),
        "mean": mean,
        "median": _weighted_quantile(arr, weight_arr, 0.5),
        "std": float(math.sqrt(max(0.0, var))),
        "min": float(np.min(arr)),
        "max": float(np.max(arr)),
        "mode": mode,
        "mode_n": 0,
        "mode_low": float("nan"),
        "mode_high": float("nan"),
        "total": float(np.sum(arr)),
        "q1": q1,
        "q3": q3,
        "iqr": float(q3 - q1),
        "geometric_mean": geometric_mean,
        "d16": _weighted_quantile(arr, weight_arr, 0.16),
        "d50": _weighted_quantile(arr, weight_arr, 0.50),
        "d84": _weighted_quantile(arr, weight_arr, 0.84),
        "median_ci": median_ci,
        "mode_ci": mode_ci,
        "bandwidth": bandwidth,
        "rho_mean": rho_mean,
    }


def _class_widths(order: Sequence[str], classes) -> dict[str, float]:
    widths: dict[str, float] = {}
    low = 0.0
    for limit, italian, _english in classes:
        if italian in order:
            widths[italian] = max(1e-12, float(limit) - low)
        low = float(limit)
    return widths


def class_distribution(values: Iterable[float], order: Sequence[str], classifier) -> list[dict[str, Any]]:
    """Counts, percentages and density normalised by class width.

    Powers classes have unequal and increasing widths: comparing raw counts
    would make the widest class look like a mode.  ``density`` is percent per
    unit of the roundness scale and is always reported next to the count.
    """
    names = [classifier(v) for v in values]
    total = len(names)
    widths = _class_widths(order, ROUNDNESS_CLASSES if classifier is classify_roundness else SPHERICITY_CLASSES)
    rows = []
    for name in order:
        count = names.count(name)
        width = widths.get(name, 0.0)
        rows.append(
            {
                "class": name,
                "n": int(count),
                "pct": float(100.0 * count / total) if total else 0.0,
                "width": float(width),
                "density": float(100.0 * count / total / width) if total and width > 0 else 0.0,
            }
        )
    unknown = names.count("n/d")
    if unknown:
        rows.append({"class": "n/d", "n": int(unknown), "pct": float(100.0 * unknown / total) if total else 0.0, "width": 0.0, "density": 0.0})
    return rows


def _modal_class(rows: Sequence[dict[str, Any]]) -> str:
    valid = [row for row in rows if row["class"] != "n/d" and row["n"] > 0]
    if not valid:
        return "n/d"
    return max(valid, key=lambda row: row["n"])["class"]


def roi_summary(
    blocks: Sequence[Block],
    roi: Optional[Roi],
    shape: tuple[int, int],
    unit: str = "px",
    resolution_px: Optional[float] = None,
    eq_threshold_px: Optional[float] = None,
) -> dict[str, Any]:
    """Statistics for blocks inside the ROI, by number and by projected area.

    ``eq_threshold_px`` applies the detection truncation and records the
    excluded blocks.  The caller can call this function again without the
    threshold to obtain the untruncated comparison.  All values remain in
    pixels; metric conversion happens in the UI/report.
    """
    total_blocks = list(blocks)
    selected = [
        b for b in total_blocks
        if eq_threshold_px is None or float(b.eq_diameter_px) >= float(eq_threshold_px)
    ]
    excluded = [b for b in total_blocks if b not in selected]
    weights = [max(0.0, float(b.area_px)) for b in selected]
    area = _stats((b.area_px for b in selected), dimensional=True)
    deq = _stats((b.eq_diameter_px for b in selected), dimensional=True)
    L_stats = _stats((b.feret_max_px if math.isfinite(b.feret_max_px) else b.major_px for b in selected), dimensional=True)
    W_stats = _stats((b.feret_min_px if math.isfinite(b.feret_min_px) else b.mid_px for b in selected), dimensional=True)
    riley = _stats((b.riley_sphericity for b in selected))
    roundness = _stats((b.roundness for b in selected))
    round_rows = class_distribution([b.roundness for b in selected], roundness_class_order(), classify_roundness)
    by_area = {
        "deq": _stats((b.eq_diameter_px for b in selected), weights=weights, dimensional=True, bootstrap=0),
        "L": _stats((b.feret_max_px if math.isfinite(b.feret_max_px) else b.major_px for b in selected), weights=weights, dimensional=True, bootstrap=0),
        "W": _stats((b.feret_min_px if math.isfinite(b.feret_min_px) else b.mid_px for b in selected), weights=weights, dimensional=True, bootstrap=0),
        "area": _stats((b.area_px for b in selected), weights=weights, dimensional=True, bootstrap=0),
        "roundness": _stats((b.roundness for b in selected), weights=weights, bootstrap=0),
        "riley": _stats((b.riley_sphericity for b in selected), weights=weights, bootstrap=0),
    }
    has_external = any(math.isfinite(float(getattr(b, "c_external_px", float("nan")))) for b in blocks)
    sphericity = _stats((b.sphericity for b in selected)) if has_external else _stats([])
    sph_rows = class_distribution([b.sphericity for b in selected], sphericity_class_order(), classify_sphericity) if has_external else []
    return {
        "n": len(selected),
        "n_total": len(total_blocks),
        "unit": unit,
        "area": area,
        "deq": deq,
        "L": L_stats,
        "W": W_stats,
        "a": L_stats,
        "b": W_stats,
        "c": _stats([]),
        "riley": riley,
        "roundness": roundness,
        "sphericity": sphericity,
        "roundness_classes": round_rows,
        "sphericity_classes": sph_rows,
        "by_area": by_area,
        "modal_roundness_class": "n/d",
        "modal_sphericity_class": "n/d",
        "matrix": matrix_metrics(blocks, roi, shape, resolution_px=resolution_px),
        "legacy_c_available": has_external,
        "id_gaps": _id_gaps(blocks),
        "threshold": {
            "eq_threshold_px": float(eq_threshold_px) if eq_threshold_px is not None else None,
            "n_excluded": len(excluded),
            "excluded_labels": [int(b.label) for b in excluded],
        },
    }


def measure_manual_blocks(
    polygons: Sequence[tuple[int, Sequence[tuple[float, float]]]],
    shape: tuple[int, int],
    progress: Optional[Any] = None,
) -> list[Block]:
    """Misura una sequenza di ``(label, polygon)``; utile per test e batch."""
    blocks: list[Block] = []
    total = max(1, len(polygons))
    for index, (label, points) in enumerate(polygons, start=1):
        block = measure_polygon(points, int(label), shape)
        if block is not None:
            blocks.append(block)
        if progress is not None:
            try:
                progress(int(100 * index / total), f"Misura blocco {index}/{total}")
            except Exception:
                pass
    return blocks


def convert_summary(
    summary: dict[str, Any],
    calibration: Optional[Calibration],
    unit: str = "cm",
) -> dict[str, Any]:
    """Converte una sintesi ROI dai pixel all'unità metrica richiesta.

    Arrotondamento e sfericità restano adimensionali; aree e lunghezze sono
    convertite con la calibrazione dell'immagine. Senza calibrazione la sintesi
    resta in pixel e l'unità dichiarata è ``px``.
    """
    calibrated = calibration is not None and calibration.valid
    out = dict(summary)
    out["unit"] = unit if calibrated else "px"
    out["area_unit"] = f"{unit}²" if calibrated else "px²"

    def convert_stats(stats: dict[str, Any], power: int) -> dict[str, Any]:
        converted = dict(stats)
        for key in ("mean", "median", "std", "min", "max", "mode", "mode_low", "mode_high", "total",
                    "q1", "q3", "iqr", "geometric_mean", "d16", "d50", "d84"):
            value = stats.get(key)
            if value is None or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                continue
            if calibrated:
                converted[key] = (
                    calibration.area_in(float(value), unit)
                    if power == 2
                    else calibration.length_in(float(value), unit)
                )
            else:
                converted[key] = float(value)
        for key in ("median_ci", "mode_ci"):
            pair = stats.get(key)
            if isinstance(pair, (tuple, list)) and len(pair) == 2:
                converted[key] = tuple(
                    (
                        calibration.area_in(float(v), unit)
                        if power == 2
                        else calibration.length_in(float(v), unit)
                    ) if calibrated and math.isfinite(float(v)) else float(v)
                    for v in pair
                )
        return converted

    out["area"] = convert_stats(summary.get("area", {}), 2)
    for key in ("deq", "L", "W", "a", "b"):
        out[key] = convert_stats(summary.get(key, {}), 1)
    # c is legacy and is only meaningful when an external third axis exists.
    out["c"] = convert_stats(summary.get("c", {}), 1)
    for key in ("riley", "roundness", "sphericity"):
        out[key] = dict(summary.get(key, {}))
    if summary.get("by_area"):
        out["by_area"] = {
            "area": convert_stats(summary["by_area"].get("area", {}), 2),
            "deq": convert_stats(summary["by_area"].get("deq", {}), 1),
            "L": convert_stats(summary["by_area"].get("L", {}), 1),
            "W": convert_stats(summary["by_area"].get("W", {}), 1),
            "roundness": dict(summary["by_area"].get("roundness", {})),
            "riley": dict(summary["by_area"].get("riley", {})),
        }
    matrix = dict(summary.get("matrix", {}))
    if matrix.get("ok"):
        matrix["roi_area"] = (
            calibration.area_in(matrix.get("roi_area_px", 0.0), unit) if calibrated else matrix.get("roi_area_px", 0.0)
        )
        matrix["block_area"] = (
            calibration.area_in(matrix.get("block_area_px", 0.0), unit) if calibrated else matrix.get("block_area_px", 0.0)
        )
        matrix["covered_area"] = (
            calibration.area_in(matrix.get("covered_area_px", 0.0), unit) if calibrated else matrix.get("covered_area_px", 0.0)
        )
        matrix["overlap_area"] = (
            calibration.area_in(matrix.get("overlap_area_px", 0.0), unit) if calibrated else matrix.get("overlap_area_px", 0.0)
        )
        gap = dict(matrix.get("gap", {}))
        if gap.get("ok"):
            for key in ("mean_px", "median_px", "min_px", "max_px", "contact_threshold_px", "resolution_px"):
                value = gap.get(key)
                if value is not None and calibrated:
                    gap[key.replace("_px", "")] = calibration.length_in(float(value), unit)
                elif value is not None:
                    gap[key.replace("_px", "")] = float(value)
        matrix["gap"] = gap
    out["matrix"] = matrix
    return out


def _id_gaps(blocks: Sequence[Block]) -> list[int]:
    """Missing positive IDs in the current numbering (never silently hidden)."""
    labels = sorted({int(b.label) for b in blocks if int(b.label) > 0})
    if not labels:
        return []
    used = set(labels)
    return [value for value in range(1, labels[-1] + 1) if value not in used]


def renumber_blocks(blocks: Sequence[Block]) -> list[Block]:
    """Rinumera i blocchi 1..N mantenendo l'ordine corrente."""
    out: list[Block] = []
    for index, block in enumerate(blocks, start=1):
        clone = Block.from_dict(block.as_dict())
        clone.label = index
        out.append(clone)
    return out
