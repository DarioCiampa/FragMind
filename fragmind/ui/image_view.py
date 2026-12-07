# SPDX-License-Identifier: GPL-3.0-or-later
"""Canvas vettoriale per la mappatura manuale dei blocchi.

Il canvas lavora in coordinate dell'immagine originale (pixel). L'immagine è
mostrata come sfondo ridimensionato, mentre poligoni, vertici e numeri sono
oggetti vettoriali: lo zoom non degrada i bordi e le misure non dipendono dalla
risoluzione dello schermo.

Strumenti:
- Seleziona: clic su un blocco per leggerne i valori;
- Vertici: clic per aggiungere vertici, chiusura magnetica sul primo;
- Pennello: trascina lungo il bordo, il tracciato viene semplificato e chiuso;
- Cancella: clic su un blocco per eliminarlo;
- ROI: poligono che limita le statistiche;
- Calibra: due clic per la scala metrica.

Ctrl+Z annulla l'ultimo vertice, l'ultima striscia di pennello, la chiusura o la
cancellazione di un blocco; Ctrl+Y ripete. La cronologia è interna al canvas e
la finestra principale salva i blocchi a ogni modifica.
"""

from __future__ import annotations

import copy
import math
from typing import Optional

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QFrame,
    QMessageBox,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsPixmapItem,
    QGraphicsPolygonItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from fragmind.core.block_metrics import measure_polygon, simplify_polygon
from fragmind.core.geometry import polygon as shapely_polygon
from fragmind.core.overlaps import resolve_overlap
from fragmind.core.image_adjust import adjust_rgb, clamp_settings
from fragmind.core.imageio import label_color
from fragmind.core.models import Block, Roi

TOOL_LABELS = {
    "select": "Seleziona",
    "vertices": "Vertici",
    "brush": "Pennello",
    "erase": "Cancella",
    "roi": "ROI",
    "calibrate": "Calibra",
}


