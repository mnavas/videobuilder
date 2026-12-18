"""The redesigned window, driven offscreen."""
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from videobuilder.core.models import ClipType, TrackKind


@pytest.fixture
def win(qapp, tmp_path):
    from videobuilder.ui.main_window import MainWindow
    settings = QSettings(str(tmp_path / "vb.ini"), QSettings.Format.IniFormat)
    w = MainWindow(settings=settings)
    w.resize(1360, 860)
    w.show()
    qapp.processEvents()
    yield w
    w._dirty = False
    w.close()


def _wait(qapp, cond, ms=5000):
    import time
    end = time.time() + ms / 1000
    while not cond() and time.time() < end:
        qapp.processEvents()
        time.sleep(0.02)
    return cond()


def _video(w):
    return w.project.tracks[w.timeline._track_index_for_kind(TrackKind.VIDEO)]


def test_import_folder_and_add_by_double_click(win, qapp, media):
    win.media_pool.import_paths([str(media)])
    assert _wait(qapp, lambda: win.media_pool.count() == 5)
    win.settings.setValue("seconds_per_photo", 2.0)
    win._add_entries([(str(media / "photo1.jpg"), ClipType.IMAGE), (str(media / "clip.mp4"), ClipType.VIDEO),
                      (str(media / "music.mp3"), ClipType.AUDIO)])
    clips = _video(win).clips
    assert [c.clip_type for c in clips] == [ClipType.IMAGE, ClipType.VIDEO]
    assert clips[0].duration == 2.0 and clips[1].start_time == 2.0
    assert win._dirty and "Added 3 clips" in win.statusBar().currentMessage()


def test_inspector_crossfade_ripples_later_clips(win, qapp, media):
    win._add_entries([(str(media / f"photo{i}.jpg"), ClipType.IMAGE) for i in (1, 2, 3)])
    a, b, c = _video(win).clips
    win.timeline.select_clips([b])
    assert win.inspector.clips == [b]
    win.inspector._set_crossfade(b, a, 1.0)
    assert b.start_time == pytest.approx(a.end_time - 1.0)
    assert c.start_time == pytest.approx(b.end_time)      # moved along, spacing kept
    assert win.timeline.crossfade_in(b) == pytest.approx(1.0)
    win.undo()
    assert _video(win).clips[1].start_time == pytest.approx(3.0)


def test_title_at_playhead_and_inspector_edits(win, qapp):
    win.timeline.set_playhead(2.0)
    win.timeline.add_title_at_playhead()
    title = win.project.tracks[win.timeline._track_index_for_kind(TrackKind.TEXT)].clips[0]
    assert title.start_time == 2.0 and title.text == "Your title"
    assert win.inspector.clips == [title]
    win.inspector._queue_text(title, "Hello: world")
    win.inspector._commit_text()
    win.inspector._set(title, "title_position", "top")
    assert (title.text, title.title_position) == ("Hello: world", "top")


def test_live_viewer_follows_timeline(win, qapp, media):
    win._add_entries([(str(media / "photo1.jpg"), ClipType.IMAGE), (str(media / "photo2.jpg"), ClipType.IMAGE)])
    win.seek(4.5)
    assert win.program.t == 4.5 and win.timeline.playhead_time == 4.5
    assert win.program._video_clip is _video(win).clips[1]
    assert win.monitor.frame is not None
    win.toggle_play()
    assert _wait(qapp, lambda: win.program.t >= 5.2, 3000)
    win.toggle_play()
    assert not win.program.playing


def test_split_delete_and_messages(win, qapp, media):
    win._add_entries([(str(media / "clip.mp4"), ClipType.VIDEO)])
    clip = _video(win).clips[0]
    win.timeline.split_selected_at_playhead()
    assert "Select a clip" in win.statusBar().currentMessage()
    win.timeline.select_clips([clip])
    win.timeline.set_playhead(1.0)
    win.timeline.split_selected_at_playhead()
    assert len(_video(win).clips) == 2
    win.timeline.select_all_clips()
    win.timeline.delete_selected()
    assert not _video(win).clips and "Deleted 2 clips" in win.statusBar().currentMessage()


def test_save_open_and_new_stay_in_one_window(win, qapp, media, tmp_path):
    win._add_entries([(str(media / "photo1.jpg"), ClipType.IMAGE)])
    path = str(tmp_path / "trip.vbproj.json")
    win.project_path = path
    win._save_project()
    assert not win._dirty and "Saved" in win.statusBar().currentMessage()
    win._new_project()
    assert not any(t.clips for t in win.project.tracks) and win.project_path is None
    win._open_path(path)
    assert len(_video(win).clips) == 1 and win.project_path == path
    assert _wait(qapp, lambda: win.media_pool.count() == 1)
    assert win.settings.value("recent")[0] == path


def test_format_change_reshapes_viewer_and_is_undoable(win, qapp):
    win._set_format(1080, 1920)
    assert (win.project.width, win.project.height) == (1080, 1920)
    assert win.monitor.aspect == pytest.approx(1080 / 1920)
    win.undo()
    assert (win.project.width, win.project.height) == (1280, 720)


def test_export_dialog_estimates(qapp, tmp_path):
    from videobuilder.core.models import Project
    from videobuilder.ui.export_settings_dialog import ExportSettingsDialog
    s = QSettings(str(tmp_path / "e.ini"), QSettings.Format.IniFormat)
    dlg = ExportSettingsDialog(Project(name="Trip"), 90.0, s)
    assert dlg.output_path.endswith("Trip.mp4")
    assert "1:30.0" in dlg.summary.text() and "MB" in dlg.summary.text()
    dlg.fmt.setCurrentIndex(dlg.fmt.findData("vertical"))
    assert dlg.chosen_size() == (1080, 1920)
