# SPDX-License-Identifier: GPL-3.0-or-later
"""Topology of overlapping block outlines.

An overlap in a single image is either a real vertical relation (one block
lies above another) or a tracing error.  It is never a physical area to be
counted twice.  The visible polygons are therefore the only ones used for
coverage, matrix and size statistics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

import shapely

from .geometry import polygon


@dataclass
class OverlapResolution:
    """Result of applying a stacking decision to one new block."""

    decision: str
    new_visible: list[tuple[float, float]]
    existing_visible: dict[int, list[tuple[float, float]]]
    new_occlusion_fraction: float
    new_perimeter_occlusion_fraction: float
    occluded_by: list[int]
    overlap_area: float


def _coordinates(geom) -> list[tuple[float, float]]:
    if geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [(float(x), float(y)) for x, y in geom.exterior.coords[:-1]]
    if geom.geom_type == "MultiPolygon":
        best = max(geom.geoms, key=lambda part: part.area)
        return [(float(x), float(y)) for x, y in best.exterior.coords[:-1]]
    return []


def _perimeter_occluded(outline, occluders: Iterable) -> float:
    """Fraction of the original outline covered by other blocks."""
    length = float(outline.length)
    if length <= 0:
        return 0.0
    covered = 0.0
    for other in occluders:
        try:
            covered += float(outline.boundary.intersection(other.buffer(0.5)).length)
        except Exception:
            continue
    return float(min(1.0, covered / length))


def resolve_overlap(
    new_outline: Sequence[tuple[float, float]],
    existing: Sequence[tuple[int, Sequence[tuple[float, float]]]],
    decision: str,
) -> OverlapResolution:
    """Resolve the intersection between one new block and existing outlines.

    ``decision`` is ``above``, ``below`` or ``error``.  For ``above`` the new
    block wins and the underlying visible parts lose the overlap; for
    ``below`` the new block is clipped.  ``error`` is treated as a tracing
    error and the existing topology prevails, but the case is recorded in the
    report rather than silently changing the data.
    """
    decision = decision.lower().strip()
    if decision not in {"above", "below", "error"}:
        raise ValueError("Decisione di sovrapposizione non valida: usare above, below o error.")
    new_geom = polygon(new_outline)
    if new_geom.is_empty:
        raise ValueError("Il nuovo poligono è vuoto.")
    existing_geoms = {int(label): polygon(points) for label, points in existing if len(points) >= 3}
    intersections = {
        label: new_geom.intersection(geom)
        for label, geom in existing_geoms.items()
        if new_geom.intersects(geom)
    }
    overlap_area = float(sum(g.area for g in intersections.values()))
    if overlap_area <= 0:
        return OverlapResolution(
            decision=decision,
            new_visible=list(new_outline),
            existing_visible={},
            new_occlusion_fraction=0.0,
            new_perimeter_occlusion_fraction=0.0,
            occluded_by=[],
            overlap_area=0.0,
        )
    labels = sorted(intersections)
    if decision == "above":
        new_visible_geom = new_geom
        existing_visible = {
            label: _coordinates(geom.difference(new_geom))
            for label, geom in existing_geoms.items()
            if geom.intersects(new_geom)
        }
        new_occlusion = 0.0
        new_perim_occ = 0.0
    else:
        # "below" and "error" both prevent double counting; in the error case
        # the existing outline is deliberately kept and flagged in the report.
        subtractor = shapely.unary_union([existing_geoms[label] for label in labels])
        new_visible_geom = new_geom.difference(subtractor)
        existing_visible = {}
        new_occlusion = 1.0 - float(new_visible_geom.area / new_geom.area) if new_geom.area > 0 else 0.0
        new_perim_occ = _perimeter_occluded(new_geom, [existing_geoms[label] for label in labels])
    return OverlapResolution(
        decision=decision,
        new_visible=_coordinates(new_visible_geom),
        existing_visible=existing_visible,
        new_occlusion_fraction=float(max(0.0, min(1.0, new_occlusion))),
        new_perimeter_occlusion_fraction=float(max(0.0, min(1.0, new_perim_occ))),
        occluded_by=labels,
        overlap_area=overlap_area,
    )


def overlap_pairs(blocks: Sequence) -> list[dict[str, float | int]]:
    """List unresolved visible overlaps between block outlines."""
    pairs: list[dict[str, float | int]] = []
    geoms = {}
    for block in blocks:
        points = block.visible_polygon or block.polygon
        if len(points) >= 3:
            geoms[int(block.label)] = polygon(points)
    labels = sorted(geoms)
    for i, a in enumerate(labels):
        for b in labels[i + 1 :]:
            if not geoms[a].intersects(geoms[b]):
                continue
            area = float(geoms[a].intersection(geoms[b]).area)
            if area <= 1e-9:
                continue
            pairs.append(
                {
                    "a": int(a),
                    "b": int(b),
                    "area_px2": area,
                    "fraction_of_smaller": area / max(1e-12, min(geoms[a].area, geoms[b].area)),
                }
            )
    return pairs


def unresolved_overlap_fraction(blocks: Sequence) -> float:
    """Overlap area as a fraction of the total visible block area."""
    total = sum(float(b.area_px) for b in blocks if math.isfinite(float(b.area_px)))
    if total <= 0:
        return 0.0
    # Pair areas may overlap in a triple intersection; this conservative
    # indicator is used for the CI threshold, not for the matrix.
    area = sum(float(p["area_px2"]) for p in overlap_pairs(blocks))
    return float(area / total)
