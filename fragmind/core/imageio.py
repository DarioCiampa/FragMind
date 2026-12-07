# SPDX-License-Identifier: GPL-3.0-or-later
"""Lettura/scrittura immagini e rendering delle maschere.

Sono supportati JPG, PNG, TIFF/BMP a 8 e 16 bit. Le immagini originali non
vengono mai modificate: il progetto ne conserva una copia e l'hash SHA-256.
"""

from __future__ import annotations

import colorsys
import math
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}


def load_image(path: str | Path) -> np.ndarray:
    """Carica un'immagine preservando la profondità di bit quando possibile.

    Usa ``np.fromfile`` + ``cv2.imdecode`` per gestire correttamente i percorsi
    Unicode di Windows. Restituisce BGR, BGRA, grayscale o il dato originale.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Immagine non trovata: {path}")
    data = np.fromfile(str(path), dtype=np.uint8)
    if data.size == 0:
        raise ValueError(f"File immagine vuoto o illeggibile: {path.name}")
    img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError(f"Formato immagine non supportato o file corrotto: {path.name}")
    if img.ndim == 3 and img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    if img.ndim == 2 and img.dtype == np.bool_:
        img = img.astype(np.uint8) * 255
    if img.dtype not in (np.uint8, np.uint16):
        # Formati in virgola mobile / 32 bit: normalizza per l'analisi.
        finite = np.nan_to_num(img, nan=0.0, posinf=0.0, neginf=0.0)
        lo, hi = float(np.min(finite)), float(np.max(finite))
        if hi <= lo:
            img = np.zeros_like(finite, dtype=np.uint8)
        else:
            img = ((finite - lo) / (hi - lo) * 255.0).astype(np.uint8)
    return img


def image_info(img: np.ndarray) -> dict:
    """Metadati descrittivi dell'array immagine."""
    h, w = img.shape[:2]
    channels = 1 if img.ndim == 2 else int(img.shape[2])
    bit_depth = int(img.dtype.itemsize * 8)
    return {"width": int(w), "height": int(h), "channels": channels, "bit_depth": bit_depth}


def to_gray(img: np.ndarray) -> np.ndarray:
    """Converte in scala di grigi preservando la profondità."""
    if img.ndim == 2:
        return img
    if img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    if img.shape[2] == 1:
        return img[:, :, 0]
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def to_gray_float(img: np.ndarray) -> np.ndarray:
    """Scala di grigi float32 normalizzata in [0, 1] (solo per l'analisi)."""
    gray = to_gray(img)
    if gray.dtype == np.uint16:
        return gray.astype(np.float32) / 65535.0
    return gray.astype(np.float32) / 255.0


def to_display_rgb(img: np.ndarray, max_side: Optional[int] = None) -> np.ndarray:
    """Converte l'immagine in RGB uint8 per la visualizzazione.

    Per le immagini a 16 bit usa una normalizzazione percentile (2-99.8) al solo
    scopo di visualizzazione; i dati originali restano intatti.
    """
    arr = img
    if arr.ndim == 2:
        rgb = cv2.cvtColor(arr, cv2.COLOR_GRAY2RGB)
    elif arr.shape[2] == 4:
        rgb = cv2.cvtColor(arr, cv2.COLOR_BGRA2RGB)
    elif arr.shape[2] == 1:
        rgb = cv2.cvtColor(arr[:, :, 0], cv2.COLOR_GRAY2RGB)
    else:
        rgb = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)

    if rgb.dtype == np.uint16:
        gray = to_gray(arr).astype(np.float32)
        lo, hi = np.percentile(gray, (2.0, 99.8))
        if hi <= lo:
            lo, hi = float(gray.min()), float(gray.max())
        if hi <= lo:
            rgb8 = np.zeros(rgb.shape, dtype=np.uint8)
        else:
            rgb8 = np.clip((rgb.astype(np.float32) - lo) / (hi - lo) * 255.0, 0, 255).astype(np.uint8)
    elif rgb.dtype != np.uint8:
        lo, hi = float(rgb.min()), float(rgb.max())
        if hi <= lo:
            rgb8 = np.zeros(rgb.shape, dtype=np.uint8)
        else:
            rgb8 = ((rgb.astype(np.float32) - lo) / (hi - lo) * 255.0).astype(np.uint8)
    else:
        rgb8 = rgb

    if max_side and max(rgb8.shape[:2]) > max_side:
        scale = max_side / float(max(rgb8.shape[:2]))
        rgb8 = cv2.resize(
            rgb8,
            (max(1, int(round(rgb8.shape[1] * scale))), max(1, int(round(rgb8.shape[0] * scale)))),
            interpolation=cv2.INTER_AREA,
        )
    return np.ascontiguousarray(rgb8)


