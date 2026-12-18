"""Media pool: import video/audio/image files, show thumbnails + duration, drag onto the timeline."""
from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import QMimeData, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QFont, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from ..core.media_probe import MediaInfo, probe
from ..core.models import ClipType
from ..core.thumbnail import generate_video_thumbnail
from ..core.waveform import peaks
from . import theme
from .image_batch_worker import ImageBatchWorker
from .thumbnail_utils import load_scaled_qimage

THUMBNAIL_SIZE = QSize(120, 90)
TILE = QSize(132, 80)
BADGE = {ClipType.VIDEO: ("VIDEO", theme.VIDEO_COLOR), ClipType.IMAGE: ("PHOTO", theme.IMAGE_COLOR),
         ClipType.AUDIO: ("MUSIC", theme.AUDIO_COLOR)}


def tile_icon(source: QPixmap | None, kind: ClipType, duration: float, wave: list[float] | None = None) -> QIcon:
    """A media-bin tile: thumbnail (or waveform), type badge and length."""
    pm = QPixmap(TILE)
    pm.fill(QColor("#101014"))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    r = QRectF(0, 0, TILE.width(), TILE.height())
    label, colour = BADGE[kind]
    if source is not None and not source.isNull():
        scale = max(r.width() / source.width(), r.height() / source.height())   # fill (crop)
        w, h = source.width() * scale, source.height() * scale
        p.drawPixmap(QRectF((r.width() - w) / 2, (r.height() - h) / 2, w, h), source, QRectF(source.rect()))
    elif kind == ClipType.AUDIO:
        p.fillRect(r, colour.darker(330))
        mid = r.height() / 2
        p.setPen(QPen(colour.lighter(120), 2))
        n = 40
        for i in range(n):
            v = wave[int(i * len(wave) / n)] if wave else 0.3 + 0.25 * ((i * 7) % 5) / 5
            a = max(2.0, v * (r.height() / 2 - 14))
            x = 8 + i * (r.width() - 16) / n
            p.drawLine(QPointF(x, mid - a), QPointF(x, mid + a))
    f = QFont(); f.setPointSizeF(7); f.setBold(True); p.setFont(f)
    fm = p.fontMetrics()
    br = QRectF(5, r.height() - 19, fm.horizontalAdvance(label) + 10, 15)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(colour); p.drawRoundedRect(br, 3, 3)
    p.setPen(QColor("white")); p.drawText(br, Qt.AlignmentFlag.AlignCenter, label)
    if duration > 0:
        txt = theme.fmt_time(duration)
        dr = QRectF(r.width() - fm.horizontalAdvance(txt) - 15, r.height() - 19, fm.horizontalAdvance(txt) + 10, 15)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0, 0, 0, 170)); p.drawRoundedRect(dr, 3, 3)
        p.setPen(QColor("white")); p.drawText(dr, Qt.AlignmentFlag.AlignCenter, txt)
    p.end()
    return QIcon(pm)

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff"}

MEDIA_PATH_ROLE = Qt.ItemDataRole.UserRole
MEDIA_TYPE_ROLE = Qt.ItemDataRole.UserRole + 1
MEDIA_DURATION_ROLE = Qt.ItemDataRole.UserRole + 2


def classify_extension(path: str) -> ClipType | None:
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXTENSIONS:
        return ClipType.VIDEO
    if ext in AUDIO_EXTENSIONS:
        return ClipType.AUDIO
    if ext in IMAGE_EXTENSIONS:
        return ClipType.IMAGE
    return None


