"""The viewer: plays the timeline live (no render needed) or one media file.

Timeline mode composes, at any time t, the video/photo clip under the playhead,
the title over it and the music under it, the way export does. Crossfades show
as a cut at the start of the next clip; "Render exact preview" in the View menu
still renders the real thing.
"""
from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import QElapsedTimer, QObject, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
from PySide6.QtWidgets import QWidget

from ..core.models import TITLE_SIZES, Clip, ClipType, Project, TrackKind
from . import theme
from .thumbnail_utils import load_scaled_qimage

FRAME_LIMIT = QSize(1600, 1600)


class MonitorView(QWidget):
    """Paints the current frame letterboxed in the project's shape, plus the title."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumSize(320, 200)
        self.frame: Optional[QImage] = None
        self.title: Optional[Clip] = None
        self.aspect = 16 / 9
        self.message = ""
        self.caption = ""

    def set_frame(self, image: Optional[QImage]) -> None:
        self.frame = image
        self.update()

    def canvas_rect(self) -> QRectF:
        r = QRectF(self.rect()).adjusted(12, 12, -12, -12)
        if r.width() / max(1.0, r.height()) > self.aspect:
            w = r.height() * self.aspect
            return QRectF(r.center().x() - w / 2, r.top(), w, r.height())
        h = r.width() / self.aspect
        return QRectF(r.left(), r.center().y() - h / 2, r.width(), h)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#0c0c0f"))
        box = self.canvas_rect()
        p.fillRect(box, QColor("#000000"))
        if self.frame is not None and not self.frame.isNull():
            fw, fh = self.frame.width(), self.frame.height()
            scale = min(box.width() / fw, box.height() / fh)
            w, h = fw * scale, fh * scale
            p.drawImage(QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h), self.frame)
        if self.title is not None and (self.title.text or "").strip():
            self._paint_title(p, box)
        if self.message:
            p.setPen(QColor(theme.MUTED))
            f = QFont(self.font()); f.setPointSizeF(11); p.setFont(f)
            p.drawText(box.adjusted(30, 0, -30, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.message)
        if self.caption:
            f = QFont(self.font()); f.setPointSizeF(9); f.setBold(True); p.setFont(f)
            tw = p.fontMetrics().horizontalAdvance(self.caption) + 16
            tag = QRectF(box.left() + 10, box.top() + 10, tw, 22)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0, 0, 0, 150)); p.drawRoundedRect(tag, 6, 6)
            p.setPen(QColor("#ffffff")); p.drawText(tag, Qt.AlignmentFlag.AlignCenter, self.caption)
        p.setPen(QPen(QColor("#2a2a33"), 1)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRect(box)

    def _paint_title(self, p: QPainter, box: QRectF) -> None:
        clip = self.title
        h = box.height()
        size_px = max(8.0, h * TITLE_SIZES.get(clip.title_size, TITLE_SIZES["medium"]))
        f = QFont(self.font()); f.setPixelSize(int(size_px)); p.setFont(f)
        fm = p.fontMetrics()
        text = clip.text.strip().replace("\n", " ")
        tw, th = fm.horizontalAdvance(text), fm.height()
        pad = max(4.0, size_px / 4)
        margin = h * 0.055
        y = {"top": box.top() + margin, "middle": box.center().y() - th / 2}.get(
            clip.title_position, box.bottom() - margin - th)
        bg = QRectF(box.center().x() - tw / 2 - pad, y - pad, tw + 2 * pad, th + 2 * pad)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0, 0, 0, 128)); p.drawRect(bg)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(bg.left(), y, bg.width(), th), Qt.AlignmentFlag.AlignCenter, text)


class Program(QObject):
    """Drives the monitor: timeline playback with a clock, or one media file."""

    time_changed = Signal(float)       # timeline seconds
    state_changed = Signal(bool)       # playing?
    source_time_changed = Signal(float, float)  # position, duration (source mode)

    def __init__(self, view: MonitorView, parent: QObject | None = None):
        super().__init__(parent)
        self.view = view
        self.project: Optional[Project] = None
        self.mode = "timeline"   # or "source"
        self.t = 0.0
        self.playing = False
        self._images: dict[str, QImage] = {}

        self.video = QMediaPlayer(self)
        self.video_audio = QAudioOutput(self)
        self.video.setAudioOutput(self.video_audio)
        self.sink = QVideoSink(self)
        self.video.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._on_frame)
        self.video.positionChanged.connect(self._on_source_position)
        self.video.mediaStatusChanged.connect(self._on_media_status)
        self.music = QMediaPlayer(self)
        self.music_audio = QAudioOutput(self)
        self.music.setAudioOutput(self.music_audio)

        self._video_clip: Optional[Clip] = None
        self._music_clip: Optional[Clip] = None
        self._video_path = ""
        self._music_path = ""
        self._source_kind: Optional[ClipType] = None
        self._clock = QElapsedTimer()
        self._t0 = 0.0
        self._tick = QTimer(self)
        self._tick.setInterval(33)
        self._tick.timeout.connect(self._advance)

    # ── shared ──
    def set_project(self, project: Project) -> None:
        self.project = project
        self.view.aspect = project.width / max(1, project.height)
        self.view.update()

    def image(self, path: str) -> Optional[QImage]:
        if path not in self._images:
            try:
                self._images[path] = load_scaled_qimage(path, FRAME_LIMIT)
            except Exception:
                self._images[path] = QImage()
            if len(self._images) > 80:
                self._images.pop(next(iter(self._images)))
        img = self._images[path]
        return None if img.isNull() else img

    def _on_frame(self, frame) -> None:
        if self.mode == "timeline" and self._video_clip is None:
            return
        if self.mode == "source" and self._source_kind != ClipType.VIDEO:
            return
        img = frame.toImage()
        if not img.isNull():
            self.view.set_frame(img)

    def _set_media(self, player: QMediaPlayer, attr: str, path: str) -> None:
        if getattr(self, attr) != path:
            setattr(self, attr, path)
            player.setSource(QUrl.fromLocalFile(path) if path else QUrl())

    # ── timeline mode ──
    def duration(self) -> float:
        if not self.project:
            return 0.0
        video = next((t for t in self.project.tracks if t.kind == TrackKind.VIDEO), None)
        if video and video.clips:
            return max(c.end_time for c in video.clips)
        return self.project.total_duration()

    def _clip_at(self, kind: TrackKind, t: float) -> Optional[Clip]:
        track = next((tr for tr in self.project.tracks if tr.kind == kind), None) if self.project else None
        if not track:
            return None
        # later-starting clip wins inside an overlap (crossfade shown as a cut)
        hit = [c for c in track.clips if c.start_time <= t < c.end_time]
        return max(hit, key=lambda c: c.start_time) if hit else None

    def show_timeline(self) -> None:
        if self.mode != "timeline":
            self.pause()
            self.mode = "timeline"
            self._source_kind = None
            self.view.caption = ""
        self.seek(self.t)

    def seek(self, t: float) -> None:
        self.mode = "timeline"
        self.view.caption = ""
        self.t = max(0.0, t)
        if self.playing:
            self._t0 = self.t
            self._clock.restart()
        self._compose(force_seek=True)
        self.time_changed.emit(self.t)

    def _compose(self, force_seek: bool = False) -> None:
        if not self.project:
            return
        t = self.t
        empty = not any(tr.clips for tr in self.project.tracks)
        self.view.message = "Your video shows here.\nAdd photos, videos or music from the media bin." if empty else ""
        vclip = self._clip_at(TrackKind.VIDEO, t)
        changed = vclip is not self._video_clip
        self._video_clip = vclip
        if vclip is None:
            self.video.pause()
            self.view.set_frame(None)
        elif vclip.clip_type == ClipType.IMAGE:
            self.video.pause()
            self.view.set_frame(self.image(vclip.source_path))
        else:
            self._set_media(self.video, "_video_path", vclip.source_path)
            self.video_audio.setVolume(min(1.0, vclip.volume))
            if changed or force_seek:
                self.video.setPosition(int((vclip.in_point + t - vclip.start_time) * 1000))
            if self.playing:
                if self.video.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                    self.video.play()
            elif self.video.playbackState() != QMediaPlayer.PlaybackState.PausedState:
                self.video.pause()   # paused state still delivers the frame after a seek
        self.view.title = self._clip_at(TrackKind.TEXT, t)
        mclip = self._clip_at(TrackKind.AUDIO, t)
        mchanged = mclip is not self._music_clip
        self._music_clip = mclip
        if mclip is None:
            self.music.pause()
        else:
            self._set_media(self.music, "_music_path", mclip.source_path)
            self.music_audio.setVolume(min(1.0, mclip.volume))
            if mchanged or force_seek:
                self.music.setPosition(int((mclip.in_point + t - mclip.start_time) * 1000))
            if self.playing and self.music.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self.music.play()
            elif not self.playing:
                self.music.pause()
        self.view.update()

    def _advance(self) -> None:
        if self.mode != "timeline":
            return
        self.t = self._t0 + self._clock.elapsed() / 1000.0
        end = self.duration()
        if self.t >= end:
            self.t = end
            self.pause()
        else:
            self._compose()
        self.time_changed.emit(self.t)

    # ── transport ──
    def play(self) -> None:
        if self.mode == "source":
            if self._source_kind in (ClipType.VIDEO, ClipType.AUDIO):
                self.video.play()
                self.playing = True
                self.state_changed.emit(True)
            return
        if self.duration() <= 0:
            return
        if self.t >= self.duration() - 0.05:
            self.t = 0.0
        self.playing = True
        self._t0 = self.t
        self._clock.restart()
        self._compose(force_seek=True)
        self._tick.start()
        self.state_changed.emit(True)

    def pause(self) -> None:
        was = self.playing
        self.playing = False
        self._tick.stop()
        self.video.pause()
        self.music.pause()
        if was:
            self.state_changed.emit(False)

    def toggle(self) -> None:
        self.pause() if self.playing else self.play()

    # ── source mode (a media-bin item) ──
    def show_source(self, path: str, kind: ClipType) -> None:
        self.pause()
        self.mode = "source"
        self._source_kind = kind
        self._video_clip = None
        self.view.title = None
        self.view.message = ""
        self.view.caption = f"Source · {os.path.basename(path)}"
        if kind == ClipType.IMAGE:
            self.view.set_frame(self.image(path))
            self.source_time_changed.emit(0.0, 0.0)
        else:
            self.view.set_frame(None)
            if kind == ClipType.AUDIO:
                self.view.message = f"♪  {os.path.basename(path)}"
            self._video_path = ""          # force a fresh load
            self._set_media(self.video, "_video_path", path)
            self.video_audio.setVolume(1.0)
            self.video.pause()
        self.view.update()

    def seek_source(self, seconds: float) -> None:
        if self.mode == "source":
            self.video.setPosition(int(seconds * 1000))

    def _on_source_position(self, ms: int) -> None:
        if self.mode == "source":
            self.source_time_changed.emit(ms / 1000.0, self.video.duration() / 1000.0)

    def _on_media_status(self, status) -> None:
        if self.mode == "source" and status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.playing = False
            self.state_changed.emit(False)