def save_label_map(path: str | Path, labels: np.ndarray) -> None:
    """Salva una mappa di etichette come PNG lossless (8 o 16 bit)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    labels = np.asarray(labels)
    max_label = int(labels.max()) if labels.size else 0
    if max_label > 65535:
        raise ValueError("Troppe etichette per un PNG a 16 bit.")
    out = labels.astype(np.uint16 if max_label > 255 else np.uint8)
    ok, buf = cv2.imencode(".png", out, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        raise IOError("Impossibile codificare la maschera in PNG.")
    buf.tofile(str(path))


def load_label_map(path: str | Path, expected_shape: Optional[tuple[int, int]] = None) -> np.ndarray:
    """Carica una mappa di etichette PNG e la uniforma alla forma attesa."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Maschera non trovata: {path}")
    data = np.fromfile(str(path), dtype=np.uint8)
    labels = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if labels is None:
        raise ValueError(f"Maschera illeggibile: {path.name}")
    if labels.ndim == 3:
        labels = labels[:, :, 0]
    labels = labels.astype(np.int32)
    if expected_shape is not None:
        h, w = expected_shape
        if labels.shape[:2] != (h, w):
            labels = cv2.resize(labels, (w, h), interpolation=cv2.INTER_NEAREST)
            labels[labels < 0.5] = 0
    return labels


def encode_mask_png(labels: np.ndarray) -> bytes:
    """Comprime una maschera in PNG (per undo/redo in memoria)."""
    max_label = int(labels.max()) if labels.size else 0
    out = labels.astype(np.uint16 if max_label > 255 else np.uint8)
    ok, buf = cv2.imencode(".png", out, [cv2.IMWRITE_PNG_COMPRESSION, 5])
    if not ok:
        raise IOError("Impossibile comprimere la maschera.")
    return buf.tobytes()


def decode_mask_png(data: bytes, expected_shape: Optional[tuple[int, int]] = None) -> np.ndarray:
    """Decomprime una maschera PNG prodotta da :func:`encode_mask_png`."""
    arr = np.frombuffer(data, dtype=np.uint8)
    labels = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    if labels is None:
        raise ValueError("Maschera PNG non valida.")
    if labels.ndim == 3:
        labels = labels[:, :, 0]
    labels = labels.astype(np.int32)
    if expected_shape is not None and labels.shape[:2] != tuple(expected_shape):
        h, w = expected_shape
        labels = cv2.resize(labels, (w, h), interpolation=cv2.INTER_NEAREST)
    return labels


def label_color(label: int, selected: bool = False) -> tuple[int, int, int]:
    """Colore RGB deterministico e leggibile per un'etichetta."""
    if selected:
        return (255, 82, 82)
    if label <= 0:
        return (0, 0, 0)
    hue = (0.11 + (label * 0.61803398875)) % 1.0
    sat = 0.55 + 0.12 * ((label * 7) % 3)
    val = 0.92
    r, g, b = colorsys.hsv_to_rgb(hue, min(0.85, sat), val)
    return (int(r * 255), int(g * 255), int(b * 255))


