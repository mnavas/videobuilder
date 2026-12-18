"""Export engine: options in the filter graph, and real ffmpeg renders."""
import threading

import pytest

from videobuilder.core.ffmpeg_export import ExportCancelled, _TimelineGraphBuilder, estimate_size_mb, export_timeline
from videobuilder.core.media_probe import probe
from videobuilder.core.models import Clip, ClipType, Project, Track, TrackKind


def _project(media, **kw):
    v = Track(TrackKind.VIDEO, [Clip(str(media / "photo1.jpg"), ClipType.IMAGE, 0, 0, 1.5),
                                Clip(str(media / "photo2.jpg"), ClipType.IMAGE, 1.5, 0, 1.5),
                                # overlaps photo2 by 0.5 s -> crossfade right after a plain cut
                                Clip(str(media / "photo3.jpg"), ClipType.IMAGE, 2.5, 0, 1.5),
                                Clip(str(media / "clip.mp4"), ClipType.VIDEO, 4.0, 0.5, 2.5, volume=0.5)])
    a = Track(TrackKind.AUDIO, [Clip(str(media / "music.mp3"), ClipType.AUDIO, 0, 0, 5, volume=0.3)])
    t = Track(TrackKind.TEXT, [Clip("", ClipType.TEXT, 0.2, 0, 1.5, text="Day 1: 100% fun", title_size="large",
                                    title_position="top")])
    return Project(tracks=[v, a, t], **kw)


def test_round_trip_keeps_new_fields_and_old_files_still_load():
    c = Clip("x.mp4", ClipType.VIDEO, 1, 0, 2, volume=0.4, title_size="small", title_position="middle")
    assert Clip.from_dict(c.to_dict()) == c
    old = {"source_path": "x.jpg", "clip_type": "image", "start_time": 0, "in_point": 0, "out_point": 3}
    back = Clip.from_dict(old)
    assert (back.volume, back.title_size, back.title_position) == (1.0, "medium", "bottom")


def test_graph_has_volume_titles_and_one_time_base(media):
    p = _project(media, width=1080, height=1920)
    b = _TimelineGraphBuilder(p)
    fc = b.build()[1]
    b.cleanup()
    assert fc.count("volume=") == 2                       # the video clip at 50% and the music at 30%
    assert "fontsize=144" in fc and "y=106" in fc         # large, top, scaled to 1920 px height
    assert "expansion=none" in fc
    assert fc.count("settb=AVTB") >= 4


def test_export_with_crossfade_after_cut_and_special_title(media, tmp_path):
    out = tmp_path / "out.mp4"
    export_timeline(_project(media), str(out), quality="small")
    info = probe(str(out))
    assert info.has_video and info.has_audio
    assert info.duration == pytest.approx(6.0, abs=0.2)   # 6.5 s timeline minus the 0.5 s crossfade


def test_cancel_stops_and_removes_partial_file(media, tmp_path):
    out = tmp_path / "cancel.mp4"
    stop = {"v": False}
    threading.Timer(0.2, lambda: stop.update(v=True)).start()
    with pytest.raises(ExportCancelled):
        export_timeline(_project(media, width=1920, height=1080), str(out), should_stop=lambda: stop["v"])
    assert not out.exists()


def test_size_estimate_scales_with_quality_and_resolution():
    hd, small = Project(width=1920, height=1080), Project(width=1280, height=720)
    assert estimate_size_mb(hd, 60, "high") > estimate_size_mb(hd, 60, "standard") > estimate_size_mb(hd, 60, "small")
    assert estimate_size_mb(small, 60) < estimate_size_mb(hd, 60)
