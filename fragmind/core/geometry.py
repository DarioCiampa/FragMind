# SPDX-License-Identifier: GPL-3.0-or-later
"""Exact 2D geometry used by the manual block mapper.

All planar operations are delegated to Shapely where an exact or robust
predicate is available.  The primary data are the operator's closed polygons;
measurements are derived and never replace them.
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence

import numpy as np
import shapely
from shapely.geometry import Polygon
from shapely.ops import unary_union


Point = tuple[float, float]


def polygon(points: Sequence[Point]) -> Polygon:
    """Build a valid polygon, repairing self-intersections when necessary."""
    geom = Polygon([(float(x), float(y)) for x, y in points])
    if geom.is_empty:
        return geom
    if not geom.is_valid:
        geom = shapely.make_valid(geom)
        if geom.geom_type == "MultiPolygon":
            geom = max(geom.geoms, key=lambda part: part.area)
    return geom


def clipped(points: Sequence[Point], roi: Sequence[Point] | None) -> Polygon:
    geom = polygon(points)
    if roi is None or len(roi) < 3:
        return geom
    return geom.intersection(polygon(roi))


def union_area(geometries: Iterable[Polygon]) -> float:
    parts = [g for g in geometries if not g.is_empty and g.area > 0]
    if not parts:
        return 0.0
    return float(unary_union(parts).area)


def max_feret(points: Sequence[Point]) -> tuple[float, float]:
    """Maximum Feret diameter (L) and its orientation in degrees [0, 180)."""
    arr = np.asarray(points, dtype=float)
    if len(arr) < 2:
        return float("nan"), float("nan")
    hull = shapely.convex_hull(Polygon(arr))
    coords = np.asarray(hull.exterior.coords)[:-1] if hull.geom_type == "Polygon" else arr
    if len(coords) < 2:
        return float("nan"), float("nan")
    best = -1.0
    best_pair = (coords[0], coords[1])
    for i in range(len(coords)):
        d = np.linalg.norm(coords - coords[i], axis=1)
        j = int(np.argmax(d))
        if float(d[j]) > best:
            best = float(d[j])
            best_pair = (coords[i], coords[j])
    dx = float(best_pair[1][0] - best_pair[0][0])
    dy = float(best_pair[1][1] - best_pair[0][1])
    angle = math.degrees(math.atan2(dy, dx)) % 180.0
    if angle >= 180.0:
        angle = 0.0
    return best, angle


def min_feret(points: Sequence[Point]) -> float:
    """Minimum Feret diameter (W): minimum width over convex-hull directions."""
    geom = polygon(points)
    if geom.is_empty:
        return float("nan")
    hull = shapely.convex_hull(geom)
    coords = np.asarray(hull.exterior.coords)[:-1] if hull.geom_type == "Polygon" else np.empty((0, 2))
    if len(coords) < 3:
        return float("nan")
    best = float("inf")
    for i in range(len(coords)):
        edge = coords[(i + 1) % len(coords)] - coords[i]
        length = float(np.hypot(edge[0], edge[1]))
        if length < 1e-9:
            continue
        ux, uy = edge[0] / length, edge[1] / length
        perp = -coords[:, 0] * uy + coords[:, 1] * ux
        best = min(best, float(perp.max() - perp.min()))
    return best if math.isfinite(best) else float("nan")


def oriented_rectangle(points: Sequence[Point]) -> tuple[float, float, float]:
    """Minimum-area oriented rectangle: (long side, short side, angle [0,180))."""
    geom = polygon(points)
    if geom.is_empty:
        return float("nan"), float("nan"), float("nan")
    rect = shapely.minimum_rotated_rectangle(geom)
    coords = np.asarray(rect.exterior.coords)[:-1]
    edges = [coords[(i + 1) % 4] - coords[i] for i in range(4)]
    lengths = [float(np.linalg.norm(e)) for e in edges]
    order = sorted(range(4), key=lambda i: lengths[i], reverse=True)
    long_side, short_side = lengths[order[0]], lengths[order[1]]
    edge = edges[order[0]]
    angle = math.degrees(math.atan2(float(edge[1]), float(edge[0]))) % 180.0
    return long_side, short_side, angle


def inscribed_radius(points: Sequence[Point]) -> float:
    """Radius of a maximum inscribed circle (Shapely maximum_inscribed_circle)."""
    geom = polygon(points)
    if geom.is_empty:
        return float("nan")
    line = shapely.maximum_inscribed_circle(geom)
    return float(line.length) if line is not None and not line.is_empty else float("nan")


def circumscribed_radius(points: Sequence[Point]) -> float:
    """Radius of the minimum enclosing circle."""
    geom = polygon(points)
    if geom.is_empty:
        return float("nan")
    return float(shapely.minimum_bounding_radius(geom))


def riley_projection_sphericity(points: Sequence[Point]) -> float:
    """Riley (1941) projection sphericity sqrt(Di/Dc), with Di=2Ri, Dc=2Rc."""
    ri = inscribed_radius(points)
    rc = circumscribed_radius(points)
    if not (math.isfinite(ri) and math.isfinite(rc) and ri > 0 and rc > 0):
        return float("nan")
    return float(math.sqrt(ri / rc))


def circularity(area: float, perimeter: float) -> float:
    if area <= 0 or perimeter <= 0:
        return float("nan")
    return float(4.0 * math.pi * area / (perimeter * perimeter))


def _spline_outline(points: Sequence[Point], n: int | None = None) -> list[Point]:
    """Corner-preserving Chaikin subdivision of the traced outline.

    Traced polygons sample arcs with chords; a coarse sampling creates facet
    corners that are indistinguishable from real corners in a morphological
    opening.  Chaikin subdivision reconstructs the intended smooth arc and
    removes the dependence on the operator's click density.  Vertices with a
    turn greater than 60° are treated as real corners and are kept fixed.
    """
    pts = np.asarray(points, dtype=float)
    if len(pts) < 4:
        return [(float(x), float(y)) for x, y in pts]
    if np.allclose(pts[0], pts[-1]):
        pts = pts[:-1]
    count_pts = len(pts)
    corners: list[int] = []
    for i in range(count_pts):
        prev = pts[i] - pts[i - 1]
        nxt = pts[(i + 1) % count_pts] - pts[i]
        n1 = float(np.linalg.norm(prev))
        n2 = float(np.linalg.norm(nxt))
        if n1 <= 1e-9 or n2 <= 1e-9:
            continue
        cosang = float(np.clip(np.dot(prev, nxt) / (n1 * n2), -1.0, 1.0))
        if math.degrees(math.acos(cosang)) > 60.0:
            corners.append(i)

    def subdivide(segment: np.ndarray, iterations: int = 2) -> list[Point]:
        work = segment
        for _ in range(iterations):
            out = [work[0]]
            for j in range(len(work) - 1):
                p, q = work[j], work[j + 1]
                out.append(0.75 * p + 0.25 * q)
                out.append(0.25 * p + 0.75 * q)
            out.append(work[-1])
            work = np.asarray(out)
        return [(float(x), float(y)) for x, y in work]

    if not corners:
        closed = np.vstack([pts, pts[0]])
        return subdivide(closed)[:-1]
    ordered = sorted(set(corners))
    out: list[Point] = []
    for k, start in enumerate(ordered):
        end = ordered[(k + 1) % len(ordered)]
        if end <= start:
            end += count_pts
        segment = pts[[i % count_pts for i in range(start, end + 1)]]
        if len(segment) < 3:
            out.append((float(segment[0][0]), float(segment[0][1])))
            continue
        out.extend(subdivide(segment)[:-1])
    return out


def opening_roundness(
    points: Sequence[Point],
    *,
    loss_tolerance: float = 0.0005,
    iterations: int = 20,
    quad_segs: int = 24,
    spline_resample: bool = True,
) -> tuple[float, float, float]:
    """Wadell-style corner radius from a morphological opening.

    The largest opening radius that does not remove more than
    ``loss_tolerance`` of the polygon area is the effective corner radius r.
    The estimate is r / R, with R the maximum inscribed radius.  Unlike a
    curvature fit on a raster contour, this estimator is independent of the
    image pixel grid and of the number of vertices used to sample the same
    shape.  The returned tuple is (roundness, R_px, r_px).
    """
    outline = _spline_outline(points) if spline_resample else list(points)
    geom = polygon(outline)
    if geom.is_empty or geom.area <= 0:
        return float("nan"), float("nan"), float("nan")
    R = inscribed_radius(points)
    if not (math.isfinite(R) and R > 0):
        return float("nan"), float("nan"), float("nan")
    area0 = float(geom.area)
    if area0 <= 0:
        return float("nan"), R, float("nan")

    def loss(rho: float) -> float:
        opened = geom.buffer(-rho, quad_segs=quad_segs).buffer(rho, quad_segs=quad_segs)
        return (area0 - float(opened.area)) / area0

    lo, hi = 0.0, R
    for _ in range(max(8, int(iterations))):
        mid = 0.5 * (lo + hi)
        try:
            if loss(mid) <= loss_tolerance:
                lo = mid
            else:
                hi = mid
        except Exception:
            hi = mid
    return float(np.clip(lo / R, 0.0, 1.0)), float(R), float(lo)


def local_wadell_roundness(points: Sequence[Point]) -> tuple[float, float]:
    """Legacy local curvature estimate, reported only as a cross-check.

    Returns (roundness, inscribed_radius_px).  This estimator is kept for
    diagnostics; classification uses the scale-independent opening estimate.
    """
    from .block_metrics import wadell_roundness

    value = wadell_roundness(points)
    return float(value), inscribed_radius(points)


def shape_metrics(points: Sequence[Point]) -> dict[str, float]:
    """All exact 2D descriptors that do not require a third axis."""
    geom = polygon(points)
    if geom.is_empty:
        return {}
    area = float(geom.area)
    perimeter = float(geom.length)
    hull = shapely.convex_hull(geom)
    hull_area = float(hull.area)
    hull_perimeter = float(hull.length)
    L, orientation = max_feret(points)
    W = min_feret(points)
    rect_long, rect_short, rect_angle = oriented_rectangle(points)
    ri = inscribed_radius(points)
    rc = circumscribed_radius(points)
    return {
        "area_px": area,
        "perimeter_px": perimeter,
        "eq_diameter_px": 2.0 * math.sqrt(area / math.pi),
        "feret_max_px": L,
        "feret_min_px": W,
        "rect_long_px": rect_long,
        "rect_short_px": rect_short,
        "orientation_deg": orientation,
        "rect_orientation_deg": rect_angle,
        "inscribed_radius_px": ri,
        "circumscribed_radius_px": rc,
        "inscribed_diameter_px": 2.0 * ri,
        "circumscribed_diameter_px": 2.0 * rc,
        "riley_sphericity": math.sqrt(ri / rc) if ri > 0 and rc > 0 else float("nan"),
        "circularity": circularity(area, perimeter),
        "solidity": area / hull_area if hull_area > 0 else float("nan"),
        "convexity": hull_perimeter / perimeter if perimeter > 0 else float("nan"),
        "elongation": W / L if L > 0 else float("nan"),
        "shape_index": perimeter / (2.0 * math.sqrt(math.pi * area)) if area > 0 else float("nan"),
    }
