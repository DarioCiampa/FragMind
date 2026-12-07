# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelli dati condivisi dal nucleo e dall'interfaccia.

Tutte le misure geometriche sono conservate in pixel dell'immagine originale.
La conversione metrica avviene solo in fase di visualizzazione/esportazione,
in modo da mantenere i dati grezzi riproducibili e indipendenti dalla scala.

I blocchi sono descritti dal poligono tracciato manualmente: è il dato primo,
mentre le misure sono derivate e ricalcolabili in qualsiasi momento.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Optional

UNIT_TO_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0}
VALID_UNITS = tuple(UNIT_TO_MM)


def utc_now_iso() -> str:
    """Timestamp ISO-8601 in UTC (senza microsecondi)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class Calibration:
    """Calibrazione lineare dell'immagine.

    ``px_per_mm`` è il fattore di conversione misurato dall'utente su due punti.
    La calibrazione è valida solo se positiva e finita.
    """

    px_per_mm: float
    input_unit: str = "cm"
    real_distance: float = 0.0
    p1: Optional[tuple[float, float]] = None
    p2: Optional[tuple[float, float]] = None
    px_per_mm_y: Optional[float] = None
    p3: Optional[tuple[float, float]] = None
    p4: Optional[tuple[float, float]] = None
    real_distance_y: float = 0.0
    distance_uncertainty: float = 0.0
    click_uncertainty_px: float = 1.0
    created_at: str = field(default_factory=utc_now_iso)

    def __post_init__(self) -> None:
        self.px_per_mm = float(self.px_per_mm)
        if self.input_unit not in VALID_UNITS:
            self.input_unit = "cm"

    @property
    def valid(self) -> bool:
        return math.isfinite(self.px_per_mm) and self.px_per_mm > 0

    @property
    def mm_per_px(self) -> float:
        return 1.0 / self.px_per_mm if self.valid else float("nan")

    @property
    def gsd_cm_px(self) -> float:
        """Ground sample distance in cm/pixel (the cover-page resolution)."""
        return self.mm_per_px / 10.0 if self.valid else float("nan")

    @property
    def anisotropy_ratio(self) -> float:
        """Relative difference between the two orthogonal scales."""
        if not self.valid or self.px_per_mm_y is None:
            return 0.0
        try:
            return abs(float(self.px_per_mm_y) / self.px_per_mm - 1.0)
        except (TypeError, ValueError, ZeroDivisionError):
            return 0.0

    @property
    def input_mm_per_unit(self) -> float:
        return UNIT_TO_MM.get(self.input_unit, 1.0)

    def length_in(self, px: float, unit: str = "mm") -> float:
        """Lunghezza in pixel -> unità richiesta (NaN se non calibrata)."""
        if not self.valid:
            return float("nan")
        return float(px) / self.px_per_mm / UNIT_TO_MM.get(unit, 1.0)

    def area_in(self, px2: float, unit: str = "mm") -> float:
        """Area in pixel^2 -> unità^2 richiesta (NaN se non calibrata)."""
        if not self.valid:
            return float("nan")
        scale = self.px_per_mm * UNIT_TO_MM.get(unit, 1.0)
        return float(px2) / (scale * scale)

    def spacing_in(self, unit: str = "mm") -> float:
        """Dimensione lineare di un pixel nell'unità richiesta."""
        return self.length_in(1.0, unit)

    def describe(self) -> str:
        if not self.valid:
            return "Immagine non calibrata (misure in pixel)"
        text = (
            f"{self.px_per_mm:.6g} px/mm · GSD {self.gsd_cm_px:.4g} cm/px "
            f"(riferimento {self.real_distance:g} {self.input_unit})"
        )
        if self.px_per_mm_y is not None:
            text += f"; asse ortogonale {self.px_per_mm_y:.6g} px/mm; anisotropia {100 * self.anisotropy_ratio:.2f}%"
        return text

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        if isinstance(d.get("p1"), list):
            d["p1"] = tuple(d["p1"])
        if isinstance(d.get("p2"), list):
            d["p2"] = tuple(d["p2"])
        return d

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> Optional["Calibration"]:
        if not data:
            return None
        try:
            cal = cls(
                px_per_mm=float(data["px_per_mm"]),
                input_unit=str(data.get("input_unit", "cm")),
                real_distance=float(data.get("real_distance", 0.0)),
                p1=tuple(data["p1"]) if data.get("p1") else None,
                p2=tuple(data["p2"]) if data.get("p2") else None,
                px_per_mm_y=float(data["px_per_mm_y"]) if data.get("px_per_mm_y") is not None else None,
                p3=tuple(data["p3"]) if data.get("p3") else None,
                p4=tuple(data["p4"]) if data.get("p4") else None,
                real_distance_y=float(data.get("real_distance_y", 0.0)),
                distance_uncertainty=float(data.get("distance_uncertainty", 0.0)),
                click_uncertainty_px=float(data.get("click_uncertainty_px", 1.0)),
                created_at=str(data.get("created_at", utc_now_iso())),
            )
        except (KeyError, TypeError, ValueError):
            return None
        return cal if cal.valid else None