class CanvasWidget(QGraphicsView):
    blockSelected = Signal(int)          # -1 = nessuna selezione
    blocksChanged = Signal()             # poligoni modificati (da salvare)
    historyChanged = Signal(bool, bool)  # (can_undo, can_redo)
    message = Signal(str)
    roiChanged = Signal(object)          # list[(x, y)] chiusa
    calibrationPoints = Signal(object, object, object, object)
    pixelInfo = Signal(int, int)
    zoomChanged = Signal(float)
    modeChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setBackgroundBrush(QColor("#080c11"))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)

        self.display_rgb: Optional[np.ndarray] = None
        self.display_scale = 1.0
        self.full_shape: tuple[int, int] = (1, 1)
        self.blocks: list[Block] = []
        self.selected: Optional[int] = None
        self.mode = "select"
        self.show_labels = True
        self.view_settings: dict[str, float] = {"exposure_ev": 0.0, "contrast": 0.0, "sharpness": 0.0}

        self._draft: list[tuple[float, float]] = []
        self._brush: list[tuple[float, float]] = []
        self._roi_draft: list[tuple[float, float]] = []
        self._roi_saved: Optional[Roi] = None
        self._calib: list[tuple[float, float]] = []
        self._cursor: Optional[tuple[float, float]] = None

        self._base_item: Optional[QGraphicsPixmapItem] = None
        self._block_items: dict[int, QGraphicsPolygonItem] = {}
        self._label_items: list[QGraphicsItem] = []
        self._draft_items: list[QGraphicsItem] = []
        self._roi_items: list[QGraphicsItem] = []
        self._calib_items: list[QGraphicsItem] = []

        self._undo: list[tuple[list[Block], list[tuple[float, float]]]] = []
        self._redo: list[tuple[list[Block], list[tuple[float, float]]]] = []
        self._max_history = 250

        self._panning = False
        self._pan_last: Optional[QPointF] = None
        self._fit_pending = False
        self._brush_drawing = False
        self._space_down = False

    # ------------------------------------------------------------------ setup
    def clear(self) -> None:
        self._scene.clear()
        self.display_rgb = None
        self.blocks = []
        self.selected = None
        self._draft.clear()
        self._brush.clear()
        self._roi_draft.clear()
        self._roi_saved = None
        self._calib.clear()
        self._base_item = None
        self._block_items.clear()
        self._label_items.clear()
        self._draft_items.clear()
        self._roi_items.clear()
        self._calib_items.clear()
        self._undo.clear()
        self._redo.clear()
        self.historyChanged.emit(False, False)

    def set_image(self, display_rgb: np.ndarray, full_shape: tuple[int, int]) -> None:
        """Carica l'anteprima RGB e le dimensioni dell'immagine originale."""
        self._scene.clear()
        self._base_item = None
        self.display_rgb = np.ascontiguousarray(display_rgb)
        self.full_shape = (int(full_shape[0]), int(full_shape[1]))
        self.display_scale = self.display_rgb.shape[1] / float(max(1, self.full_shape[1]))
        self._block_items.clear()
        self._label_items.clear()
        self._draft_items.clear()
        self._roi_items.clear()
        self._calib_items.clear()
        self._draft.clear()
        self._brush.clear()
        self._roi_draft.clear()
        self._calib.clear()
        self._undo.clear()
        self._redo.clear()
        self.selected = None
        self._scene.setSceneRect(QRectF(0, 0, self.full_shape[1], self.full_shape[0]))
        self._update_base_pixmap()
        self._rebuild_blocks()
        self._rebuild_roi()
        self.historyChanged.emit(False, False)
        self._fit_pending = True
        from PySide6.QtCore import QTimer

        QTimer.singleShot(30, self.fit_image)

    def _update_base_pixmap(self) -> None:
        if self.display_rgb is None:
            return
        settings = self.view_settings
        ev, co, sh = clamp_settings(settings.get("exposure_ev", 0.0), settings.get("contrast", 0.0), settings.get("sharpness", 0.0))
        rgb = adjust_rgb(self.display_rgb, ev, co, sh)
        h, w = rgb.shape[:2]
        image = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(image)
        if self._base_item is None:
            self._base_item = QGraphicsPixmapItem(pixmap)
            self._base_item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
            self._base_item.setZValue(0)
            self._scene.addItem(self._base_item)
        else:
            self._base_item.setPixmap(pixmap)
        self._base_item.setScale(1.0 / max(self.display_scale, 1e-9))

    def set_view_settings(self, settings: dict[str, float]) -> None:
        """Applica esposizione, contrasto e nitidezza senza toccare i pixel."""
        self.view_settings = dict(settings or {})
        self._update_base_pixmap()

    def set_blocks(self, blocks: list[Block], reset_history: bool = False) -> None:
        self.blocks = list(blocks or [])
        if reset_history:
            self._undo.clear()
            self._redo.clear()
            self.historyChanged.emit(False, False)
        self._rebuild_blocks()

    def set_roi(self, roi: Optional[Roi]) -> None:
        self._roi_saved = roi if roi is not None and roi.valid else None
        self._roi_draft.clear()
        self._rebuild_roi()

    def set_mode(self, mode: str) -> None:
        if mode not in TOOL_LABELS:
            return
        self.mode = mode
        if mode != "brush":
            self._brush.clear()
        if mode == "roi":
            self._draft.clear()
            self._roi_draft.clear()
        if mode != "vertices":
            self._draft.clear()
        if mode != "calibrate":
            self._calib.clear()
        self._cursor = None
        self._rebuild_draft()
        self._rebuild_roi()
        self._rebuild_calibration()
        self.modeChanged.emit(mode)
        self.setCursor(self._cursor_for_mode())
        self.setFocus()

    def _cursor_for_mode(self):
        if self.mode in ("vertices", "brush", "roi", "calibrate"):
            return Qt.CursorShape.CrossCursor
        if self.mode == "erase":
            return Qt.CursorShape.ForbiddenCursor
        return Qt.CursorShape.ArrowCursor

    def set_labels_visible(self, visible: bool) -> None:
        visible = bool(visible)
        if self.show_labels != visible:
            self.show_labels = visible
            self._rebuild_blocks()

    # ------------------------------------------------------------------ zoom
    def fit_image(self) -> None:
        if self.display_rgb is None:
            return
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._fit_pending = False
        self._emit_zoom()

    def zoom_in(self) -> None:
        self.scale(1.25, 1.25)
        self._emit_zoom()

    def zoom_out(self) -> None:
        self.scale(0.8, 0.8)
        self._emit_zoom()

    def reset_zoom(self) -> None:
        self.resetTransform()
        self._emit_zoom()

    def _emit_zoom(self) -> None:
        self.zoomChanged.emit(float(self.transform().m11()))

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.2 if event.angleDelta().y() > 0 else 1 / 1.2
            self.scale(factor, factor)
            self._emit_zoom()
            event.accept()
            return
        super().wheelEvent(event)

    # ------------------------------------------------------------------ items
    def _remove(self, items: list[QGraphicsItem]) -> None:
        for item in items:
            try:
                self._scene.removeItem(item)
            except RuntimeError:
                pass
        items.clear()

    def _rebuild_blocks(self) -> None:
        self._remove(list(self._block_items.values()))
        self._block_items.clear()
        self._remove(self._label_items)
        for block in self.blocks:
            if len(block.polygon) < 3:
                continue
            polygon = QPolygonF([QPointF(float(x), float(y)) for x, y in (block.visible_polygon or block.polygon)])
            item = QGraphicsPolygonItem(polygon)
            rgb = label_color(int(block.label), selected=(self.selected == block.label))
            color = QColor(*rgb)
            fill = QColor(color)
            fill.setAlpha(58 if self.selected != block.label else 95)
            item.setBrush(QBrush(fill))
            pen = QPen(QColor("#ffd166") if self.selected == block.label else color)
            pen.setWidthF(2.6 if self.selected == block.label else 1.4)
            pen.setCosmetic(True)
            item.setPen(pen)
            item.setZValue(10)
            item.setAcceptHoverEvents(False)
            self._scene.addItem(item)
            self._block_items[int(block.label)] = item
            if self.show_labels:
                x = block.label_x if math.isfinite(block.label_x) else block.centroid_x
                y = block.label_y if math.isfinite(block.label_y) else block.centroid_y
                shadow = QGraphicsSimpleTextItem(str(block.label))
                shadow.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
                shadow.setBrush(QColor(0, 0, 0, 190))
                shadow.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                shadow.setZValue(12)
                self._scene.addItem(shadow)
                text = QGraphicsSimpleTextItem(str(block.label))
                text.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
                text.setBrush(QColor("#ffffff"))
                text.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                text.setZValue(13)
                self._scene.addItem(text)
                rect = text.boundingRect()
                text.setPos(float(x) - rect.width() / 2.0, float(y) - rect.height() / 2.0)
                shadow.setPos(float(x) - rect.width() / 2.0 + 1.2, float(y) - rect.height() / 2.0 + 1.2)
                self._label_items.extend([shadow, text])

    def _rebuild_draft(self) -> None:
        self._remove(self._draft_items)
        if not self._draft:
            return
        path = QPainterPath()
        path.moveTo(QPointF(*self._draft[0]))
        for point in self._draft[1:]:
            path.lineTo(QPointF(*point))
        preview = self._snapped_point()
        if preview is not None:
            path.lineTo(QPointF(*preview))
        pen = QPen(QColor("#ffd166"))
        pen.setWidthF(1.8)
        pen.setCosmetic(True)
        pen.setStyle(Qt.PenStyle.DashLine)
        item = QGraphicsPathItem(path)
        item.setPen(pen)
        item.setZValue(20)
        self._scene.addItem(item)
        self._draft_items.append(item)
        radius = 5.0 / max(self.transform().m11(), 1e-6)
        for index, (x, y) in enumerate(self._draft):
            marker = QGraphicsEllipseItem(-4, -4, 8, 8)
            marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            marker.setPos(x, y)
            marker.setBrush(QColor("#ffd166") if index else QColor("#5ee0a0"))
            marker.setPen(QPen(QColor("#111820"), 1.0))
            marker.setZValue(22)
            self._scene.addItem(marker)
            self._draft_items.append(marker)
        if len(self._draft) >= 3:
            first = QGraphicsEllipseItem(-7, -7, 14, 14)
            first.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            first.setPos(*self._draft[0])
            first.setBrush(Qt.BrushStyle.NoBrush)
            first.setPen(QPen(QColor("#5ee0a0"), 2.0))
            first.setZValue(23)
            self._scene.addItem(first)
            self._draft_items.append(first)

    def _rebuild_roi(self) -> None:
        self._remove(self._roi_items)
        points = self._roi_draft if self._roi_draft else (self._roi_saved.points if self._roi_saved else [])
        if not points:
            return
        if len(points) >= 3 and (self._roi_saved is not None and not self._roi_draft):
            polygon = QPolygonF([QPointF(float(x), float(y)) for x, y in points])
            item = QGraphicsPolygonItem(polygon)
            item.setBrush(QColor(76, 195, 212, 18))
            pen = QPen(QColor("#4cc3d4"))
            pen.setWidthF(1.6)
            pen.setCosmetic(True)
            pen.setStyle(Qt.PenStyle.DashLine)
            item.setPen(pen)
            item.setZValue(2)
            self._scene.addItem(item)
            self._roi_items.append(item)
        elif self._roi_draft:
            path = QPainterPath()
            path.moveTo(QPointF(*points[0]))
            for point in points[1:]:
                path.lineTo(QPointF(*point))
            if self._cursor is not None:
                path.lineTo(QPointF(*self._cursor))
            item = QGraphicsPathItem(path)
            pen = QPen(QColor("#4cc3d4"))
            pen.setWidthF(1.6)
            pen.setCosmetic(True)
            item.setPen(pen)
            item.setZValue(20)
            self._scene.addItem(item)
            self._roi_items.append(item)
            for x, y in points:
                marker = QGraphicsEllipseItem(-4, -4, 8, 8)
                marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                marker.setPos(x, y)
                marker.setBrush(QColor("#4cc3d4"))
                marker.setPen(QPen(QColor("#111820"), 1.0))
                marker.setZValue(22)
                self._scene.addItem(marker)
                self._roi_items.append(marker)

    def _rebuild_calibration(self) -> None:
        self._remove(self._calib_items)
        if not self._calib:
            return
        for x, y in self._calib:
            marker = QGraphicsEllipseItem(-5, -5, 10, 10)
            marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            marker.setPos(x, y)
            marker.setBrush(QColor("#e0a04a"))
            marker.setPen(QPen(QColor("#111820"), 1.2))
            marker.setZValue(31)
            self._scene.addItem(marker)
            self._calib_items.append(marker)
        for start in (0, 2):
            if len(self._calib) >= start + 2:
                line = QGraphicsLineItem(
                    self._calib[start][0], self._calib[start][1],
                    self._calib[start + 1][0], self._calib[start + 1][1],
                )
                pen = QPen(QColor("#e0a04a" if start == 0 else "#7fc8f8"))
                pen.setWidthF(1.8)
                pen.setCosmetic(True)
                pen.setStyle(Qt.PenStyle.DashDotLine)
                line.setPen(pen)
                line.setZValue(30)
                self._scene.addItem(line)
                self._calib_items.append(line)

    # ------------------------------------------------------------------ mouse
    def _scene_pos(self, event: QMouseEvent) -> tuple[float, float]:
        point = self.mapToScene(event.position().toPoint())
        return float(point.x()), float(point.y())

    def _near_first(self, point: tuple[float, float]) -> bool:
        if len(self._draft) < 3:
            return False
        scale = max(self.transform().m11(), 1e-6)
        threshold = 12.0 / scale
        first = self._draft[0]
        return math.hypot(point[0] - first[0], point[1] - first[1]) <= threshold

    def _snapped_point(self) -> Optional[tuple[float, float]]:
        if self.mode != "vertices" or not self._draft or self._cursor is None:
            return self._cursor
        return self._cursor

    def _block_at(self, point: tuple[float, float]) -> Optional[Block]:
        p = QPointF(point[0], point[1])
        for block in reversed(self.blocks):
            if len(block.polygon) < 3:
                continue
            polygon = QPolygonF([QPointF(float(x), float(y)) for x, y in (block.visible_polygon or block.polygon)])
            if polygon.containsPoint(p, Qt.FillRule.OddEvenFill):
                return block
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        pos = self._scene_pos(event)
        self.setFocus()
        if event.button() == Qt.MouseButton.MiddleButton or (event.button() == Qt.MouseButton.LeftButton and self._space_down):
            self._panning = True
            self._pan_last = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:
            self._finish_or_cancel()
            event.accept()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return

        if self.mode == "calibrate":
            if len(self._calib) >= 4:
                self._calib.clear()
            self._calib.append(pos)
            self._rebuild_calibration()
            if len(self._calib) == 2:
                self.message.emit("Primo segmento tracciato. Traccia ora il secondo segmento ortogonale (2 clic).")
            elif len(self._calib) == 4:
                self.calibrationPoints.emit(self._calib[0], self._calib[1], self._calib[2], self._calib[3])
            event.accept()
            return

        if self.mode == "roi":
            if len(self._roi_draft) >= 3 and self._near_point(self._roi_draft[0], pos):
                self.finish_roi()
            else:
                self._roi_draft.append(pos)
                self._rebuild_roi()
            event.accept()
            return

        if self.mode == "vertices":
            if self._near_first(pos):
                self._complete_draft()
            else:
                self._push_history()
                self._draft.append(pos)
                self._cursor = pos
                self._rebuild_draft()
            event.accept()
            return

        if self.mode == "brush":
            self._brush_drawing = True
            self._brush = [pos]
            self._cursor = pos
            self._rebuild_brush_preview()
            event.accept()
            return

        if self.mode == "erase":
            block = self._block_at(pos)
            if block is not None:
                self._push_history()
                self.blocks = [b for b in self.blocks if b.label != block.label]
                self.selected = None
                self._rebuild_blocks()
                self.blockSelected.emit(-1)
                self.blocksChanged.emit()
                self.message.emit(f"Blocco {block.label} eliminato. Ctrl+Z per ripristinarlo.")
            else:
                self.message.emit("Nessun blocco sotto il cursore.")
            event.accept()
            return

        # select
        block = self._block_at(pos)
        if block is not None:
            self.selected = int(block.label)
            self._rebuild_blocks()
            self.blockSelected.emit(self.selected)
        else:
            self.selected = None
            self._rebuild_blocks()
            self.blockSelected.emit(-1)
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = self._scene_pos(event)
        self._cursor = pos
        x = int(round(pos[0]))
        y = int(round(pos[1]))
        self.pixelInfo.emit(x, y)
        if self._panning and self._pan_last is not None:
            delta = event.position() - self._pan_last
            self._pan_last = event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(delta.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(delta.y()))
            event.accept()
            return
        if self.mode == "brush" and self._brush_drawing:
            if not self._brush or math.hypot(pos[0] - self._brush[-1][0], pos[1] - self._brush[-1][1]) >= 1.5:
                self._brush.append(pos)
                self._rebuild_brush_preview()
            event.accept()
            return
        if self.mode == "vertices" and self._draft:
            self._rebuild_draft()
        elif self.mode == "roi" and self._roi_draft:
            self._rebuild_roi()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._panning:
            self._panning = False
            self._pan_last = None
            self.setCursor(self._cursor_for_mode())
            event.accept()
            return
        if self.mode == "brush" and self._brush_drawing and event.button() == Qt.MouseButton.LeftButton:
            self._brush_drawing = False
            points = self._brush
            self._brush = []
            self._cursor = None
            self._remove_brush_preview()
            if len(points) >= 3:
                simplified = simplify_polygon(points, tolerance=1.5)
                if len(simplified) >= 3:
                    self._push_history()
                    self._add_block(simplified)
                else:
                    self.message.emit("Tratto troppo breve: traccia il perimetro del blocco.")
            else:
                self.message.emit("Tratto troppo breve: traccia il perimetro del blocco.")
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self.mode == "vertices":
            if len(self._draft) >= 2 and self._distance(self._draft[-1], self._draft[-2]) < 3:
                self._draft.pop()
            if len(self._draft) >= 3:
                self._complete_draft()
            event.accept()
            return
        if self.mode == "roi" and len(self._roi_draft) >= 3:
            self.finish_roi()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def _near_point(self, a: tuple[float, float], b: tuple[float, float]) -> bool:
        scale = max(self.transform().m11(), 1e-6)
        return math.hypot(a[0] - b[0], a[1] - b[1]) <= 12.0 / scale

    @staticmethod
    def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
        return math.hypot(a[0] - b[0], a[1] - b[1])

    def _rebuild_brush_preview(self) -> None:
        self._remove_brush_preview()
        if len(self._brush) < 2:
            return
        path = QPainterPath()
        path.moveTo(QPointF(*self._brush[0]))
        for point in self._brush[1:]:
            path.lineTo(QPointF(*point))
        pen = QPen(QColor("#ffd166"))
        pen.setWidthF(2.2)
        pen.setCosmetic(True)
        item = QGraphicsPathItem(path)
        item.setPen(pen)
        item.setZValue(25)
        self._scene.addItem(item)
        self._draft_items.append(item)

    def _remove_brush_preview(self) -> None:
        # Il preview del pennello condivide la lista degli item temporanei:
        # si rimuovono solo gli item con Z=25 per non cancellare i vertici.
        for item in list(self._draft_items):
            try:
                if item.zValue() == 25:
                    self._scene.removeItem(item)
                    self._draft_items.remove(item)
            except RuntimeError:
                pass

    # ------------------------------------------------------------------ block
    def _complete_draft(self) -> None:
        if len(self._draft) < 3:
            self.message.emit("Servono almeno 3 vertici per chiudere un blocco.")
            return
        points = list(self._draft)
        self._push_history()
        self._draft.clear()
        self._cursor = None
        if not self._add_block(points):
            self._draft = points
            self._rebuild_draft()

    def _add_block(self, points: list[tuple[float, float]]) -> bool:
        label = max((b.label for b in self.blocks), default=0) + 1
        block = measure_polygon(points, label, self.full_shape)
        if block is None:
            self.message.emit("Poligono non valido: area o perimetro troppo piccoli.")
            self._rebuild_draft()
            return False

        new_geom = shapely_polygon(points)
        intersecting = [
            b for b in self.blocks
            if len(b.polygon) >= 3 and new_geom.intersects(shapely_polygon(b.visible_polygon or b.polygon))
        ]
        if intersecting:
            decision = self._ask_overlap_decision([int(b.label) for b in intersecting])
            if decision is None:
                self._rebuild_draft()
                return False
            resolution = resolve_overlap(
                points,
                [(int(b.label), b.visible_polygon or b.polygon) for b in intersecting],
                decision,
            )
            rebuilt = self._block_with_visible(
                block,
                resolution.new_visible,
                resolution.occluded_by,
                decision,
                resolution.new_occlusion_fraction,
                resolution.new_perimeter_occlusion_fraction,
            )
            if rebuilt is None:
                self.message.emit("Il nuovo blocco è interamente coperto: non viene aggiunto.")
                self._rebuild_draft()
                return False
            updated: list[Block] = []
            for existing in self.blocks:
                new_visible = resolution.existing_visible.get(int(existing.label))
                if new_visible is None:
                    updated.append(existing)
                    continue
                if len(new_visible) < 3:
                    self.message.emit(f"Il blocco {existing.label} è interamente coperto dal nuovo blocco.")
                    continue
                repl = self._block_with_visible(
                    existing,
                    new_visible,
                    sorted(set(existing.occluded_by) | {int(block.label)}),
                    decision,
                    1.0 - float(shapely_polygon(new_visible).area / max(1e-12, shapely_polygon(existing.polygon).area)),
                    existing.perimeter_occluded_fraction,
                )
                updated.append(repl or existing)
            self.blocks = updated
            block = rebuilt

        self.blocks.append(block)
        self.selected = block.label
        self._rebuild_blocks()
        self._rebuild_draft()
        self.blockSelected.emit(block.label)
        self.blocksChanged.emit()
        self.message.emit(
            f"Blocco {block.label} chiuso: area {block.area_px:.0f} px², "
            f"D_eq {block.eq_diameter_px:.1f} px. Ctrl+Z per annullare."
        )
        return True

    def _block_with_visible(
        self,
        block: Block,
        visible: list[tuple[float, float]],
        occluded_by: list[int],
        decision: str,
        occlusion_fraction: float,
        perimeter_occluded_fraction: float,
    ) -> Optional[Block]:
        if len(visible) < 3:
            return None
        return measure_polygon(
            block.polygon,
            int(block.label),
            self.full_shape,
            True,
            block.c_external_px,
            block.c_external_source,
            visible,
            float(occlusion_fraction),
            float(perimeter_occluded_fraction),
            occluded_by,
            decision,
            block.inferred_polygon,
            int(block.z_level),
            block.confidence,
        )

    def _ask_overlap_decision(self, labels: list[int]) -> Optional[str]:
        box = QMessageBox(self)
        box.setWindowTitle("Sovrapposizione tra blocchi")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(
            "Il nuovo poligono interseca " + ", ".join(str(label) for label in labels) + ".\n"
            "La sovrapposizione è una relazione di profondità o un errore di tracciamento?"
        )
        above = box.addButton("Sopra (prevale il nuovo)", QMessageBox.ButtonRole.AcceptRole)
        below = box.addButton("Sotto (ritaglia il nuovo)", QMessageBox.ButtonRole.ActionRole)
        error = box.addButton("Errore (ritaglia)", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(above)
        box.exec()
        clicked = box.clickedButton()
        if clicked is above:
            return "above"
        if clicked is below:
            return "below"
        if clicked is error:
            return "error"
        return None

    def finish_draft(self) -> None:
        self._complete_draft()

    def cancel_draft(self) -> None:
        self._draft.clear()
        self._brush.clear()
        self._brush_drawing = False
        self._roi_draft.clear()
        self._calib.clear()
        self._cursor = None
        self._rebuild_draft()
        self._rebuild_roi()
        self._rebuild_calibration()
        self.message.emit("Tracciato in corso annullato.")

    def delete_selected(self) -> None:
        if self.selected is None:
            self.message.emit("Nessun blocco selezionato.")
            return
        label = int(self.selected)
        self._push_history()
        self.blocks = [b for b in self.blocks if b.label != label]
        self.selected = None
        self._rebuild_blocks()
        self.blockSelected.emit(-1)
        self.blocksChanged.emit()
        self.message.emit(f"Blocco {label} eliminato. Ctrl+Z per ripristinarlo.")

    def clear_calibration_markers(self) -> None:
        self._calib.clear()
        self._rebuild_calibration()

    def renumber(self) -> None:
        if not self.blocks:
            return
        self._push_history()
        from fragmind.core.block_metrics import renumber_blocks

        self.blocks = renumber_blocks(self.blocks)
        self.selected = None
        self._rebuild_blocks()
        self.blockSelected.emit(-1)
        self.blocksChanged.emit()
        self.message.emit("Numerazione compattata da 1 a N.")

    def select_label(self, label: int) -> None:
        self.selected = int(label) if label > 0 else None
        self._rebuild_blocks()

    # ------------------------------------------------------------------ roi
    def start_roi(self) -> None:
        self.set_mode("roi")
        self._roi_draft.clear()
        self._rebuild_roi()
        self.message.emit("Disegna la ROI: clic per i vertici, doppio clic o Enter per chiudere.")

    def finish_roi(self) -> None:
        points = list(self._roi_draft)
        self._roi_draft.clear()
        self._cursor = None
        self._rebuild_roi()
        if len(points) < 3:
            self.message.emit("La ROI richiede almeno 3 vertici.")
            return
        self.roiChanged.emit(points)

    def clear_roi(self) -> None:
        self._roi_saved = None
        self._roi_draft.clear()
        self._rebuild_roi()
        self.roiChanged.emit(None)

    # ------------------------------------------------------------------ history
    def _snapshot(self) -> tuple[list[Block], list[tuple[float, float]]]:
        return copy.deepcopy(self.blocks), list(self._draft)

    def _push_history(self) -> None:
        self._undo.append(self._snapshot())
        if len(self._undo) > self._max_history:
            self._undo.pop(0)
        self._redo.clear()
        self.historyChanged.emit(bool(self._undo), bool(self._redo))

    def undo(self) -> None:
        if not self._undo:
            return
        self._redo.append(self._snapshot())
        blocks, draft = self._undo.pop()
        self.blocks = blocks
        self._draft = draft
        self.selected = None
        self._rebuild_blocks()
        self._rebuild_draft()
        self.blockSelected.emit(-1)
        self.blocksChanged.emit()
        self.historyChanged.emit(bool(self._undo), bool(self._redo))
        self.message.emit("Annullato (Ctrl+Y per ripetere).")

    def redo(self) -> None:
        if not self._redo:
            return
        self._undo.append(self._snapshot())
        blocks, draft = self._redo.pop()
        self.blocks = blocks
        self._draft = draft
        self.selected = None
        self._rebuild_blocks()
        self._rebuild_draft()
        self.blockSelected.emit(-1)
        self.blocksChanged.emit()
        self.historyChanged.emit(bool(self._undo), bool(self._redo))
        self.message.emit("Ripetuto (Ctrl+Z per annullare).")

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    # ------------------------------------------------------------------ keys
    def _finish_or_cancel(self) -> None:
        if self.mode == "roi":
            if len(self._roi_draft) >= 3:
                self.finish_roi()
            else:
                self.cancel_draft()
        elif self.mode == "vertices":
            if len(self._draft) >= 3:
                self._complete_draft()
            else:
                self.cancel_draft()
        elif self.mode == "calibrate":
            self._calib.clear()
            self._rebuild_calibration()
        else:
            self.cancel_draft()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_down = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_Z:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.redo()
            else:
                self.undo()
            event.accept()
            return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_Y:
            self.redo()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._finish_or_cancel()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_draft()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Delete:
            self.delete_selected()
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_down = False
            if not self._panning:
                self.setCursor(self._cursor_for_mode())
            event.accept()
            return
        super().keyReleaseEvent(event)

    # ------------------------------------------------------------------ paint
    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        super().drawForeground(painter, rect)
        if self.mode == "vertices" and self._draft and self._cursor is not None:
            first = self._draft[0]
            scale = max(self.transform().m11(), 1e-6)
            if len(self._draft) >= 3 and self._near_point(first, self._cursor):
                painter.save()
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                pen = QPen(QColor("#5ee0a0"))
                pen.setWidthF(2.0)
                pen.setCosmetic(True)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QPointF(*first), 10 / scale, 10 / scale)
                painter.restore()
        if self.mode == "brush" and self._brush and self._cursor is not None:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pen = QPen(QColor(255, 209, 102, 110))
            pen.setWidthF(1.0)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.drawLine(QPointF(*self._brush[-1]), QPointF(*self._cursor))
            painter.restore()
