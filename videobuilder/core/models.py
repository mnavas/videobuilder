"""Project data model for the VideoBuilder timeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ClipType(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"
    IMAGE = "image"
    TEXT = "text"


class TrackKind(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"
    TEXT = "text"


@dataclass
class Clip:
    """A single clip placed on a track.

    in_point / out_point are seconds into the source media that bound the
    trimmed region. start_time is where the clip begins on the timeline.
    duration is derived as out_point - in_point, except for TEXT clips
    (no source media) where it's authoritative.
    """

    source_path: str
    clip_type: ClipType
    start_time: float
    in_point: float = 0.0
    out_point: float = 0.0
    text: Optional[str] = None
    volume: float = 1.0            # 0..2 for clips with sound (1 = unchanged)
    title_size: str = "medium"     # titles: small | medium | large
    title_position: str = "bottom"  # titles: top | middle | bottom

    @property
    def duration(self) -> float:
        return max(0.0, self.out_point - self.in_point)

    @property
    def end_time(self) -> float:
        return self.start_time + self.duration

    def to_dict(self) -> dict:
        return {
            "source_path": self.source_path,
            "clip_type": self.clip_type.value,
            "start_time": self.start_time,
            "in_point": self.in_point,
            "out_point": self.out_point,
            "text": self.text,
            "volume": self.volume,
            "title_size": self.title_size,
            "title_position": self.title_position,
        }

    @staticmethod
    def from_dict(data: dict) -> "Clip":
        return Clip(
            source_path=data["source_path"],
            clip_type=ClipType(data["clip_type"]),
            start_time=data["start_time"],
            in_point=data.get("in_point", 0.0),
            out_point=data.get("out_point", 0.0),
            text=data.get("text"),
            volume=data.get("volume", 1.0),
            title_size=data.get("title_size", "medium"),
            title_position=data.get("title_position", "bottom"),
        )


@dataclass
class Track:
    kind: TrackKind
    clips: list[Clip] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"kind": self.kind.value, "clips": [c.to_dict() for c in self.clips]}

    @staticmethod
    def from_dict(data: dict) -> "Track":
        return Track(
            kind=TrackKind(data["kind"]),
            clips=[Clip.from_dict(c) for c in data.get("clips", [])],
        )


# Video formats offered in the app: (key, label, width, height)
FORMATS = [
    ("720p", "Landscape 720p", 1280, 720),
    ("1080p", "Landscape 1080p", 1920, 1080),
    ("vertical", "Vertical 1080×1920 (Reels, TikTok, Shorts)", 1080, 1920),
    ("square", "Square 1080×1080", 1080, 1080),
]

# Title font size as a fraction of the video height (36 px at 720p = medium).
TITLE_SIZES = {"small": 0.035, "medium": 0.05, "large": 0.075}


def format_key(width: int, height: int) -> str:
    for key, _label, w, h in FORMATS:
        if (w, h) == (width, height):
            return key
    return "custom"


@dataclass
class Project:
    name: str = "Untitled Project"
    width: int = 1280
    height: int = 720
    fps: float = 30.0
    tracks: list[Track] = field(default_factory=list)

    def total_duration(self) -> float:
        end = 0.0
        for track in self.tracks:
            for clip in track.clips:
                end = max(end, clip.end_time)
        return end

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "tracks": [t.to_dict() for t in self.tracks],
        }

    @staticmethod
    def from_dict(data: dict) -> "Project":
        return Project(
            name=data.get("name", "Untitled Project"),
            width=data.get("width", 1280),
            height=data.get("height", 720),
            fps=data.get("fps", 30.0),
            tracks=[Track.from_dict(t) for t in data.get("tracks", [])],
        )