@dataclass
class Roi:
    """Poligono di interesse disegnato dall'utente, in pixel dell'immagine originale.

    La ROI non ritaglia i pixel: definisce l'area entro cui vengono contate le
    statistiche. Un blocco è incluso quando il suo centroide cade nel poligono.
    """

    points: list[tuple[float, float]]

    def __post_init__(self) -> None:
        self.points = [(float(x), float(y)) for x, y in (self.points or [])]

    @property
    def valid(self) -> bool:
        return len(self.points) >= 3

    @property
    def area_px(self) -> float:
        """Area del poligono (formula di Gauss), in pixel²."""
        if not self.valid:
            return 0.0
        pts = self.points
        total = 0.0
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            total += x1 * y2 - x2 * y1
        return abs(total) / 2.0

    def bbox(self, margin: float = 0.0) -> tuple[int, int, int, int]:
        """Bounding box in pixel (x0, y0, x1, y1) esclusivo, espanso di ``margin``."""
        if not self.points:
            return (0, 0, 0, 0)
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        m = max(0.0, float(margin))
        return (
            int(math.floor(min(xs) - m)),
            int(math.floor(min(ys) - m)),
            int(math.ceil(max(xs) + m)) + 1,
            int(math.ceil(max(ys) + m)) + 1,
        )

    def contains(self, x: float, y: float) -> bool:
        """True se il punto (x, y) cade dentro il poligono (ray casting)."""
        if not self.valid:
            return True
        pts = self.points
        inside = False
        j = len(pts) - 1
        for i in range(len(pts)):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if (yi > y) != (yj > y):
                x_cross = (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi
                if x < x_cross:
                    inside = not inside
            j = i
        return inside

    def to_dict(self) -> dict[str, Any]:
        return {"points": [[float(x), float(y)] for x, y in self.points]}

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> Optional["Roi"]:
        if not data:
            return None
        pts = data.get("points") if isinstance(data, dict) else data
        if not pts:
            return None
        try:
            roi = cls([(float(p[0]), float(p[1])) for p in pts])
        except (TypeError, ValueError, IndexError):
            return None
        return roi if roi.valid else None


@dataclass
class Block:
    """Blocco tracciato manualmente e misurato in 2D (unità native: pixel).

    Campi geometrici principali:
    - ``area_px``, ``perimeter_px``: poligono chiuso tracciato dall'operatore;
    - ``major_px`` (L): diametro massimo di Feret;
    - ``mid_px`` (W): diametro minimo di Feret;
    - ``minor_px``: campo legacy; resta NaN senza ``c_external_px``;
    - ``inscribed_diameter_px`` / ``circumscribed_diameter_px``: Di e Dc per
      la sfericità di proiezione di Riley;
    - ``roundness``: stima di Wadell con apertura morfologica, classificata
      con Powers (1953); ``roundness_radius_px`` è il raggio inscritto usato
      per l'affidabilità e ``roundness_reliable`` dichiara se è classificabile;
    - ``sphericity``: sfericità di Krumbein solo se è disponibile una misura
      esterna del terzo asse (``c_external_px``);
    - ``visible_polygon``: parte visibile dopo la risoluzione delle occlusioni;
    - ``polygon``: contorno originale tracciato dall'operatore.

    Una singola proiezione non contiene il terzo asse: senza una misura
    esterna, ``c`` e la sfericità di Krumbein non vengono calcolati.
    """

    label: int
    area_px: float
    perimeter_px: float
    eq_diameter_px: float
    major_px: float
    minor_px: float
    orientation_deg: float
    solidity: float
    convexity: float
    circularity: float
    elongation: float
    shape_index: float
    centroid_x: float
    centroid_y: float
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)
    mid_px: float = float("nan")
    roundness: float = float("nan")
    roundness_class: str = ""
    sphericity: float = float("nan")
    sphericity_class: str = ""
    polygon: list[tuple[float, float]] = field(default_factory=list)
    label_x: float = float("nan")
    label_y: float = float("nan")
    feret_max_px: float = float("nan")
    feret_min_px: float = float("nan")
    inscribed_diameter_px: float = float("nan")
    circumscribed_diameter_px: float = float("nan")
    riley_sphericity: float = float("nan")
    roundness_radius_px: float = float("nan")
    roundness_reliable: bool = False
    roundness_method: str = ""
    roundness_opening: float = float("nan")
    roundness_local: float = float("nan")
    roundness_flag: str = ""
    c_external_px: float = float("nan")
    c_external_source: str = ""
    visible_polygon: list[tuple[float, float]] = field(default_factory=list)
    outline_polygon: list[tuple[float, float]] = field(default_factory=list)
    occlusion_fraction: float = 0.0
    perimeter_occluded_fraction: float = 0.0
    occluded_by: list[int] = field(default_factory=list)
    overlap_decision: str = ""
    inferred_polygon: list[tuple[float, float]] = field(default_factory=list)
    z_level: int = 0
    confidence: str = ""

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["bbox"] = list(self.bbox)
        for key in ("polygon", "visible_polygon", "outline_polygon", "inferred_polygon"):
            data[key] = [[float(x), float(y)] for x, y in getattr(self, key)]
        data["occluded_by"] = [int(v) for v in self.occluded_by]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Block":
        bbox = data.get("bbox") or (0, 0, 0, 0)

        def points(key: str) -> list[tuple[float, float]]:
            raw = data.get(key) or []
            try:
                return [(float(p[0]), float(p[1])) for p in raw]
            except (TypeError, ValueError, IndexError):
                return []

        polygon = points("polygon")
        return cls(
            label=int(data["label"]),
            area_px=float(data.get("area_px", 0.0)),
            perimeter_px=float(data.get("perimeter_px", 0.0)),
            eq_diameter_px=float(data.get("eq_diameter_px", 0.0)),
            major_px=float(data.get("major_px", float("nan"))),
            minor_px=float(data.get("minor_px", float("nan"))),
            orientation_deg=float(data.get("orientation_deg", float("nan"))),
            solidity=float(data.get("solidity", float("nan"))),
            convexity=float(data.get("convexity", float("nan"))),
            circularity=float(data.get("circularity", float("nan"))),
            elongation=float(data.get("elongation", float("nan"))),
            shape_index=float(data.get("shape_index", float("nan"))),
            centroid_x=float(data.get("centroid_x", 0.0)),
            centroid_y=float(data.get("centroid_y", 0.0)),
            bbox=tuple(int(v) for v in bbox),
            mid_px=float(data.get("mid_px", float("nan"))),
            roundness=float(data.get("roundness", float("nan"))),
            roundness_class=str(data.get("roundness_class", "")),
            sphericity=float(data.get("sphericity", float("nan"))),
            sphericity_class=str(data.get("sphericity_class", "")),
            polygon=polygon,
            label_x=float(data.get("label_x", float("nan"))),
            label_y=float(data.get("label_y", float("nan"))),
            feret_max_px=float(data.get("feret_max_px", data.get("major_px", float("nan")))),
            feret_min_px=float(data.get("feret_min_px", data.get("mid_px", float("nan")))),
            inscribed_diameter_px=float(data.get("inscribed_diameter_px", float("nan"))),
            circumscribed_diameter_px=float(data.get("circumscribed_diameter_px", float("nan"))),
            riley_sphericity=float(data.get("riley_sphericity", float("nan"))),
            roundness_radius_px=float(data.get("roundness_radius_px", float("nan"))),
            roundness_reliable=bool(data.get("roundness_reliable", False)),
            roundness_method=str(data.get("roundness_method", "")),
            roundness_opening=float(data.get("roundness_opening", float("nan"))),
            roundness_local=float(data.get("roundness_local", float("nan"))),
            roundness_flag=str(data.get("roundness_flag", "")),
            c_external_px=float(data.get("c_external_px", float("nan"))),
            c_external_source=str(data.get("c_external_source", "")),
            visible_polygon=points("visible_polygon"),
            outline_polygon=points("outline_polygon"),
            occlusion_fraction=float(data.get("occlusion_fraction", 0.0)),
            perimeter_occluded_fraction=float(data.get("perimeter_occluded_fraction", 0.0)),
            occluded_by=[int(v) for v in (data.get("occluded_by") or [])],
            overlap_decision=str(data.get("overlap_decision", "")),
            inferred_polygon=points("inferred_polygon"),
            z_level=int(data.get("z_level", 0) or 0),
            confidence=str(data.get("confidence", "")),
        )


