"""Right-hand panel: edit whatever is selected (one clip, several, or the project)."""
from __future__ import annotations

import os
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QVBoxLayout,
                               QWidget)

from ..core.models import FORMATS, Clip, ClipType, TrackKind, format_key
from . import theme

if TYPE_CHECKING:
    from .timeline_widget import TimelineWidget

KIND_LABEL = {ClipType.VIDEO: "VIDEO", ClipType.IMAGE: "PHOTO", ClipType.AUDIO: "MUSIC", ClipType.TEXT: "TITLE"}
KIND_COLOUR = {ClipType.VIDEO: theme.VIDEO_COLOR, ClipType.IMAGE: theme.IMAGE_COLOR,
               ClipType.AUDIO: theme.AUDIO_COLOR, ClipType.TEXT: theme.TITLE_COLOR}


def _spin(lo: float, hi: float, step: float = 0.5, suffix: str = " s", decimals: int = 1) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi); s.setSingleStep(step); s.setDecimals(decimals); s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    return s


def _row(label: str, widget: QWidget, hint: str = "") -> QWidget:
    w = QWidget()
    v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(4)
    lbl = QLabel(label); lbl.setObjectName("muted")
    v.addWidget(lbl)
    v.addWidget(widget)
    if hint:
        h = QLabel(hint); h.setObjectName("muted"); h.setWordWrap(True)
        h.setStyleSheet("font-size: 8.5pt;")
        v.addWidget(h)
    return w


def _segmented(options: list[tuple[str, str]], current: str, on_pick) -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4)
    group = QButtonGroup(w)
    for key, label in options:
        b = QPushButton(label); b.setCheckable(True); b.setChecked(key == current)
        b.clicked.connect(lambda _=False, k=key: on_pick(k))
        group.addButton(b)
        h.addWidget(b)
    w._group = group  # keep alive
    return w