class MediaPool(QListWidget):
    """A list of imported media. Supports drag-out onto the timeline."""

    media_imported = Signal(str, ClipType, float)  # path, type, duration
    add_requested = Signal(list)   # [(path, ClipType)] double-clicked / Enter
    message = Signal(str)
    import_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._thumb_dir = tempfile.mkdtemp(prefix="videobuilder_thumbs_")
        self._icon_cache: dict[str, QIcon] = {}
        self._batch_worker: ImageBatchWorker | None = None
        self._thumbs: dict[str, QPixmap] = {}   # raw thumbnails for the timeline
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setIconSize(TILE)
        self.setGridSize(QSize(TILE.width() + 14, TILE.height() + 30))
        self.setSpacing(2)
        self.setMovement(QListWidget.Movement.Static)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setUniformItemSizes(True)
        self.itemDoubleClicked.connect(lambda _item: self.request_add_selected())
        self._drop_hover = False
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setAcceptDrops(True)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)

    def icon_for_path(self, path: str) -> QIcon | None:
        pm = self._thumbs.get(path)
        if pm is not None:
            return QIcon(pm)
        return None

    def request_add_selected(self) -> None:
        items = sorted(self.selectedItems(), key=self.row)
        entries = [(it.data(MEDIA_PATH_ROLE), ClipType(it.data(MEDIA_TYPE_ROLE))) for it in items]
        if entries:
            self.add_requested.emit(entries)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.request_add_selected()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if self.count() == 0 and event.button() == Qt.MouseButton.LeftButton:
            self.import_requested.emit()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.count() == 0 or self._drop_hover:
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            r = QRectF(self.viewport().rect()).adjusted(10, 6, -10, -10)
            painter.setPen(QPen(QColor(theme.ACCENT if self._drop_hover else "#3a3a46"), 2, Qt.PenStyle.DashLine))
            painter.setBrush(QColor(245, 115, 31, 25) if self._drop_hover else Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(r, 12, 12)
            if self.count() == 0:
                painter.setPen(QColor(theme.TEXT))
                f = QFont(painter.font()); f.setPointSizeF(11); f.setBold(True); painter.setFont(f)
                painter.drawText(r.adjusted(0, -30, 0, 0), Qt.AlignmentFlag.AlignCenter, "Drop photos, videos\nand music here")
                f.setBold(False); f.setPointSizeF(9); painter.setFont(f)
                painter.setPen(QColor(theme.MUTED))
                painter.drawText(r.adjusted(14, 70, -14, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                                 "or click to choose files")
            painter.end()

    # --- Import ---------------------------------------------------------------

    def import_files_dialog(self) -> None:
        exts = sorted(VIDEO_EXTENSIONS | AUDIO_EXTENSIONS | IMAGE_EXTENSIONS)
        pattern = " ".join(f"*{e} *{e.upper()}" for e in exts)
        paths, _ = QFileDialog.getOpenFileNames(self, "Import media", "", f"Photos, videos and music ({pattern});;All files (*)")
        if paths:
            self.import_paths(paths)

    def import_paths(self, paths: list[str]) -> int:
        """Import files and folders (folders are scanned). Photos decode in the
        background; videos and music are probed here."""
        files: list[str] = []
        for p in paths:
            if os.path.isdir(p):
                for root, _dirs, names in os.walk(p):
                    files += [os.path.join(root, n) for n in sorted(names)]
            else:
                files.append(p)
        known = {self.item(i).data(MEDIA_PATH_ROLE) for i in range(self.count())}
        files = [f for f in files if f not in known]
        images = [f for f in files if classify_extension(f) == ClipType.IMAGE]
        others = [f for f in files if classify_extension(f) in (ClipType.VIDEO, ClipType.AUDIO)]
        skipped = len(files) - len(images) - len(others)
        added = sum(1 for f in others if self.import_file(f))
        if images:
            self.import_images_async(images)
        total = added + len(images)
        msg = f"Imported {total} file{'s' if total != 1 else ''}" if total else "Nothing new to import"
        if skipped:
            msg += f" · skipped {skipped} that aren't photos, videos or music"
        self.message.emit(msg)
        return total

    def import_file(self, path: str) -> bool:
        clip_type = classify_extension(path)
        if clip_type is None:
            self.message.emit(f"Skipped {os.path.basename(path)}: not a photo, video or music file")
            return False

        try:
            duration, icon = self._build_entry(path, clip_type)
        except Exception as exc:
            self.message.emit(f"Couldn't read {os.path.basename(path)}: {str(exc).splitlines()[0][:120]}")
            return False

        item = QListWidgetItem(icon, os.path.basename(path))
        item.setData(MEDIA_PATH_ROLE, path)
        item.setData(MEDIA_TYPE_ROLE, clip_type.value)
        item.setData(MEDIA_DURATION_ROLE, duration)
        item.setToolTip(f"{path}\nLength: {theme.fmt_time(duration, True)}\nDouble-click to add to the end of the timeline")
        self.addItem(item)
        self._icon_cache[path] = icon
        self.media_imported.emit(path, clip_type, duration)
        return True

    def import_images_async(self, paths: list[str], on_finished=None) -> None:
        """Decodes thumbnails for a batch of images off the UI thread, then adds
        them incrementally -- use this instead of looping import_file() for a
        whole folder or a large multi-select, so the UI never blocks."""
        if not paths:
            if on_finished:
                on_finished()
            return

        worker = ImageBatchWorker(paths, THUMBNAIL_SIZE)
        self._batch_worker = worker

        def handle_ready(path: str, image: QImage) -> None:
            pm = QPixmap.fromImage(image)
            self._thumbs[path] = pm
            icon = tile_icon(pm, ClipType.IMAGE, 0.0)
            item = QListWidgetItem(icon, os.path.basename(path))
            item.setToolTip(f"{path}\nDouble-click to add to the end of the timeline")
            item.setData(MEDIA_PATH_ROLE, path)
            item.setData(MEDIA_TYPE_ROLE, ClipType.IMAGE.value)
            item.setData(MEDIA_DURATION_ROLE, 0.0)
            self.addItem(item)
            self._icon_cache[path] = icon
            self.media_imported.emit(path, ClipType.IMAGE, 0.0)

        worker.item_ready.connect(handle_ready)
        if on_finished:
            worker.finished_ok.connect(on_finished)
        worker.start()

    def _build_entry(self, path: str, clip_type: ClipType) -> tuple[float, QIcon]:
        if clip_type == ClipType.VIDEO:
            info: MediaInfo = probe(path)
            thumb_path = os.path.join(self._thumb_dir, os.path.basename(path) + ".png")
            pm = None
            try:
                generate_video_thumbnail(path, thumb_path, at_seconds=min(0.5, info.duration / 2))
                pm = QPixmap(thumb_path)
                self._thumbs[path] = pm
            except Exception:
                pass
            return info.duration, tile_icon(pm, ClipType.VIDEO, info.duration)

        if clip_type == ClipType.AUDIO:
            info = probe(path)
            return info.duration, tile_icon(None, ClipType.AUDIO, info.duration, peaks(path))

        if clip_type == ClipType.IMAGE:
            image = load_scaled_qimage(path, THUMBNAIL_SIZE)
            pm = QPixmap.fromImage(image)
            self._thumbs[path] = pm
            return 0.0, tile_icon(pm, ClipType.IMAGE, 0.0)

        raise ValueError(f"Unhandled clip type: {clip_type}")

    # --- Drag-and-drop import (dropping files onto the pool) -------------------

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._drop_hover = True
            self.viewport().update()
        else:
            super().dragEnterEvent(event)

    def dragLeaveEvent(self, event):
        self._drop_hover = False
        self.viewport().update()
        super().dragLeaveEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            self._drop_hover = False
            self.import_paths([u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile()])
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    # --- Drag-out (onto the timeline) ------------------------------------------

    def startDrag(self, supportedActions):
        item = self.currentItem()
        if item is None:
            return
        mime = QMimeData()
        mime.setText(item.data(MEDIA_PATH_ROLE))
        mime.setData("application/x-videobuilder-clip-type", item.data(MEDIA_TYPE_ROLE).encode())
        drag = QDrag(self)
        drag.setMimeData(mime)
        thumb = self._thumbs.get(item.data(MEDIA_PATH_ROLE))
        if thumb is not None:
            mime.setImageData(thumb.toImage())
        if item.icon():
            drag.setPixmap(item.icon().pixmap(QSize(96, 58)))
        drag.exec(Qt.DropAction.CopyAction)
