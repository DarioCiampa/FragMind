# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestione dei progetti FRAGMIND su SQLite.

Un progetto è una cartella ``*.fragmind`` con questa struttura:

    project.sqlite      metadati, poligoni, misure, calibrazioni, cronologia
    images/             copia immutabile degli originali importati
    masks/              mappe di etichette PNG (compatibilità con le versioni 1.x)
    reports/            report PDF generati
    exports/            esportazioni CSV/Excel/GeoJSON
    LEGGIMI.txt         descrizione della struttura

Gli originali non vengono mai sovrascritti: l'hash SHA-256 permette di
verificare l'integrità e di risalire al file di partenza.

Dalla versione 2.0 il dato primo di ogni blocco è il poligono tracciato a mano
(``polygon_json``); le misure sono derivate e ricalcolabili. Le maschere PNG
restano leggibili per i progetti creati con le versioni precedenti.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Optional

from .imageio import image_hash, image_info, load_image, load_label_map, save_label_map
from .models import Block, Calibration, ImageRecord, Roi, SegmentationParams, utc_now_iso
from .privacy import basename, scrub_paths

SCHEMA_VERSION = 4
PROJECT_SUFFIX = ".fragmind"


class ProjectError(Exception):
    """Errore controllato relativo a un progetto."""


def _safe_filename(name: str, max_len: int = 60) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
    return (stem or "immagine")[:max_len]


