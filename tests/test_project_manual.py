# SPDX-License-Identifier: GPL-3.0-or-later
import json
import sqlite3

import cv2
import numpy as np
import pytest

from fragmind.core.block_metrics import measure_polygon
from fragmind.core.calibration import make_calibration
from fragmind.core.models import Roi
from fragmind.core.project import SCHEMA_VERSION, Project


def _image(tmp_path):
    path = tmp_path / "blocchi.png"
    img = np.full((300, 400, 3), (80, 90, 100), dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (160, 160), (190, 180, 160), -1)
    cv2.imwrite(str(path), img)
    return path


def test_create_save_and_reopen(tmp_path):
    project = Project.create(tmp_path / "Mappatura.fragmind", "Mappatura", "note")
    record, created = project.add_image(_image(tmp_path))
    assert created
    assert project.get_meta("schema_version") == str(SCHEMA_VERSION)
    assert (project.root / "images").is_dir()
    assert (project.root / "LEGGIMI.txt").exists()

    calibration = make_calibration((0, 0), (400, 0), 40.0, "cm")
    project.save_calibration(record, calibration)
    roi = Roi([(0, 0), (400, 0), (400, 300), (0, 300)])
    project.save_roi(record, roi)
    block = measure_polygon([(40, 40), (160, 40), (160, 160), (40, 160)], 1, (300, 400))
    project.save_blocks(record.id, [block])
    project.save_view_settings(record, {"exposure_ev": 0.5, "contrast": 0.2, "sharpness": 0.1})
    project.close()

    reopened = Project.open(project.root)
    loaded = reopened.get_image(record.id)
    assert loaded is not None
    assert loaded.calibration is not None and loaded.calibration.px_per_mm == pytest.approx(1.0)
    assert loaded.roi is not None and len(loaded.roi.points) == 4
    assert loaded.view_settings["exposure_ev"] == pytest.approx(0.5)
    blocks = reopened.load_blocks(record.id)
    assert len(blocks) == 1
    assert np.allclose(np.asarray(blocks[0].polygon), np.asarray(block.polygon))
    assert blocks[0].roundness == pytest.approx(block.roundness)
    assert blocks[0].roundness_class == block.roundness_class
    assert blocks[0].mid_px == pytest.approx(block.mid_px)
    reopened.close()


def test_roi_can_be_removed(tmp_path):
    project = Project.create(tmp_path / "SenzaRoi.fragmind", "Senza ROI")
    record, _ = project.add_image(_image(tmp_path))
    project.save_roi(record, Roi([(0, 0), (100, 0), (100, 100)]))
    assert project.get_image(record.id).roi is not None
    project.save_roi(record, None)
    assert project.get_image(record.id).roi is None
    project.close()


def test_schema_migration_from_v2(tmp_path):
    root = tmp_path / "Vecchio.fragmind"
    root.mkdir()
    db = root / "project.sqlite"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE images (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, original_name TEXT NOT NULL,
            stored_rel TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
            channels INTEGER NOT NULL, bit_depth INTEGER NOT NULL, sha256 TEXT NOT NULL,
            imported_at TEXT NOT NULL, modified_at TEXT NOT NULL, notes TEXT DEFAULT '',
            calibration_json TEXT, seg_params_json TEXT, georef_json TEXT, mask_rel TEXT
        );
        CREATE TABLE blocks (
            image_id TEXT NOT NULL, label INTEGER NOT NULL, area_px REAL NOT NULL,
            perimeter_px REAL NOT NULL, eq_diameter_px REAL NOT NULL, major_px REAL NOT NULL,
            minor_px REAL NOT NULL, orientation_deg REAL NOT NULL, solidity REAL NOT NULL,
            convexity REAL NOT NULL, circularity REAL NOT NULL, elongation REAL NOT NULL,
            shape_index REAL NOT NULL, centroid_x REAL NOT NULL, centroid_y REAL NOT NULL,
            bbox_minr INTEGER, bbox_minc INTEGER, bbox_maxr INTEGER, bbox_maxc INTEGER,
            PRIMARY KEY (image_id, label)
        );
        CREATE TABLE events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT, image_id TEXT, timestamp TEXT NOT NULL,
            action TEXT NOT NULL, details_json TEXT
        );
        """
    )
    conn.execute("INSERT INTO meta VALUES ('schema_version', '2')")
    conn.execute(
        """INSERT INTO images(id, name, original_name, stored_rel, width, height, channels,
        bit_depth, sha256, imported_at, modified_at, notes, calibration_json, seg_params_json,
        georef_json, mask_rel) VALUES ('i1','vecchia',
        'E:\\ELABORAZIONI\\02_VALIDATION_SITES\\DJI_0610.JPG','images/vecchia.png',10,10,3,8,'x',
        '2025-01-01T00:00:00+00:00','2025-01-01T00:00:00+00:00','',NULL,NULL,NULL,NULL)"""
    )
    conn.execute(
        """INSERT INTO events(image_id, timestamp, action, details_json) VALUES
        ('i1','2025-01-01T00:00:00+00:00','import',
        '{"source":"E:\\\\ELABORAZIONI\\\\02_VALIDATION_SITES\\\\DJI_0610.JPG"}')"""
    )
    conn.execute(
        """INSERT INTO blocks(image_id,label,area_px,perimeter_px,eq_diameter_px,major_px,minor_px,
        orientation_deg,solidity,convexity,circularity,elongation,shape_index,centroid_x,centroid_y,
        bbox_minr,bbox_minc,bbox_maxr,bbox_maxc) VALUES ('i1',1,100,40,11.3,10,10,0,1,1,1,1,1,5,5,0,0,10,10)"""
    )
    conn.commit()
    conn.close()
    (root / "images").mkdir()
    (root / "LEGGIMI.txt").write_text("vecchio", encoding="utf-8")

    project = Project.open(root)
    columns = {row[1] for row in project.conn.execute("PRAGMA table_info(blocks)")}
    assert {"mid_px", "roundness", "polygon_json", "label_x", "label_y"}.issubset(columns)
    assert project.get_meta("schema_version") == str(SCHEMA_VERSION)
    blocks = project.load_blocks("i1")
    assert len(blocks) == 1
    assert blocks[0].polygon == []
    assert blocks[0].roundness_class == ""
    assert project.get_image("i1").original_name == "DJI_0610.JPG"
    assert project.list_events("i1")[0]["details"]["source"] == "DJI_0610.JPG"
    raw = (root / "project.sqlite").read_bytes()
    assert b"ELABORAZIONI" not in raw
    project.close()


def test_import_never_stores_absolute_paths(tmp_path):
    project = Project.create(tmp_path / "Privacy.fragmind", "Privacy")
    record, _ = project.add_image(_image(tmp_path))
    details = project.list_events(record.id)[0]["details"]
    assert details["source"] == "blocchi.png"
    assert str(tmp_path).encode() not in (project.root / "project.sqlite").read_bytes()
    project.close()


def test_duplicate_import_returns_existing(tmp_path):
    project = Project.create(tmp_path / "Doppia.fragmind", "Doppia")
    path = _image(tmp_path)
    first, created_first = project.add_image(path)
    second, created_second = project.add_image(path)
    assert created_first and not created_second
    assert first.id == second.id
    assert len(project.list_images()) == 1
    project.close()