@dataclass
class SegmentationParams:
    """Parametri storici del vecchio motore automatico.

    Sono conservati solo per poter riaprire i progetti creati con le versioni
    1.x: la versione 2.0 non esegue alcuna segmentazione automatica e non usa
    questi valori nelle misure.
    """

    mode: str = "manual"
    blur: int = 3
    sensitivity: int = 60
    min_area_pct: float = 0.0
    min_area_px: float = 0.0
    peak_distance_px: int = 18
    invert: bool = False
    remove_border: bool = False
    use_clahe: bool = True
    close_edges: int = 3
    max_process_pixels: int = 16_000_000
    max_area_pct: float = 8.0
    exclude_vegetation: bool = True
    exclude_snow: bool = True
    exclude_sky: bool = True
    blob_min_sigma: float = 5.0
    blob_max_sigma: float = 20.0
    min_boundary_edge: float = 0.33

    def normalized(self) -> "SegmentationParams":
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> "SegmentationParams":
        if not data:
            return cls()
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        clean = {k: v for k, v in data.items() if k in known}
        try:
            return cls(**clean)
        except (TypeError, ValueError):
            return cls()


@dataclass
class ImageRecord:
    """Metadati di un'immagine conservata nel progetto."""

    id: str
    name: str
    original_name: str
    stored_rel: str
    width: int
    height: int
    channels: int
    bit_depth: int
    sha256: str = ""
    imported_at: str = field(default_factory=utc_now_iso)
    modified_at: str = field(default_factory=utc_now_iso)
    notes: str = ""
    calibration: Optional[Calibration] = None
    seg_params: SegmentationParams = field(default_factory=SegmentationParams)
    mask_rel: Optional[str] = None
    georef: Optional[dict[str, Any]] = None
    roi: Optional[Roi] = None
    view_settings: dict[str, Any] = field(default_factory=dict)

    @property
    def calibrated(self) -> bool:
        return self.calibration is not None and self.calibration.valid


def filter_blocks_in_roi(blocks: list[Block], roi: Optional[Roi]) -> list[Block]:
    """Blocchi con centroide dentro la ROI (tutti se la ROI non è valida)."""
    if roi is None or not roi.valid:
        return list(blocks)
    return [b for b in blocks if roi.contains(b.centroid_x, b.centroid_y)]
