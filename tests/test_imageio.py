# SPDX-License-Identifier: GPL-3.0-or-later
import cv2
import numpy as np
import pytest

from fragmind.core.imageio import (
    decode_mask_png,
    encode_mask_png,
    image_info,
    load_image,
    save_label_map,
    to_display_rgb,
)


def test_rgb_and_gray_loading(tmp_path):
    rgb = np.zeros((40, 60, 3), dtype=np.uint8)
    rgb[:, :, 2] = 220
    rgb_path = tmp_path / "rgb.png"
    cv2.imwrite(str(rgb_path), rgb)
    loaded = load_image(rgb_path)
    assert loaded.shape == (40, 60, 3)
    assert image_info(loaded) == {"width": 60, "height": 40, "channels": 3, "bit_depth": 8}

    gray = np.full((30, 50), 128, dtype=np.uint8)
    gray_path = tmp_path / "gray.png"
    cv2.imwrite(str(gray_path), gray)
    loaded_gray = load_image(gray_path)
    assert loaded_gray.shape == (30, 50)
    assert image_info(loaded_gray)["channels"] == 1


def test_16bit_tiff_and_display(tmp_path):
    arr = np.zeros((30, 40), dtype=np.uint16)
    arr[5:25, 8:32] = 42000
    path = tmp_path / "sedici_bit.tif"
    cv2.imwrite(str(path), arr)
    loaded = load_image(path)
    assert loaded.dtype == np.uint16
    assert int(loaded.max()) == 42000
    display = to_display_rgb(loaded)
    assert display.dtype == np.uint8
    assert display.shape == (30, 40, 3)


def test_display_downscale_and_unicode_path(tmp_path):
    path = tmp_path / "immagine_città_àè.png"
    ok, buf = cv2.imencode(".png", np.full((120, 200, 3), 180, dtype=np.uint8))
    assert ok
    buf.tofile(str(path))
    loaded = load_image(path)
    display = to_display_rgb(loaded, max_side=100)
    assert max(display.shape[:2]) == 100


def test_mask_roundtrip_and_16bit_labels(tmp_path):
    labels = np.zeros((80, 90), dtype=np.int32)
    labels[10:40, 10:40] = 1
    labels[45:75, 50:85] = 300
    encoded = encode_mask_png(labels)
    decoded = decode_mask_png(encoded, labels.shape)
    assert np.array_equal(decoded, labels)
    path = tmp_path / "mask.png"
    save_label_map(path, labels)
    from fragmind.core.imageio import load_label_map

    loaded = load_label_map(path)
    assert np.array_equal(loaded, labels)


def test_invalid_image(tmp_path):
    path = tmp_path / "not_an_image.png"
    path.write_text("non è un png", encoding="utf-8")
    with pytest.raises(ValueError):
        load_image(path)