def _num_or_none(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


class Project:
    """Progetto FRAGMIND aperto (connessione SQLite dedicata al thread chiamante)."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.db_path = self.root / "project.sqlite"
        if not self.db_path.exists():
            raise ProjectError(f"Progetto FRAGMIND non valido: manca {self.db_path.name}.")
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._ensure_schema()
        self._closed = False

    # ------------------------------------------------------------------ schema
    def _ensure_schema(self) -> None:
        """Migra i progetti creati con versioni precedenti.

        Le colonne nuove sono tutte nullable, così l'ALTER TABLE non richiede
        una ricostruzione della tabella e i dati 1.x restano leggibili.
        """
        try:
            image_columns = {row["name"] for row in self.conn.execute("PRAGMA table_info(images)").fetchall()}
        except sqlite3.Error:
            return
        with self.conn:
            if "roi_json" not in image_columns:
                self.conn.execute("ALTER TABLE images ADD COLUMN roi_json TEXT")
            if "view_json" not in image_columns:
                self.conn.execute("ALTER TABLE images ADD COLUMN view_json TEXT")

        try:
            block_columns = {row["name"] for row in self.conn.execute("PRAGMA table_info(blocks)").fetchall()}
        except sqlite3.Error:
            return
        additions = {
            "mid_px": "REAL",
            "roundness": "REAL",
            "roundness_class": "TEXT",
            "sphericity": "REAL",
            "sphericity_class": "TEXT",
            "polygon_json": "TEXT",
            "label_x": "REAL",
            "label_y": "REAL",
            "feret_max_px": "REAL",
            "feret_min_px": "REAL",
            "inscribed_diameter_px": "REAL",
            "circumscribed_diameter_px": "REAL",
            "riley_sphericity": "REAL",
            "roundness_radius_px": "REAL",
            "roundness_reliable": "INTEGER",
            "roundness_method": "TEXT",
            "roundness_opening": "REAL",
            "roundness_local": "REAL",
            "roundness_flag": "TEXT",
            "c_external_px": "REAL",
            "c_external_source": "TEXT",
            "visible_polygon_json": "TEXT",
            "outline_polygon_json": "TEXT",
            "occlusion_fraction": "REAL",
            "perimeter_occluded_fraction": "REAL",
            "occluded_by_json": "TEXT",
            "overlap_decision": "TEXT",
            "inferred_polygon_json": "TEXT",
            "z_level": "INTEGER",
            "confidence": "TEXT",
        }
        with self.conn:
            for name, sql_type in additions.items():
                if name not in block_columns:
                    self.conn.execute(f"ALTER TABLE blocks ADD COLUMN {name} {sql_type}")
            self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        self._scrub_personal_paths()

    def _scrub_personal_paths(self) -> None:
        """Rimuove i percorsi assoluti già salvati da versioni precedenti.

        L'operazione è idempotente: ``images.original_name`` e i dettagli degli
        eventi conservano solo il nome del file.  Non tocca poligoni, misure,
        note o altri dati del progetto.
        """
        try:
            image_rows = self.conn.execute("SELECT id, name, original_name FROM images").fetchall()
        except sqlite3.Error:
            image_rows = []
        try:
            event_rows = self.conn.execute("SELECT event_id, details_json FROM events").fetchall()
        except sqlite3.Error:
            event_rows = []
        with self.conn:
            for row in image_rows:
                clean_name = basename(row["name"])
                clean_original = basename(row["original_name"])
                if clean_name != row["name"] or clean_original != row["original_name"]:
                    self.conn.execute(
                        "UPDATE images SET name = ?, original_name = ? WHERE id = ?",
                        (clean_name, clean_original, row["id"]),
                    )
            for row in event_rows:
                raw = row["details_json"]
                if not raw:
                    continue
                try:
                    details = json.loads(raw)
                except (TypeError, ValueError, json.JSONDecodeError):
                    details = raw
                clean = scrub_paths(details)
                encoded = json.dumps(clean, ensure_ascii=False) if isinstance(clean, (dict, list)) else str(clean)
                if encoded != raw:
                    self.conn.execute(
                        "UPDATE events SET details_json = ? WHERE event_id = ?",
                        (encoded, row["event_id"]),
                    )

    @staticmethod
    def create(root: str | Path, name: str, notes: str = "") -> "Project":
        root = Path(root).resolve()
        if root.suffix.lower() != PROJECT_SUFFIX:
            root = root.with_name(root.name + PROJECT_SUFFIX)
        if root.exists() and any(root.iterdir()):
            raise ProjectError(f"La cartella di progetto esiste già e non è vuota: {root}")
        root.mkdir(parents=True, exist_ok=True)
        (root / "images").mkdir(exist_ok=True)
        (root / "masks").mkdir(exist_ok=True)
        (root / "reports").mkdir(exist_ok=True)
        (root / "exports").mkdir(exist_ok=True)
        db = root / "project.sqlite"
        conn = sqlite3.connect(str(db))
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS images (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    original_name TEXT NOT NULL,
                    stored_rel TEXT NOT NULL,
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    channels INTEGER NOT NULL,
                    bit_depth INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    imported_at TEXT NOT NULL,
                    modified_at TEXT NOT NULL,
                    notes TEXT DEFAULT '',
                    calibration_json TEXT,
                    seg_params_json TEXT,
                    georef_json TEXT,
                    mask_rel TEXT,
                    roi_json TEXT,
                    view_json TEXT
                );
                CREATE TABLE IF NOT EXISTS blocks (
                    image_id TEXT NOT NULL,
                    label INTEGER NOT NULL,
                    area_px REAL NOT NULL,
                    perimeter_px REAL NOT NULL,
                    eq_diameter_px REAL NOT NULL,
                    major_px REAL NOT NULL,
                    minor_px REAL NOT NULL,
                    orientation_deg REAL NOT NULL,
                    solidity REAL NOT NULL,
                    convexity REAL NOT NULL,
                    circularity REAL NOT NULL,
                    elongation REAL NOT NULL,
                    shape_index REAL NOT NULL,
                    centroid_x REAL NOT NULL,
                    centroid_y REAL NOT NULL,
                    bbox_minr INTEGER,
                    bbox_minc INTEGER,
                    bbox_maxr INTEGER,
                    bbox_maxc INTEGER,
                    mid_px REAL,
                    roundness REAL,
                    roundness_class TEXT,
                    sphericity REAL,
                    sphericity_class TEXT,
                    polygon_json TEXT,
                    label_x REAL,
                    label_y REAL,
                    feret_max_px REAL,
                    feret_min_px REAL,
                    inscribed_diameter_px REAL,
                    circumscribed_diameter_px REAL,
                    riley_sphericity REAL,
                    roundness_radius_px REAL,
                    roundness_reliable INTEGER,
                    roundness_method TEXT,
                    roundness_opening REAL,
                    roundness_local REAL,
                    roundness_flag TEXT,
                    c_external_px REAL,
                    c_external_source TEXT,
                    visible_polygon_json TEXT,
                    outline_polygon_json TEXT,
                    occlusion_fraction REAL,
                    perimeter_occluded_fraction REAL,
                    occluded_by_json TEXT,
                    overlap_decision TEXT,
                    inferred_polygon_json TEXT,
                    z_level INTEGER,
                    confidence TEXT,
                    PRIMARY KEY (image_id, label),
                    FOREIGN KEY (image_id) REFERENCES images(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    image_id TEXT,
                    timestamp TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details_json TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_blocks_image ON blocks(image_id);
                CREATE INDEX IF NOT EXISTS idx_events_image ON events(image_id);
                """
            )
            meta = {
                "name": name.strip() or "Progetto senza nome",
                "schema_version": str(SCHEMA_VERSION),
                "app_version": "2.1.0",
                "created_at": utc_now_iso(),
                "notes": notes,
                "display_unit": "cm",
            }
            conn.executemany("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", list(meta.items()))
            conn.commit()
        finally:
            conn.close()
        (root / "LEGGIMI.txt").write_text(
            "FRAGMIND - Progetto di mappatura manuale dei blocchi\n"
            "====================================================\n\n"
            "project.sqlite : database del progetto (metadati, poligoni, misure, calibrazioni, cronologia)\n"
            "images/        : copie immutabili delle immagini originali importate\n"
            "masks/         : mappe di etichette PNG (solo compatibilità con le versioni 1.x)\n"
            "reports/       : report PDF generati\n"
            "exports/       : esportazioni CSV, Excel, GeoJSON\n\n"
            "Il dato primo di ogni blocco è il poligono tracciato manualmente.\n"
            "Non modificare o spostare i file interni: il progetto perderebbe i riferimenti.\n"
            "FRAGMIND 2.1.0\n",
            encoding="utf-8",
        )
        return Project(root)

    @staticmethod
    def open(path: str | Path) -> "Project":
        path = Path(path)
        if path.is_file() and path.name == "project.sqlite":
            path = path.parent
        return Project(path)

    @staticmethod
    def is_project(path: str | Path) -> bool:
        p = Path(path)
        return (p / "project.sqlite").exists()

    # -------------------------------------------------------------------- meta
    def set_meta(self, key: str, value: Any) -> None:
        if isinstance(value, (dict, list, tuple)):
            value = json.dumps(value, ensure_ascii=False)
        elif not isinstance(value, str):
            value = str(value)
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (str(key), value))

    def get_meta(self, key: str, default: Any = None) -> Any:
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (str(key),)).fetchone()
        return row["value"] if row is not None else default

    @property
    def name(self) -> str:
        return str(self.get_meta("name", self.root.name))

    def set_display_unit(self, unit: str) -> None:
        if unit in ("mm", "cm", "m"):
            self.set_meta("display_unit", unit)

    def display_unit(self) -> str:
        unit = str(self.get_meta("display_unit", "cm"))
        return unit if unit in ("mm", "cm", "m") else "cm"

    def notes(self) -> str:
        return str(self.get_meta("notes", ""))

    def set_notes(self, notes: str) -> None:
        self.set_meta("notes", notes)

    # ------------------------------------------------------------------ images
    def list_images(self) -> list[ImageRecord]:
        rows = self.conn.execute("SELECT * FROM images ORDER BY imported_at, name").fetchall()
        return [self._image_from_row(row) for row in rows]

    def get_image(self, image_id: str) -> Optional[ImageRecord]:
        row = self.conn.execute("SELECT * FROM images WHERE id = ?", (image_id,)).fetchone()
        return self._image_from_row(row) if row is not None else None

    def _image_from_row(self, row: sqlite3.Row) -> ImageRecord:
        calib = Calibration.from_dict(json.loads(row["calibration_json"])) if row["calibration_json"] else None
        params = SegmentationParams.from_dict(json.loads(row["seg_params_json"])) if row["seg_params_json"] else SegmentationParams()
        georef = json.loads(row["georef_json"]) if row["georef_json"] else None
        roi_data = json.loads(row["roi_json"]) if row["roi_json"] else None
        roi = Roi.from_dict(roi_data)
        keys = set(row.keys())
        view = json.loads(row["view_json"]) if "view_json" in keys and row["view_json"] else {}
        return ImageRecord(
            id=row["id"],
            name=basename(row["name"]),
            original_name=basename(row["original_name"]),
            stored_rel=row["stored_rel"],
            width=int(row["width"]),
            height=int(row["height"]),
            channels=int(row["channels"]),
            bit_depth=int(row["bit_depth"]),
            sha256=row["sha256"],
            imported_at=row["imported_at"],
            modified_at=row["modified_at"],
            notes=row["notes"] or "",
            calibration=calib,
            seg_params=params,
            mask_rel=row["mask_rel"],
            georef=georef,
            roi=roi,
            view_settings=view if isinstance(view, dict) else {},
        )

    def add_image(self, source_path: str | Path, info: Optional[dict] = None, sha: Optional[str] = None) -> tuple[ImageRecord, bool]:
        """Importa una copia dell'immagine. Restituisce (record, creato)."""
        source = Path(source_path)
        if not source.exists():
            raise ProjectError(f"Immagine non trovata: {source}")
        if source.suffix.lower() not in (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"):
            raise ProjectError(f"Formato non supportato: {source.suffix}")
        sha = sha or image_hash(source)
        existing = self.conn.execute("SELECT * FROM images WHERE sha256 = ?", (sha,)).fetchone()
        if existing is not None:
            return self._image_from_row(existing), False
        if info is None:
            info = image_info(load_image(source))
        image_id = uuid.uuid4().hex
        suffix = source.suffix.lower()
        dest_name = f"{image_id}_{_safe_filename(source.stem)}{suffix}"
        dest_rel = f"images/{dest_name}"
        dest = self.root / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
        now = utc_now_iso()
        try:
            with self.conn:
                self.conn.execute(
                    """
                    INSERT INTO images(id, name, original_name, stored_rel, width, height, channels,
                                       bit_depth, sha256, imported_at, modified_at, notes,
                                       calibration_json, seg_params_json, georef_json, mask_rel, roi_json, view_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', NULL, ?, NULL, NULL, NULL, NULL)
                    """,
                    (
                        image_id,
                        source.stem,
                        source.name,
                        dest_rel,
                        int(info["width"]),
                        int(info["height"]),
                        int(info["channels"]),
                        int(info["bit_depth"]),
                        sha,
                        now,
                        now,
                        json.dumps(SegmentationParams().to_dict(), ensure_ascii=False),
                    ),
                )
                self.conn.execute(
                    "INSERT INTO events(image_id, timestamp, action, details_json) VALUES (?, ?, ?, ?)",
                    (image_id, now, "import", json.dumps({"source": source.name, "sha256": sha}, ensure_ascii=False)),
                )
        except Exception:
            dest.unlink(missing_ok=True)
            raise
        record = self.get_image(image_id)
        if record is None:
            raise ProjectError("Errore interno: immagine importata ma non registrata.")
        return record, True

    def image_path(self, record_or_id: ImageRecord | str) -> Path:
        if isinstance(record_or_id, ImageRecord):
            record = record_or_id
        else:
            record = self.get_image(record_or_id)
            if record is None:
                raise ProjectError("Immagine non trovata nel progetto.")
        path = (self.root / record.stored_rel).resolve()
        if not path.exists():
            raise ProjectError(f"File immagine mancante: {path.name}")
        return path

    def mask_path(self, record_or_id: ImageRecord | str) -> Optional[Path]:
        if isinstance(record_or_id, ImageRecord):
            record = record_or_id
        else:
            record = self.get_image(record_or_id)
        if record is None or not record.mask_rel:
            return None
        path = (self.root / record.mask_rel).resolve()
        return path if path.exists() else None

    def load_image_array(self, record: ImageRecord):
        return load_image(self.image_path(record))

    def load_mask(self, record: ImageRecord):
        path = self.mask_path(record)
        if path is None:
            return None
        return load_label_map(path, expected_shape=(record.height, record.width))

    def save_mask(self, record: ImageRecord, labels) -> Path:
        rel = record.mask_rel or f"masks/{record.id}.png"
        path = self.root / rel
        save_label_map(path, labels)
        now = utc_now_iso()
        with self.conn:
            self.conn.execute(
                "UPDATE images SET mask_rel = ?, modified_at = ? WHERE id = ?",
                (rel, now, record.id),
            )
        record.mask_rel = rel
        record.modified_at = now
        return path

    def save_calibration(self, record: ImageRecord, calibration: Optional[Calibration]) -> None:
        now = utc_now_iso()
        with self.conn:
            self.conn.execute(
                "UPDATE images SET calibration_json = ?, modified_at = ? WHERE id = ?",
                (json.dumps(calibration.to_dict(), ensure_ascii=False) if calibration else None, now, record.id),
            )
            self.conn.execute(
                "INSERT INTO events(image_id, timestamp, action, details_json) VALUES (?, ?, ?, ?)",
                (
                    record.id,
                    now,
                    "calibration" if calibration else "calibration_removed",
                    json.dumps(calibration.to_dict(), ensure_ascii=False) if calibration else None,
                ),
            )
        record.calibration = calibration
        record.modified_at = now

    def save_seg_params(self, record: ImageRecord, params: SegmentationParams) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE images SET seg_params_json = ?, modified_at = ? WHERE id = ?",
                (json.dumps(params.to_dict(), ensure_ascii=False), utc_now_iso(), record.id),
            )
        record.seg_params = params

    def save_roi(self, record: ImageRecord, roi: Optional[Roi]) -> None:
        """Salva il poligono ROI dell'immagine (None = nessuna ROI)."""
        now = utc_now_iso()
        payload = json.dumps(roi.to_dict(), ensure_ascii=False) if roi is not None and roi.valid else None
        with self.conn:
            self.conn.execute(
                "UPDATE images SET roi_json = ?, modified_at = ? WHERE id = ?",
                (payload, now, record.id),
            )
            self.conn.execute(
                "INSERT INTO events(image_id, timestamp, action, details_json) VALUES (?, ?, ?, ?)",
                (record.id, now, "roi" if payload else "roi_removed", payload),
            )
        record.roi = roi if roi is not None and roi.valid else None
        record.modified_at = now

    def save_view_settings(self, record: ImageRecord, settings: dict[str, Any]) -> None:
        payload = json.dumps(settings or {}, ensure_ascii=False)
        with self.conn:
            self.conn.execute(
                "UPDATE images SET view_json = ?, modified_at = ? WHERE id = ?",
                (payload, utc_now_iso(), record.id),
            )
        record.view_settings = dict(settings or {})

    def save_georef(self, record: ImageRecord, georef: Optional[dict]) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE images SET georef_json = ?, modified_at = ? WHERE id = ?",
                (json.dumps(georef, ensure_ascii=False) if georef else None, utc_now_iso(), record.id),
            )
        record.georef = georef

    def save_notes(self, record: ImageRecord, notes: str) -> None:
        with self.conn:
            self.conn.execute("UPDATE images SET notes = ?, modified_at = ? WHERE id = ?", (notes, utc_now_iso(), record.id))
        record.notes = notes

    def delete_image(self, image_id: str) -> None:
        record = self.get_image(image_id)
        if record is None:
            return
        paths = [self.root / record.stored_rel]
        if record.mask_rel:
            paths.append(self.root / record.mask_rel)
        for path in paths:
            try:
                resolved = Path(path).resolve()
                if resolved.is_relative_to(self.root) and resolved.exists():
                    resolved.unlink()
            except (OSError, ValueError):
                pass
        with self.conn:
            self.conn.execute("DELETE FROM events WHERE image_id = ?", (image_id,))
            self.conn.execute("DELETE FROM images WHERE id = ?", (image_id,))

    # ------------------------------------------------------------------ blocks
    def save_blocks(self, image_id: str, blocks: list[Block]) -> None:
        rows = []
        for b in blocks:
            minr, minc, maxr, maxc = b.bbox
            polygon = [[float(x), float(y)] for x, y in b.polygon]
            visible = [[float(x), float(y)] for x, y in (b.visible_polygon or b.polygon)]
            outline = [[float(x), float(y)] for x, y in (b.outline_polygon or b.polygon)]
            inferred = [[float(x), float(y)] for x, y in b.inferred_polygon]
            rows.append(
                (
                    image_id,
                    int(b.label),
                    float(b.area_px),
                    float(b.perimeter_px),
                    float(b.eq_diameter_px),
                    float(b.major_px),
                    _num_or_none(b.minor_px) or 0.0,
                    float(b.orientation_deg),
                    float(b.solidity),
                    float(b.convexity),
                    float(b.circularity),
                    float(b.elongation),
                    float(b.shape_index),
                    float(b.centroid_x),
                    float(b.centroid_y),
                    int(minr),
                    int(minc),
                    int(maxr),
                    int(maxc),
                    _num_or_none(b.mid_px),
                    _num_or_none(b.roundness),
                    str(b.roundness_class or ""),
                    _num_or_none(b.sphericity),
                    str(b.sphericity_class or ""),
                    json.dumps(polygon, ensure_ascii=False),
                    _num_or_none(b.label_x),
                    _num_or_none(b.label_y),
                    _num_or_none(b.feret_max_px),
                    _num_or_none(b.feret_min_px),
                    _num_or_none(b.inscribed_diameter_px),
                    _num_or_none(b.circumscribed_diameter_px),
                    _num_or_none(b.riley_sphericity),
                    _num_or_none(b.roundness_radius_px),
                    1 if b.roundness_reliable else 0,
                    str(b.roundness_method or ""),
                    _num_or_none(b.roundness_opening),
                    _num_or_none(b.roundness_local),
                    str(b.roundness_flag or ""),
                    _num_or_none(b.c_external_px),
                    str(b.c_external_source or ""),
                    json.dumps(visible, ensure_ascii=False),
                    json.dumps(outline, ensure_ascii=False),
                    float(b.occlusion_fraction),
                    float(b.perimeter_occluded_fraction),
                    json.dumps([int(v) for v in b.occluded_by]),
                    str(b.overlap_decision or ""),
                    json.dumps(inferred, ensure_ascii=False),
                    int(b.z_level),
                    str(b.confidence or ""),
                )
            )
        with self.conn:
            self.conn.execute("DELETE FROM blocks WHERE image_id = ?", (image_id,))
            if rows:
                self.conn.executemany(
                    """
                    INSERT INTO blocks(image_id, label, area_px, perimeter_px, eq_diameter_px,
                        major_px, minor_px, orientation_deg, solidity, convexity, circularity,
                        elongation, shape_index, centroid_x, centroid_y, bbox_minr, bbox_minc,
                        bbox_maxr, bbox_maxc, mid_px, roundness, roundness_class, sphericity,
                        sphericity_class, polygon_json, label_x, label_y, feret_max_px,
                        feret_min_px, inscribed_diameter_px, circumscribed_diameter_px,
                        riley_sphericity, roundness_radius_px, roundness_reliable,
                        roundness_method, roundness_opening, roundness_local, roundness_flag,
                        c_external_px, c_external_source, visible_polygon_json,
                        outline_polygon_json, occlusion_fraction, perimeter_occluded_fraction,
                        occluded_by_json, overlap_decision, inferred_polygon_json, z_level,
                        confidence)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    rows,
                )
            self.conn.execute("UPDATE images SET modified_at = ? WHERE id = ?", (utc_now_iso(), image_id))

    def load_blocks(self, image_id: str) -> list[Block]:
        rows = self.conn.execute("SELECT * FROM blocks WHERE image_id = ? ORDER BY label", (image_id,)).fetchall()
        blocks: list[Block] = []
        for row in rows:
            keys = set(row.keys())

            def points(name: str) -> list[tuple[float, float]]:
                if name not in keys or not row[name]:
                    return []
                try:
                    raw = json.loads(row[name])
                    return [(float(p[0]), float(p[1])) for p in raw]
                except (TypeError, ValueError, json.JSONDecodeError, IndexError):
                    return []

            def value(name: str, default: float = float("nan")) -> float:
                if name not in keys or row[name] is None:
                    return default
                try:
                    return float(row[name])
                except (TypeError, ValueError):
                    return default

            def text(name: str, default: str = "") -> str:
                return str(row[name] or default) if name in keys else default

            polygon = points("polygon_json")
            visible = points("visible_polygon_json") or list(polygon)
            outline = points("outline_polygon_json") or list(polygon)
            occluded: list[int] = []
            if "occluded_by_json" in keys and row["occluded_by_json"]:
                try:
                    occluded = [int(v) for v in json.loads(row["occluded_by_json"])]
                except (TypeError, ValueError, json.JSONDecodeError):
                    occluded = []
            blocks.append(
                Block(
                    label=int(row["label"]),
                    area_px=float(row["area_px"]),
                    perimeter_px=float(row["perimeter_px"]),
                    eq_diameter_px=float(row["eq_diameter_px"]),
                    major_px=float(row["major_px"]),
                    minor_px=(float(row["minor_px"]) if row["minor_px"] is not None and float(row["minor_px"]) > 0 else float("nan")),
                    orientation_deg=float(row["orientation_deg"]),
                    solidity=float(row["solidity"]),
                    convexity=float(row["convexity"]),
                    circularity=float(row["circularity"]),
                    elongation=float(row["elongation"]),
                    shape_index=float(row["shape_index"]),
                    centroid_x=float(row["centroid_x"]),
                    centroid_y=float(row["centroid_y"]),
                    bbox=(int(row["bbox_minr"] or 0), int(row["bbox_minc"] or 0), int(row["bbox_maxr"] or 0), int(row["bbox_maxc"] or 0)),
                    mid_px=value("mid_px"),
                    roundness=value("roundness"),
                    roundness_class=text("roundness_class"),
                    sphericity=value("sphericity"),
                    sphericity_class=text("sphericity_class"),
                    polygon=polygon,
                    label_x=value("label_x"),
                    label_y=value("label_y"),
                    feret_max_px=value("feret_max_px", value("major_px")),
                    feret_min_px=value("feret_min_px", value("mid_px")),
                    inscribed_diameter_px=value("inscribed_diameter_px"),
                    circumscribed_diameter_px=value("circumscribed_diameter_px"),
                    riley_sphericity=value("riley_sphericity"),
                    roundness_radius_px=value("roundness_radius_px"),
                    roundness_reliable=bool(row["roundness_reliable"]) if "roundness_reliable" in keys and row["roundness_reliable"] is not None else False,
                    roundness_method=text("roundness_method"),
                    roundness_opening=value("roundness_opening"),
                    roundness_local=value("roundness_local"),
                    roundness_flag=text("roundness_flag"),
                    c_external_px=value("c_external_px"),
                    c_external_source=text("c_external_source"),
                    visible_polygon=visible,
                    outline_polygon=outline,
                    occlusion_fraction=value("occlusion_fraction", 0.0),
                    perimeter_occluded_fraction=value("perimeter_occluded_fraction", 0.0),
                    occluded_by=occluded,
                    overlap_decision=text("overlap_decision"),
                    inferred_polygon=points("inferred_polygon_json"),
                    z_level=int(value("z_level", 0.0)),
                    confidence=text("confidence"),
                )
            )
        return blocks

    # ------------------------------------------------------------------ events
    def log_event(self, image_id: Optional[str], action: str, details: Optional[dict] = None) -> None:
        clean = scrub_paths(details) if details is not None else None
        with self.conn:
            self.conn.execute(
                "INSERT INTO events(image_id, timestamp, action, details_json) VALUES (?, ?, ?, ?)",
                (image_id, utc_now_iso(), action, json.dumps(clean, ensure_ascii=False) if clean is not None else None),
            )

    def list_events(self, image_id: Optional[str] = None, limit: int = 50) -> list[dict]:
        if image_id:
            rows = self.conn.execute(
                "SELECT * FROM events WHERE image_id = ? ORDER BY event_id DESC LIMIT ?", (image_id, int(limit))
            ).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM events ORDER BY event_id DESC LIMIT ?", (int(limit),)).fetchall()
        return [
            {
                "timestamp": row["timestamp"],
                "action": row["action"],
                "image_id": row["image_id"],
                "details": scrub_paths(json.loads(row["details_json"])) if row["details_json"] else None,
            }
            for row in rows
        ]

    # ------------------------------------------------------------------- misc
    def report_dir(self) -> Path:
        path = self.root / "reports"
        path.mkdir(exist_ok=True)
        return path

    def export_dir(self) -> Path:
        path = self.root / "exports"
        path.mkdir(exist_ok=True)
        return path

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        if not self._closed:
            try:
                self.conn.commit()
            finally:
                self.conn.close()
                self._closed = True

    def __enter__(self) -> "Project":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