def colorize_labels(labels: np.ndarray, selected: Optional[int] = None) -> np.ndarray:
    """RGB delle maschere su sfondo nero (senza immagine sottostante)."""
    out = np.zeros((*labels.shape, 3), dtype=np.uint8)
    for lab in np.unique(labels):
        if lab <= 0:
            continue
        out[labels == lab] = label_color(int(lab), selected == int(lab))
    return out


def label_boundary_mask(labels: np.ndarray) -> np.ndarray:
    """Bordi a 4-connessioni fra etichette diverse (vettorizzato)."""
    b = np.zeros(labels.shape, dtype=bool)
    diff_x = labels[:, 1:] != labels[:, :-1]
    diff_y = labels[1:, :] != labels[:-1, :]
    b[:, 1:] |= diff_x
    b[:, :-1] |= diff_x
    b[1:, :] |= diff_y
    b[:-1, :] |= diff_y
    return b


_boundary_mask = label_boundary_mask


def label_overlay(
    display_rgb: np.ndarray,
    labels: np.ndarray,
    alpha: float = 0.42,
    selected: Optional[int] = None,
    show_ids: bool = True,
    max_ids: int = 300,
) -> np.ndarray:
    """Sovrappone maschere colorate e contorni all'immagine RGB di visualizzazione.

    ``display_rgb`` e ``labels`` devono avere la stessa risoluzione.
    """
    if labels.shape[:2] != display_rgb.shape[:2]:
        labels = cv2.resize(
            labels.astype(np.int32),
            (display_rgb.shape[1], display_rgb.shape[0]),
            interpolation=cv2.INTER_NEAREST,
        )
    out = display_rgb.copy()
    mask = labels > 0
    if not np.any(mask):
        return out

    unique = np.unique(labels)
    palette = np.zeros((int(unique.max()) + 1, 3), dtype=np.uint8)
    for lab in unique:
        if lab > 0:
            palette[int(lab)] = label_color(int(lab), selected == int(lab))
    colors = palette[labels]
    alpha_map = np.where(mask, float(np.clip(alpha, 0.0, 1.0)), 0.0).astype(np.float32)
    if selected is not None and 0 < selected < len(palette):
        alpha_map[labels == selected] = min(0.72, alpha + 0.25)
    out = (out.astype(np.float32) * (1 - alpha_map[..., None]) + colors.astype(np.float32) * alpha_map[..., None]).astype(np.uint8)

    boundary = _boundary_mask(labels)
    # I bordi esterni verso lo sfondo sono inclusi da _boundary_mask.
    out[boundary] = (245, 245, 245)
    if selected is not None and selected > 0:
        sel = labels == selected
        if sel.any():
            sel_boundary = _boundary_mask(sel.astype(np.int32))
            out[sel_boundary] = (255, 60, 60)

    if show_ids and 0 < len(unique) <= max_ids:
        font_scale = max(0.35, min(0.9, display_rgb.shape[1] / 2400.0))
        thickness = max(1, int(round(font_scale * 2)))
        for lab in unique:
            if lab <= 0:
                continue
            ys, xs = np.nonzero(labels == lab)
            if xs.size == 0:
                continue
            idx = xs.size // 2
            cx, cy = int(xs[idx]), int(ys[idx])
            text = str(int(lab))
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
            pos = (cx - tw // 2, cy + th // 2)
            cv2.putText(out, text, pos, cv2.FONT_HERSHEY_SIMPLEX, font_scale, (15, 15, 15), thickness + 2, cv2.LINE_AA)
            cv2.putText(out, text, pos, cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)
    return out


def downsample_labels(labels: np.ndarray, max_side: int) -> tuple[np.ndarray, float]:
    """Riduce la mappa per il rendering; restituisce (mappa, fattore di scala)."""
    h, w = labels.shape[:2]
    if max(h, w) <= max_side:
        return labels, 1.0
    scale = max_side / float(max(h, w))
    out = cv2.resize(labels.astype(np.int32), (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_NEAREST)
    return out, scale


def image_hash(path: str | Path, chunk_size: int = 1 << 20) -> str:
    """SHA-256 del file originale, calcolato a blocchi."""
    import hashlib

    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()