class Inspector(QFrame):
    """Edits clips in place and tells the timeline, which records undo."""

    project_changed = Signal()     # name/format edited
    message = Signal(str)

    def __init__(self, timeline: "TimelineWidget", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("panel")
        self.timeline = timeline
        self.clips: list[Clip] = []
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        head = QLabel("INSPECTOR"); head.setObjectName("section")
        head.setContentsMargins(16, 12, 16, 6)
        outer.addWidget(head)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll, 1)
        self._text_timer = QTimer(self); self._text_timer.setSingleShot(True); self._text_timer.setInterval(400)
        self._text_timer.timeout.connect(self._commit_text)
        self._pending_text: Optional[tuple[Clip, str]] = None
        self.show_selection([])

    # ── building ──
    def _page(self) -> QVBoxLayout:
        self._commit_text()
        page = QWidget()
        v = QVBoxLayout(page); v.setContentsMargins(16, 4, 16, 16); v.setSpacing(14)
        self.scroll.setWidget(page)
        return v

    def show_selection(self, clips: list[Clip]) -> None:
        self.clips = list(clips)
        if not clips:
            self._project_page()
        elif len(clips) == 1:
            self._clip_page(clips[0])
        else:
            self._multi_page(clips)

    def refresh(self) -> None:
        live = {id(c) for t in self.timeline.project.tracks for c in t.clips}
        self.show_selection([c for c in self.clips if id(c) in live])

    def _changed(self, rebuild: bool = True) -> None:
        if rebuild:
            self.timeline.rebuild()
        self.timeline.project_modified.emit()

    # ── project ──
    def _project_page(self) -> None:
        v = self._page()
        p = self.timeline.project
        title = QLabel("Project"); title.setStyleSheet("font-size: 13pt; font-weight: 700;")
        v.addWidget(title)
        name = QLineEdit(p.name)
        name.editingFinished.connect(lambda: self._rename(name.text()))
        v.addWidget(_row("Name", name))
        fmt = QComboBox()
        for key, label, w, h in FORMATS:
            fmt.addItem(label, key)
        key = format_key(p.width, p.height)
        if key == "custom":
            fmt.addItem(f"Custom {p.width}×{p.height}", "custom")
        fmt.setCurrentIndex(max(0, fmt.findData(key)))
        fmt.currentIndexChanged.connect(lambda: self._set_format(fmt.currentData()))
        v.addWidget(_row("Video format", fmt, "Photos and videos are fitted inside with black bars where the shape differs."))
        clips = [c for t in p.tracks for c in t.clips]
        counts = {k: sum(1 for c in clips if c.clip_type == k) for k in ClipType}
        bits = [f"{counts[ClipType.VIDEO]} videos", f"{counts[ClipType.IMAGE]} photos",
                f"{counts[ClipType.AUDIO]} music", f"{counts[ClipType.TEXT]} titles"]
        length = self.timeline.export_duration()
        stats = QLabel(f"<b>{theme.fmt_time(length)}</b> long<br>" + " · ".join(bits))
        stats.setObjectName("muted"); stats.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(stats)
        tips = QLabel(
            "<b>Tips</b><br>"
            "• Drag media onto the timeline, or double-click it to add at the end.<br>"
            "• Drag a clip over the one before it to crossfade.<br>"
            "• <b>S</b> splits at the playhead, <b>T</b> adds a title there.<br>"
            "• <b>Space</b> plays, <b>←/→</b> step, <b>Home/End</b> jump.<br>"
            "• Click a clip to edit it here.")
        tips.setTextFormat(Qt.TextFormat.RichText); tips.setWordWrap(True)
        tips.setStyleSheet(f"background: {theme.CARD}; border-radius: 8px; padding: 10px; color: {theme.MUTED};")
        v.addWidget(tips)
        v.addStretch(1)

    def _rename(self, text: str) -> None:
        text = text.strip() or "Untitled Project"
        if text != self.timeline.project.name:
            self.timeline.project.name = text
            self._changed(rebuild=False)
            self.project_changed.emit()

    def _set_format(self, key: str) -> None:
        for k, _label, w, h in FORMATS:
            if k == key:
                p = self.timeline.project
                if (p.width, p.height) != (w, h):
                    p.width, p.height = w, h
                    self._changed(rebuild=False)
                    self.project_changed.emit()
                    self.message.emit(f"Video format: {w}×{h}")

    # ── one clip ──
    def _clip_page(self, clip: Clip) -> None:
        v = self._page()
        colour = KIND_COLOUR[clip.clip_type].name()
        head = QHBoxLayout(); head.setSpacing(8)
        badge = QLabel(KIND_LABEL[clip.clip_type])
        badge.setStyleSheet(f"background: {colour}; color: white; border-radius: 4px; padding: 1px 6px;"
                            " font-size: 8pt; font-weight: 700;")
        head.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        name = (clip.text or "Title").splitlines()[0] if clip.clip_type == ClipType.TEXT else os.path.basename(clip.source_path)
        title = QLabel(name); title.setStyleSheet("font-size: 12pt; font-weight: 700;")
        title.setWordWrap(True)
        head.addWidget(title, 1)
        v.addLayout(head)
        where = QLabel(f"On the timeline {theme.fmt_time(clip.start_time, True)} → {theme.fmt_time(clip.end_time, True)}")
        where.setObjectName("muted")
        v.addWidget(where)

        if clip.clip_type == ClipType.TEXT:
            text = QPlainTextEdit(clip.text or "")
            text.setFixedHeight(70)
            text.textChanged.connect(lambda: self._queue_text(clip, text.toPlainText()))
            v.addWidget(_row("Text", text))
            v.addWidget(_row("Size", _segmented([("small", "Small"), ("medium", "Medium"), ("large", "Large")],
                                                clip.title_size, lambda k: self._set(clip, "title_size", k))))
            v.addWidget(_row("Position", _segmented([("top", "Top"), ("middle", "Middle"), ("bottom", "Bottom")],
                                                    clip.title_position, lambda k: self._set(clip, "title_position", k))))

        limit = self.timeline.source_duration_limit(clip)
        length = _spin(0.1, max(0.1, (limit - clip.in_point) if limit else 600.0))
        length.setValue(clip.duration)
        length.valueChanged.connect(lambda val: self._set_length(clip, val))
        hint = f"The file is {theme.fmt_time(limit, True)} long." if limit else ""
        v.addWidget(_row("Length on the timeline", length, hint))

        if limit:
            start = _spin(0.0, max(0.0, limit - 0.1))
            start.setValue(clip.in_point)
            start.valueChanged.connect(lambda val: self._set_in(clip, val))
            v.addWidget(_row("Start from (in the file)", start, "Skip the beginning of the file. You can also drag the clip's left edge."))

        if clip.clip_type in (ClipType.VIDEO, ClipType.AUDIO):
            vol = QSlider(Qt.Orientation.Horizontal); vol.setRange(0, 200); vol.setValue(round(clip.volume * 100))
            val = QLabel(f"{round(clip.volume * 100)}%"); val.setFixedWidth(42)
            vol.valueChanged.connect(lambda x: val.setText(f"{x}%"))
            vol.sliderReleased.connect(lambda: self._set(clip, "volume", vol.value() / 100))
            vol.valueChanged.connect(lambda x: None if vol.isSliderDown() else self._set(clip, "volume", x / 100))
            row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(vol, 1); h.addWidget(val)
            mute = QPushButton("Mute" if clip.volume > 0 else "Unmute"); mute.setObjectName("tool")
            mute.clicked.connect(lambda: self._set(clip, "volume", 0.0 if clip.volume > 0 else 1.0, refresh=True))
            h.addWidget(mute)
            v.addWidget(_row("Volume", row, "100% = as recorded."))

        prev = self._previous(clip)
        if clip.clip_type in (ClipType.VIDEO, ClipType.IMAGE) and prev is not None:
            fade = _spin(0.0, max(0.0, min(prev.duration, clip.duration) * 0.9), 0.25, " s", 2)
            fade.setValue(max(0.0, prev.end_time - clip.start_time))
            fade.valueChanged.connect(lambda val: self._set_crossfade(clip, prev, val))
            v.addWidget(_row("Crossfade from the clip before", fade,
                             "0 = a straight cut. Later clips move to keep their spacing."))

        btns = QHBoxLayout(); btns.setSpacing(6)
        split = QPushButton("Split at playhead  S"); split.clicked.connect(self.timeline.split_selected_at_playhead)
        delete = QPushButton("Delete  Del"); delete.setObjectName("danger"); delete.clicked.connect(self.timeline.delete_selected)
        btns.addWidget(split); btns.addWidget(delete)
        v.addLayout(btns)
        v.addStretch(1)

    def _previous(self, clip: Clip) -> Optional[Clip]:
        track = self.timeline._track_of(clip)
        if track is None or track.kind != TrackKind.VIDEO:
            return None
        before = [c for c in track.clips if c is not clip and c.start_time < clip.start_time]
        return max(before, key=lambda c: c.start_time) if before else None

    def _set(self, clip: Clip, attr: str, value, refresh: bool = False) -> None:
        if getattr(clip, attr) != value:
            setattr(clip, attr, value)
            self._changed()
            if refresh:
                self.show_selection(self.clips)

    def _queue_text(self, clip: Clip, text: str) -> None:
        self._pending_text = (clip, text)
        self._text_timer.start()

    def _commit_text(self) -> None:
        if self._pending_text:
            clip, text = self._pending_text
            self._pending_text = None
            text = text.strip()
            if text and text != clip.text:
                clip.text = text
                self._changed()

    def _set_length(self, clip: Clip, seconds: float) -> None:
        if abs(clip.duration - seconds) > 1e-6:
            clip.out_point = clip.in_point + seconds
            self._changed()

    def _set_in(self, clip: Clip, seconds: float) -> None:
        limit = self.timeline.source_duration_limit(clip)
        dur = clip.duration
        clip.in_point = seconds
        clip.out_point = min(limit, seconds + dur) if limit else seconds + dur
        self._changed()

    def _set_crossfade(self, clip: Clip, prev: Clip, seconds: float) -> None:
        track = self.timeline._track_of(clip)
        new_start = max(0.0, prev.end_time - seconds)
        delta = new_start - clip.start_time
        if abs(delta) < 1e-6:
            return
        old = clip.start_time
        for c in track.clips:
            if c is clip or c.start_time > old:
                c.start_time = max(0.0, c.start_time + delta)
        self._changed()

    # ── several clips ──
    def _multi_page(self, clips: list[Clip]) -> None:
        v = self._page()
        title = QLabel(f"{len(clips)} clips selected"); title.setStyleSheet("font-size: 13pt; font-weight: 700;")
        v.addWidget(title)
        total = sum(c.duration for c in clips)
        info = QLabel(f"{theme.fmt_time(total, True)} in total"); info.setObjectName("muted")
        v.addWidget(info)
        length = _spin(0.1, 600.0)
        durs = {round(c.duration, 2) for c in clips}
        length.setValue(durs.pop() if len(durs) == 1 else 3.0)
        apply = QPushButton("Apply to all"); apply.setObjectName("primary")
        apply.clicked.connect(lambda: self._set_all_lengths(length.value()))
        row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(length, 1); h.addWidget(apply)
        v.addWidget(_row("Length of each", row, "Videos and music can't be longer than their file."))
        pack = QPushButton("Pack clips tight (no gaps)")
        pack.setToolTip("Put every video-track clip back to back, removing gaps and crossfades")
        pack.clicked.connect(lambda: self.timeline.remove_gaps(TrackKind.VIDEO))
        v.addWidget(pack)
        delete = QPushButton(f"Delete {len(clips)} clips  Del"); delete.setObjectName("danger")
        delete.clicked.connect(self.timeline.delete_selected)
        v.addWidget(delete)
        v.addStretch(1)

    def _set_all_lengths(self, seconds: float) -> None:
        self.timeline.set_duration_for_selected(seconds)
        self.message.emit(f"Set {len(self.clips)} clips to {seconds:g} s · Ctrl+Z to undo")
