# SPDX-License-Identifier: GPL-3.0-or-later
"""Georeferenziazione opzionale.

FRAGMIND legge i riferimenti spaziali da:
- GeoTIFF (tag 33550 ModelPixelScale, 33922 ModelTiepoint, 34264 ModelTransformation,
  34735 GeoKeyDirectory) tramite ``tifffile``, dipendenza runtime del progetto;
- world file affiancati (``.jgw/.pgw/.tfw/.wld``) per JPG/PNG/TIFF;
- eventuale ``.prj`` (WKT) per il sistema di riferimento.

Se ``rasterio`` è installato viene usato come fonte aggiuntiva, ma non è
obbligatorio. Le esportazioni georeferenziate non riproiettano le coordinate:
riportano X/Y nel CRS originale, esplicitandolo nei metadati.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Optional

import numpy as np

_WORLD_SUFFIXES = {
    ".jpg": (".jgw", ".jpgw"),
    ".jpeg": (".jgw", ".jpegw"),
    ".png": (".pgw", ".pngw"),
    ".tif": (".tfw", ".tifw"),
    ".tiff": (".tfw", ".tiffw"),
}


def _read_tifffile(path: Path) -> Optional[dict[str, Any]]:
    try:
        import tifffile
    except Exception:
        return None
    try:
        with tifffile.TiffFile(str(path)) as tif:
            if not tif.pages:
                return None
            tags = tif.pages[0].tags
            transform = None
            scale = None
            tiepoint = None
            for code in (33550, 33922, 34264):
                tag = tags.get(code)
                if tag is None:
                    continue
                value = tag.value
                if code == 33550:
                    scale = tuple(float(v) for v in value)
                elif code == 33922:
                    tiepoint = tuple(float(v) for v in value)
                elif code == 34264:
                    matrix = np.array(value, dtype=float).reshape(4, 4)
                    transform = [float(matrix[0, 0]), float(matrix[0, 1]), float(matrix[0, 3]),
                                 float(matrix[1, 0]), float(matrix[1, 1]), float(matrix[1, 3])]
            if transform is None and scale is not None and tiepoint is not None and len(tiepoint) >= 6:
                sx, sy = scale[0], scale[1]
                i, j, _k, x, y, _z = tiepoint[:6]
                x0 = x - i * sx
                y0 = y + j * sy
                transform = [sx, 0.0, x0, 0.0, -sy, y0]
            if transform is None:
                return None
            epsg = None
            try:
                geo = tags.get(34735)
                if geo is not None:
                    shorts = [int(v) for v in geo.value]
                    if len(shorts) >= 4:
                        count = shorts[3]
                        for idx in range(count):
                            off = 4 + idx * 4
                            if off + 3 >= len(shorts):
                                break
                            key_id, location, _n, value_off = shorts[off : off + 4]
                            if location == 0 and key_id in (3072, 2048):
                                epsg = value_off
                                break
            except Exception:
                epsg = None
            return {
                "transform": [float(v) for v in transform],
                "crs_epsg": int(epsg) if epsg else None,
                "source": "geotiff",
            }
    except Exception:
        return None


def _read_world_file(path: Path) -> Optional[dict[str, Any]]:
    candidates = list(_WORLD_SUFFIXES.get(path.suffix.lower(), ())) + [".wld"]
    for suffix in candidates:
        wf = path.with_suffix(suffix)
        if not wf.exists():
            continue
        try:
            values = [float(line.strip()) for line in wf.read_text(encoding="utf-8", errors="ignore").splitlines() if line.strip()]
        except (OSError, ValueError):
            continue
        if len(values) < 6:
            continue
        a, d, b, e, c, f = values[:6]
        georef: dict[str, Any] = {
            "transform": [a, b, c, d, e, f],
            "source": "worldfile",
            "crs_epsg": None,
        }
        prj = path.with_suffix(".prj")
        if prj.exists():
            try:
                georef["crs_wkt"] = prj.read_text(encoding="utf-8", errors="ignore").strip()
            except OSError:
                pass
        return georef
    return None


def _read_rasterio(path: Path) -> Optional[dict[str, Any]]:
    try:
        import rasterio
    except Exception:
        return None
    try:
        with rasterio.open(str(path)) as src:
            if src.transform.is_identity:
                return None
            t = src.transform
            epsg = None
            if src.crs:
                epsg = src.crs.to_epsg()
            return {
                "transform": [float(t.a), float(t.b), float(t.c), float(t.d), float(t.e), float(t.f)],
                "crs_epsg": int(epsg) if epsg else None,
                "crs_wkt": src.crs.to_wkt() if src.crs else None,
                "source": "rasterio",
            }
    except Exception:
        return None


def read_georef(path: str | Path) -> Optional[dict[str, Any]]:
    """Legge i riferimenti spaziali se disponibili; None se assenti."""
    path = Path(path)
    if path.suffix.lower() in (".tif", ".tiff"):
        result = _read_tifffile(path)
        if result:
            return result
    result = _read_world_file(path)
    if result:
        return result
    if path.suffix.lower() in (".tif", ".tiff"):
        result = _read_rasterio(path)
        if result:
            return result
    return None


def pixel_to_world(x: float, y: float, transform: list[float]) -> tuple[float, float]:
    """Applica una trasformazione affine 6 coefficienti (convenzione world file)."""
    a, b, c, d, e, f = transform
    return (a * float(x) + b * float(y) + c, d * float(x) + e * float(y) + f)


def georef_summary(georef: Optional[dict[str, Any]]) -> str:
    if not georef:
        return "Nessuna georeferenziazione disponibile."
    epsg = georef.get("crs_epsg")
    source = georef.get("source", "sconosciuta")
    crs = f"EPSG:{epsg}" if epsg else ("CRS da file .prj" if georef.get("crs_wkt") else "CRS non dichiarato")
    transform = georef.get("transform") or []
    if len(transform) >= 6:
        res_x = math.hypot(transform[0], transform[3])
        res_y = math.hypot(transform[1], transform[4])
        return f"Georef. {crs} (origine {source}); risoluzione {res_x:.6g} x {res_y:.6g} unità/pixel."
    return f"Georef. {crs} (origine {source})."


def export_geojson(
    path: str | Path,
    blocks: list[Any],
    georef: dict[str, Any],
    unit: str = "mm",
    calibration=None,
    image_id: str = "",
) -> Path:
    """Esporta i centroidi dei blocchi come GeoJSON nel CRS originale.

    Non viene eseguita alcuna riproiezione: le coordinate sono quelle del file
    di origine. Il file contiene una nota esplicita e i metadati CRS.
    """
    transform = georef.get("transform")
    if not transform or len(transform) < 6:
        raise ValueError("Trasformazione georeferenziata assente.")
    features = []
    for b in blocks:
        x, y = pixel_to_world(b.centroid_x, b.centroid_y, transform)
        props: dict[str, Any] = {
            "label": int(b.label),
            "area_px2": float(b.area_px),
            "eq_diameter_px": float(b.eq_diameter_px),
            "elongation": float(b.elongation),
            "circularity": float(b.circularity),
            "solidity": float(b.solidity),
            "orientation_deg": float(b.orientation_deg),
            "image_id": image_id,
            "crs_note": "Coordinate nel CRS originale, nessuna riproiezione.",
        }
        if calibration is not None and calibration.valid:
            props[f"area_{unit}2"] = float(calibration.area_in(b.area_px, unit))
            props[f"eq_diameter_{unit}"] = float(calibration.length_in(b.eq_diameter_px, unit))
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [float(x), float(y)]},
                "properties": props,
            }
        )
    epsg = georef.get("crs_epsg")
    crs_member = {"type": "name", "properties": {"name": f"EPSG:{epsg}" if epsg else "CRS originale non dichiarato"}}
    doc = {
        "type": "FeatureCollection",
        "name": "FRAGMIND block centroids",
        "crs": crs_member,
        "features": features,
        "properties": {
            "warning": "GeoJSON con coordinate nel CRS originale (possibilmente proiettato); non riproiettato a WGS84.",
            "source": georef.get("source"),
            "crs_wkt": georef.get("crs_wkt"),
            "software": "FRAGMIND 1.0.0",
        },
    }
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def export_georeferenced_csv(
    path: str | Path,
    blocks: list[Any],
    georef: dict[str, Any],
    unit: str = "mm",
    calibration=None,
) -> Path:
    """CSV dei blocchi con coordinate X/Y nel CRS originale."""
    import pandas as pd

    transform = georef.get("transform")
    if not transform or len(transform) < 6:
        raise ValueError("Trasformazione georeferenziata assente.")
    rows = []
    for b in blocks:
        x, y = pixel_to_world(b.centroid_x, b.centroid_y, transform)
        row = {
            "label": int(b.label),
            "X_world": float(x),
            "Y_world": float(y),
            "area_px2": float(b.area_px),
            "eq_diameter_px": float(b.eq_diameter_px),
            "elongation": float(b.elongation),
            "circularity": float(b.circularity),
            "solidity": float(b.solidity),
        }
        if calibration is not None and calibration.valid:
            row[f"eq_diameter_{unit}"] = calibration.length_in(b.eq_diameter_px, unit)
            row[f"area_{unit}2"] = calibration.area_in(b.area_px, unit)
        rows.append(row)
    df = pd.DataFrame(rows)
    df.attrs["crs"] = f"EPSG:{georef.get('crs_epsg')}" if georef.get("crs_epsg") else "CRS non dichiarato"
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, encoding="utf-8-sig")
    return out
