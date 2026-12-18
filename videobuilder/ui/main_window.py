"""VideoBuilder main window: media bin · viewer · inspector, timeline below."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
    QAbstractSpinBox,
)

from ..core.ffmpeg_export import FfmpegNotFoundError, export_timeline, require_ffmpeg
from ..core.models import FORMATS, ClipType, Project, Track, TrackKind
from ..core.project_io import PROJECT_EXTENSION, load_project, save_project
from . import theme
from .add_images_dialog import AddImagesDialog
from .export_dialog import ExportProgressDialog
from .export_settings_dialog import ExportSettingsDialog
from .export_worker import ExportWorker
from .inspector import Inspector
from .media_pool import MEDIA_PATH_ROLE, MEDIA_TYPE_ROLE, MediaPool, classify_extension
from .monitor import MonitorView, Program
from .timeline_widget import TimelineWidget

MAX_RECENT = 8

SHORTCUTS = [
    ("Playback", [("Space", "Play / pause"), ("← / →", "Back / forward 1 second"),
                  ("Shift+← / →", "Back / forward 5 seconds"), ("Home / End", "Jump to start / end")]),
    ("Editing", [("S", "Split the selected clip at the playhead"), ("T", "Add a title at the playhead"),
                 ("Del", "Delete selected clips"), ("Ctrl+A", "Select every clip"),
                 ("Ctrl+Z / Ctrl+Shift+Z", "Undo / redo"), ("Double-click media", "Add it to the end")]),
    ("Timeline", [("Ctrl+scroll", "Zoom"), ("Ctrl+0", "Fit the whole video"),
                  ("Drag a clip over the one before", "Crossfade between them")]),
    ("Project", [("Ctrl+N / Ctrl+O", "New / open project"), ("Ctrl+S / Ctrl+Shift+S", "Save / save as"),
                 ("Ctrl+I", "Import media"), ("Ctrl+E", "Export video"), ("?", "This list")]),
]


def _new_default_project() -> Project:
    return Project(
        tracks=[
            Track(kind=TrackKind.VIDEO),
            Track(kind=TrackKind.AUDIO),
            Track(kind=TrackKind.TEXT),
        ]
    )


class MainWindow(QMainWindow):
    def __init__(self, project: Project | None = None, project_path: str | None = None,
                 settings: QSettings | None = None):
        super().__init__()
        self.settings = settings or QSettings("mnavas", "VideoBuilder")
        self.project = project or _new_default_project()
        self.project_path = project_path
        self._dirty = False
        self._preview_tmp_path: str | None = None
        self.resize(1360, 860)
        self.setAcceptDrops(True)

        root = QWidget(); root.setObjectName("root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(self._build_topbar())

        self.vsplit = QSplitter(Qt.Orientation.Vertical)
        self.vsplit.setHandleWidth(1)
        v.addWidget(self.vsplit, 1)
        self.hsplit = QSplitter(Qt.Orientation.Horizontal)
        self.hsplit.setHandleWidth(1)
        self.vsplit.addWidget(self.hsplit)

        self.hsplit.addWidget(self._build_media_panel())
        self.hsplit.addWidget(self._build_monitor_panel())
        self.timeline: TimelineWidget | None = None
        self.inspector: Inspector | None = None
        self._install_project(self.project)
        self.hsplit.setStretchFactor(0, 0)
        self.hsplit.setStretchFactor(1, 1)
        self.hsplit.setStretchFactor(2, 0)
        self.vsplit.setStretchFactor(0, 1)
        self.vsplit.setStretchFactor(1, 0)
        self._sized = False

        self._build_menus()
        self._build_shortcuts()
        self.statusBar().showMessage("Drop photos, videos and music on the left to begin", 6000)
        self._refresh_title()

    # ── layout ─────────────────────────────────────────────────────────────
    def _build_topbar(self) -> QWidget:
        bar = QFrame(); bar.setObjectName("topbar")
        h = QHBoxLayout(bar); h.setContentsMargins(14, 8, 14, 8); h.setSpacing(8)
        logo = QLabel("🎬  VideoBuilder"); logo.setStyleSheet("font-size: 12pt; font-weight: 700;")
        h.addWidget(logo)
        h.addSpacing(10)
        self.name_label = QLabel(); self.name_label.setObjectName("muted")
        h.addWidget(self.name_label)
        h.addStretch(1)
        self.undo_btn = QPushButton("↶"); self.undo_btn.setObjectName("tool"); self.undo_btn.setToolTip("Undo (Ctrl+Z)")
        self.redo_btn = QPushButton("↷"); self.redo_btn.setObjectName("tool"); self.redo_btn.setToolTip("Redo (Ctrl+Shift+Z)")
        self.undo_btn.clicked.connect(self.undo); self.redo_btn.clicked.connect(self.redo)
        h.addWidget(self.undo_btn); h.addWidget(self.redo_btn)
        h.addSpacing(8)
        self.format_btn = QPushButton(); self.format_btn.setToolTip("Video format (click to change)")
        h.addWidget(self.format_btn)
        render = QPushButton("Render preview")
        render.setToolTip("Render the whole video exactly as it will export, crossfades included, and play it")
        render.clicked.connect(self._preview_full_video)
        h.addWidget(render)
        self.export_btn = QPushButton("Export video  ⤓"); self.export_btn.setObjectName("primary")
        self.export_btn.setToolTip("Save the finished video (Ctrl+E)")
        self.export_btn.clicked.connect(self._export_video)
        h.addWidget(self.export_btn)
        return bar

    def _build_media_panel(self) -> QWidget:
        panel = QFrame(); panel.setObjectName("panel")
        v = QVBoxLayout(panel); v.setContentsMargins(0, 10, 0, 8); v.setSpacing(6)
        head = QHBoxLayout(); head.setContentsMargins(14, 0, 10, 0)
        t = QLabel("MEDIA"); t.setObjectName("section")
        head.addWidget(t); head.addStretch(1)
        imp = QPushButton("＋ Import"); imp.setToolTip("Add photos, videos or music (Ctrl+I)")
        imp.clicked.connect(self._import_media)
        self._add_images_btn = QPushButton("Slideshow…")
        self._add_images_btn.setToolTip("Add a whole folder of photos to the timeline, one after another")
        self._add_images_btn.clicked.connect(self._add_images)
        head.addWidget(imp); head.addWidget(self._add_images_btn)
        v.addLayout(head)
        self.media_pool = MediaPool()
        self.media_pool.currentItemChanged.connect(self._on_pool_selection_changed)
        self.media_pool.add_requested.connect(self._add_entries)
        self.media_pool.message.connect(self.toast)
        self.media_pool.import_requested.connect(self._import_media)
        v.addWidget(self.media_pool, 1)
        hint = QLabel("Double-click or drag onto the timeline"); hint.setObjectName("muted")
        hint.setStyleSheet("font-size: 8.5pt;"); hint.setContentsMargins(14, 0, 0, 0)
        v.addWidget(hint)
        panel.setMinimumWidth(240)
        return panel

    def _build_monitor_panel(self) -> QWidget:
        panel = QFrame(); panel.setObjectName("monitorFrame")
        v = QVBoxLayout(panel); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self.monitor = MonitorView()
        v.addWidget(self.monitor, 1)
        self.program = Program(self.monitor, self)
        self.program.time_changed.connect(self._on_program_time)
        self.program.state_changed.connect(lambda on: self.play_btn.setText("❚❚" if on else "▶"))
        self.program.source_time_changed.connect(self._on_source_time)

        bar = QFrame(); bar.setObjectName("panel")
        h = QHBoxLayout(bar); h.setContentsMargins(14, 8, 14, 8); h.setSpacing(6)
        def tbtn(text, tip, slot):
            b = QPushButton(text); b.setObjectName("tool"); b.setToolTip(tip); b.clicked.connect(slot); h.addWidget(b)
            return b
        tbtn("⏮", "Go to start (Home)", lambda: self.seek(0))
        tbtn("⏪", "Back 1 second (←)", lambda: self.step(-1))
        self.play_btn = QPushButton("▶"); self.play_btn.setObjectName("play")
        self.play_btn.setToolTip("Play / pause (Space)")
        self.play_btn.clicked.connect(self.toggle_play)
        h.addWidget(self.play_btn)
        tbtn("⏩", "Forward 1 second (→)", lambda: self.step(1))
        tbtn("⏭", "Go to end (End)", lambda: self.seek(self.program.duration()))
        h.addSpacing(10)
        self.tc = QLabel("0:00.0 / 0:00.0"); self.tc.setObjectName("timecode")
        h.addWidget(self.tc)
        h.addStretch(1)
        self.back_to_timeline = QPushButton("Back to timeline")
        self.back_to_timeline.setToolTip("Stop previewing the media file and show your video again")
        self.back_to_timeline.clicked.connect(self._show_timeline)
        self.back_to_timeline.hide()
        h.addWidget(self.back_to_timeline)
        v.addWidget(bar)
        return panel

    def _install_project(self, project: Project) -> None:
        """Put a project in the window (start-up, New, Open)."""
        self.project = project
        old = self.timeline
        self.timeline = TimelineWidget(project)
        self.timeline.clip_selected.connect(lambda _c: self._show_timeline())
        self.timeline.selection_changed.connect(self._on_selection)
        self.timeline.project_modified.connect(self._on_modified)
        self.timeline.playhead_changed.connect(self._on_scrub)
        self.timeline.message.connect(self.toast)
        self.timeline.edit_requested.connect(lambda c: self.inspector and self.inspector.show_selection([c]))
        if old is not None:
            self.vsplit.replaceWidget(1, self.timeline)
            old.deleteLater()
        else:
            self.vsplit.addWidget(self.timeline)
        new_inspector = Inspector(self.timeline)
        new_inspector.message.connect(self.toast)
        new_inspector.project_changed.connect(self._on_project_meta)
        new_inspector.setMinimumWidth(250)
        if self.inspector is not None:
            self.hsplit.replaceWidget(2, new_inspector)
            self.inspector.deleteLater()
        else:
            self.hsplit.addWidget(new_inspector)
        self.inspector = new_inspector
        self.program.pause()
        self.program.set_project(project)
        self.program.t = 0.0
        self.program.seek(0.0)
        self._show_timeline()
        self._update_format_button()
        self._update_undo_buttons()

    def _build_menus(self) -> None:
        mb = self.menuBar()
        def act(menu, text, slot, shortcut=None, tip=""):
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            a.triggered.connect(slot)
            a.setStatusTip(tip)
            menu.addAction(a)
            return a
        f = mb.addMenu("&File")
        act(f, "New project", self._new_project, "Ctrl+N")
        act(f, "Open project…", self._open_project, "Ctrl+O")
        self.recent_menu = f.addMenu("Open recent")
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        f.addSeparator()
        act(f, "Save", self._save_project, "Ctrl+S")
        act(f, "Save as…", lambda: self._save_project(save_as=True), "Ctrl+Shift+S")
        f.addSeparator()
        act(f, "Import media…", self._import_media, "Ctrl+I")
        act(f, "Add photo slideshow…", self._add_images)
        f.addSeparator()
        act(f, "Export video…", self._export_video, "Ctrl+E")
        f.addSeparator()
        act(f, "Quit", self.close, "Ctrl+Q")
        e = mb.addMenu("&Edit")
        act(e, "Undo", self.undo, "Ctrl+Z")
        act(e, "Redo", self.redo, "Ctrl+Shift+Z")
        e.addSeparator()
        act(e, "Split at playhead", lambda: self.timeline.split_selected_at_playhead())
        act(e, "Add title at playhead", lambda: self.timeline.add_title_at_playhead())
        act(e, "Delete selected", lambda: self.timeline.delete_selected())
        act(e, "Select all clips", lambda: self.timeline.select_all_clips())
        act(e, "Pack video clips tight", lambda: self.timeline.remove_gaps(TrackKind.VIDEO))
        vm = mb.addMenu("&View")
        act(vm, "Zoom in", lambda: self.timeline.set_zoom(self.timeline.pixels_per_second * 1.25), "Ctrl+=")
        act(vm, "Zoom out", lambda: self.timeline.set_zoom(self.timeline.pixels_per_second / 1.25), "Ctrl+-")
        act(vm, "Fit whole video", lambda: self.timeline.zoom_to_fit(), "Ctrl+0")
        vm.addSeparator()
        act(vm, "Render exact preview", self._preview_full_video, "Ctrl+R")
        hm = mb.addMenu("&Help")
        act(hm, "Keyboard shortcuts", self._show_shortcuts, "F1")

    def _build_shortcuts(self) -> None:
        def sc(key, slot):
            s = QShortcut(QKeySequence(key), self)
            s.activated.connect(lambda: None if self._typing() else slot())
            return s
        sc(Qt.Key.Key_Space, self.toggle_play)
        sc(Qt.Key.Key_Left, lambda: self.step(-1))
        sc(Qt.Key.Key_Right, lambda: self.step(1))
        sc("Shift+Left", lambda: self.step(-5))
        sc("Shift+Right", lambda: self.step(5))
        sc(Qt.Key.Key_Home, lambda: self.seek(0))
        sc(Qt.Key.Key_End, lambda: self.seek(self.program.duration()))
        sc(Qt.Key.Key_S, lambda: self.timeline.split_selected_at_playhead())
        sc(Qt.Key.Key_T, lambda: self.timeline.add_title_at_playhead())
        sc(Qt.Key.Key_Delete, lambda: self.timeline.delete_selected())
        sc(Qt.Key.Key_Backspace, lambda: self.timeline.delete_selected())
        sc("Ctrl+A", lambda: self.timeline.select_all_clips())
        sc("?", self._show_shortcuts)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._sized:
            self._sized = True
            w = self.width()
            self.hsplit.setSizes([310, max(400, w - 310 - 300), 300])
            self.vsplit.setSizes([max(300, self.height() - 300), 270])

    def _typing(self) -> bool:
        w = QApplication.focusWidget()
        return isinstance(w, (QLineEdit, QPlainTextEdit, QAbstractSpinBox))

    # ── feedback ──
    def toast(self, text: str) -> None:
        self.statusBar().showMessage(text, 5000)

    def _refresh_title(self) -> None:
        mark = " •" if self._dirty else ""
        self.setWindowTitle(f"{self.project.name}{mark} — VideoBuilder")
        where = os.path.basename(self.project_path) if self.project_path else "not saved yet"
        self.name_label.setText(f"{self.project.name}{'  ·  edited' if self._dirty else ''}   ({where})")

    def _update_format_button(self) -> None:
        p = self.project
        label = next((lbl.split(" (")[0] for k, lbl, w, h in FORMATS if (w, h) == (p.width, p.height)), "Custom")
        self.format_btn.setText(f"▭  {label} · {p.width}×{p.height}")
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        for key, lbl, w, h in FORMATS:
            a = m.addAction(f"{lbl}  ·  {w}×{h}")
            a.setCheckable(True); a.setChecked((w, h) == (p.width, p.height))
            a.triggered.connect(lambda _=False, ww=w, hh=h: self._set_format(ww, hh))
        self.format_btn.setMenu(m)

    def _set_format(self, w: int, h: int) -> None:
        if (self.project.width, self.project.height) != (w, h):
            self.project.width, self.project.height = w, h
            self.timeline.project_modified.emit()
            self._on_project_meta()
            self.toast(f"Video format is now {w}×{h} · Ctrl+Z to undo")

    def _on_project_meta(self) -> None:
        self.program.set_project(self.project)
        self._update_format_button()
        self._refresh_title()
        if self.inspector and not self.inspector.clips:
            self.inspector.show_selection([])

    def _update_undo_buttons(self) -> None:
        tl = self.timeline
        self.undo_btn.setEnabled(tl._undo_index > 0)
        self.redo_btn.setEnabled(tl._undo_index < len(tl._undo_stack) - 1)

    # ── model changes ──
    def _on_modified(self) -> None:
        self._dirty = True
        self._refresh_title()
        self._update_undo_buttons()
        if not self.program.playing and self.program.mode == "timeline":
            self.program.seek(self.program.t)
        self._update_timecode()

    def _on_selection(self, clips: list) -> None:
        if self.inspector:
            self.inspector.show_selection(clips)

    def undo(self) -> None:
        self.timeline.undo()
        self._after_history()

    def redo(self) -> None:
        self.timeline.redo()
        self._after_history()

    def _after_history(self) -> None:
        self.inspector.refresh()
        self._on_project_meta()
        self._update_undo_buttons()

    # ── playback ──
    def toggle_play(self) -> None:
        self.program.toggle()

    def seek(self, t: float) -> None:
        self._show_timeline()
        self.program.seek(min(max(0.0, t), max(self.program.duration(), 0.0)))

    def step(self, seconds: float) -> None:
        if self.program.mode == "source":
            self.program.seek_source(max(0.0, self.program.video.position() / 1000 + seconds))
            return
        self.seek(self.program.t + seconds)

    def _on_scrub(self, t: float) -> None:
        self.back_to_timeline.hide()
        self.program.seek(t)

    def _on_program_time(self, t: float) -> None:
        self.timeline.set_playhead(t, follow=self.program.playing)
        self._update_timecode()

    def _update_timecode(self) -> None:
        if self.program.mode == "timeline":
            self.tc.setText(f"{theme.fmt_time(self.program.t, True)} / {theme.fmt_time(self.program.duration(), True)}")

    def _on_source_time(self, pos: float, dur: float) -> None:
        self.tc.setText(f"{theme.fmt_time(pos, True)} / {theme.fmt_time(dur, True)}")

    def _show_timeline(self) -> None:
        self.back_to_timeline.hide()
        if self.program.mode != "timeline":
            self.program.show_timeline()
        self._update_timecode()

    def _on_pool_selection_changed(self, current, _previous) -> None:
        if current is None:
            return
        self.program.show_source(current.data(MEDIA_PATH_ROLE), ClipType(current.data(MEDIA_TYPE_ROLE)))
        self.back_to_timeline.show()
        self.tc.setText("Source preview")

    # ── adding media ──
    def _import_media(self) -> None:
        self.media_pool.import_files_dialog()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile()]
        projects = [p for p in paths if p.endswith(PROJECT_EXTENSION)]
        if projects:
            self._open_path(projects[0])
            return
        self.media_pool.import_paths(paths)

    def _add_entries(self, entries: list) -> None:
        images = [e for e in entries if e[1] == ClipType.IMAGE]
        self.timeline.add_clips_sequence(entries, float(self.settings.value("seconds_per_photo", 3.0)),
                                         thumbnail_lookup=self.media_pool.icon_for_path)
        n = len(entries)
        extra = f" (photos {float(self.settings.value('seconds_per_photo', 3.0)):g} s each)" if images else ""
        self.toast(f"Added {n} clip{'s' if n != 1 else ''} to the end of the timeline{extra} · Ctrl+Z to undo")

    def _add_selected_to_timeline(self) -> None:   # kept for scripts/tests
        self.media_pool.request_add_selected()

    def _add_images(self) -> None:
        dialog = AddImagesDialog(self)
        if dialog.exec() != AddImagesDialog.DialogCode.Accepted or not dialog.image_paths:
            return
        self.settings.setValue("seconds_per_photo", dialog.seconds_per_image)

        def after_import() -> None:
            self._add_images_btn.setEnabled(True)
            self._add_images_btn.setText("Slideshow…")
            if dialog.arrange_sequentially:
                self.timeline.add_image_sequence(
                    dialog.image_paths, dialog.seconds_per_image, thumbnail_lookup=self.media_pool.icon_for_path
                )
                self.toast(f"Added a slideshow of {len(dialog.image_paths)} photos · Ctrl+Z to undo")

        self._add_images_btn.setEnabled(False)
        self._add_images_btn.setText(f"Importing {len(dialog.image_paths)}…")
        self.media_pool.import_images_async(dialog.image_paths, on_finished=after_import)

    # ── projects ──
    def _confirm_discard(self) -> bool:
        if not self._dirty:
            return True
        choice = QMessageBox.question(
            self, "Unsaved changes", f"Save the changes to “{self.project.name}” first?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save)
        if choice == QMessageBox.StandardButton.Cancel:
            return False
        if choice == QMessageBox.StandardButton.Save:
            self._save_project()
            return not self._dirty
        return True

    def _new_project(self) -> None:
        if not self._confirm_discard():
            return
        self.project_path = None
        self.media_pool.clear()
        self._install_project(_new_default_project())
        self._dirty = False
        self._refresh_title()
        self.toast("New project")

    def _open_project(self) -> None:
        if not self._confirm_discard():
            return
        start = self.settings.value("project_dir", os.path.expanduser("~"))
        path, _ = QFileDialog.getOpenFileName(self, "Open project", start, f"VideoBuilder project (*{PROJECT_EXTENSION})")
        if path:
            self._open_path(path, confirmed=True)

    def _open_path(self, path: str, confirmed: bool = False) -> None:
        if not confirmed and not self._confirm_discard():
            return
        try:
            project = load_project(path)
        except Exception as exc:
            QMessageBox.critical(self, "Couldn't open the project", f"{os.path.basename(path)}\n\n{exc}")
            return
        self.project_path = path
        self.media_pool.clear()
        self._install_project(project)
        used = []
        for t in project.tracks:
            for c in t.clips:
                if c.source_path and c.source_path not in used:
                    used.append(c.source_path)
        missing = [p for p in used if not os.path.exists(p)]
        self.media_pool.import_paths([p for p in used if os.path.exists(p)])
        self._dirty = False
        self._refresh_title()
        self._remember(path)
        self.timeline.zoom_to_fit()
        if missing:
            self.toast(f"Opened {os.path.basename(path)} · {len(missing)} media file(s) are missing")
        else:
            self.toast(f"Opened {os.path.basename(path)}")

    def _remember(self, path: str) -> None:
        recent = [p for p in (self.settings.value("recent", []) or []) if p != path]
        self.settings.setValue("recent", [path] + recent[: MAX_RECENT - 1])
        self.settings.setValue("project_dir", os.path.dirname(path))

    def _fill_recent(self) -> None:
        self.recent_menu.clear()
        recent = self.settings.value("recent", []) or []
        if isinstance(recent, str):
            recent = [recent]
        if not recent:
            a = self.recent_menu.addAction("No recent projects"); a.setEnabled(False)
            return
        for p in recent:
            a = self.recent_menu.addAction(os.path.basename(p))
            a.setToolTip(p)
            a.setEnabled(os.path.exists(p))
            a.triggered.connect(lambda _=False, pp=p: self._open_path(pp))

    def _save_project(self, save_as: bool = False) -> None:
        path = self.project_path
        if not path or save_as:
            start = os.path.join(self.settings.value("project_dir", os.path.expanduser("~")),
                                 f"{self.project.name}{PROJECT_EXTENSION}")
            path, _ = QFileDialog.getSaveFileName(self, "Save project", start, f"VideoBuilder project (*{PROJECT_EXTENSION})")
            if not path:
                return
            if not path.endswith(PROJECT_EXTENSION):
                path += PROJECT_EXTENSION
        try:
            save_project(self.project, path)
        except Exception as exc:
            QMessageBox.critical(self, "Couldn't save the project", str(exc))
            return
        self.project_path = path
        self._dirty = False
        self._refresh_title()
        self._remember(path)
        self.toast(f"Saved {os.path.basename(path)}")

    # ── render / export ──
    def _has_clips(self, verb: str) -> bool:
        if any(track.clips for track in self.project.tracks):
            return True
        self.toast(f"Add some photos, videos or music to the timeline before you {verb}")
        return False

    def _preview_full_video(self) -> None:
        if not self._has_clips("render a preview"):
            return
        try:
            require_ffmpeg()
        except FfmpegNotFoundError as exc:
            QMessageBox.critical(self, "ffmpeg not found", str(exc))
            return
        self._cleanup_preview_tmp_file()
        fd, tmp_path = tempfile.mkstemp(suffix=".mp4", prefix="videobuilder_preview_")
        os.close(fd)
        self._preview_tmp_path = tmp_path
        self.program.pause()
        worker = ExportWorker(export_timeline, project=self.project, output_path=tmp_path, quality="small")
        dialog = ExportProgressDialog(worker, title="Rendering preview…", parent=self)
        if dialog.run():
            self.program.show_source(tmp_path, ClipType.VIDEO)
            self.monitor.caption = "Rendered preview"
            self.back_to_timeline.show()
            self.program.play()

    def _cleanup_preview_tmp_file(self) -> None:
        if self._preview_tmp_path and os.path.exists(self._preview_tmp_path):
            try:
                os.remove(self._preview_tmp_path)
            except OSError:
                pass
        self._preview_tmp_path = None

    def _export_video(self) -> None:
        if not self._has_clips("export"):
            return
        try:
            require_ffmpeg()
        except FfmpegNotFoundError as exc:
            QMessageBox.critical(self, "ffmpeg not found", str(exc))
            return
        self.program.pause()
        dlg = ExportSettingsDialog(self.project, self.timeline.export_duration(), self.settings, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        w, h = dlg.chosen_size()
        if (w, h) != (self.project.width, self.project.height):
            self._set_format(w, h)
        out = dlg.output_path
        worker = ExportWorker(export_timeline, project=self.project, output_path=out, quality=dlg.quality)
        progress = ExportProgressDialog(worker, title="Exporting video…", parent=self)
        if progress.run():
            self._export_done(out)
        elif progress.cancelled:
            self.toast("Export cancelled")

    def _export_done(self, path: str) -> None:
        size = os.path.getsize(path) / 1e6 if os.path.exists(path) else 0
        box = QMessageBox(self)
        box.setWindowTitle("Export finished")
        box.setText(f"<b>Your video is ready.</b><br>{os.path.basename(path)} · {size:.1f} MB")
        play = box.addButton("Play it", QMessageBox.ButtonRole.ActionRole)
        folder = box.addButton("Show in folder", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Close", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is play:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        elif box.clickedButton() is folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
        self.toast(f"Exported {os.path.basename(path)} ({size:.1f} MB)")

    def _show_shortcuts(self) -> None:
        dlg = QDialog(self); dlg.setWindowTitle("Keyboard shortcuts"); dlg.setMinimumWidth(460)
        v = QVBoxLayout(dlg); v.setContentsMargins(22, 18, 22, 18)
        rows = []
        for group, items in SHORTCUTS:
            rows.append(f"<tr><td colspan=2 style='padding-top:10px; color:{theme.MUTED}; font-weight:700'>{group.upper()}</td></tr>")
            for k, d in items:
                rows.append(f"<tr><td style='padding:3px 18px 3px 0'><b>{k}</b></td><td>{d}</td></tr>")
        lbl = QLabel("<table>" + "".join(rows) + "</table>"); lbl.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(lbl)
        close = QPushButton("Close"); close.clicked.connect(dlg.accept)
        v.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        dlg.exec()

    def closeEvent(self, event) -> None:
        if not self._confirm_discard():
            event.ignore()
            return
        self.program.pause()
        self._cleanup_preview_tmp_file()
        super().closeEvent(event)
