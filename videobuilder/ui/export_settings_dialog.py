"""Export: choose shape, quality and where to save, with length and size shown up front."""
from __future__ import annotations

import os

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QVBoxLayout)

from ..core.ffmpeg_export import estimate_size_mb
from ..core.models import FORMATS, Project, format_key
from . import theme

QUALITIES = [("small", "Smaller file", "For sharing in chats; visibly softer"),
             ("standard", "Standard", "Good for YouTube and social media"),
             ("high", "High", "Best quality, about twice the size")]


class ExportSettingsDialog(QDialog):
    def __init__(self, project: Project, duration: float, settings: QSettings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export video")
        self.setMinimumWidth(520)
        self.project, self.duration, self.settings = project, duration, settings
        v = QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 16); v.setSpacing(12)
        head = QLabel("Export video"); head.setStyleSheet("font-size: 14pt; font-weight: 700;")
        v.addWidget(head)

        v.addWidget(self._label("Format"))
        self.fmt = QComboBox()
        for key, label, w, h in FORMATS:
            self.fmt.addItem(f"{label}  ·  {w}×{h}", key)
        cur = format_key(project.width, project.height)
        if cur == "custom":
            self.fmt.addItem(f"Custom  ·  {project.width}×{project.height}", "custom")
        self.fmt.setCurrentIndex(max(0, self.fmt.findData(cur)))
        self.fmt.currentIndexChanged.connect(self._update)
        v.addWidget(self.fmt)

        v.addWidget(self._label("Quality"))
        row = QHBoxLayout(); row.setSpacing(6)
        self.quality = settings.value("export_quality", "standard")
        self.q_group = QButtonGroup(self)
        for key, label, tip in QUALITIES:
            b = QPushButton(label); b.setCheckable(True); b.setToolTip(tip)
            b.setChecked(key == self.quality)
            b.clicked.connect(lambda _=False, k=key: self._set_quality(k))
            self.q_group.addButton(b)
            row.addWidget(b)
        v.addLayout(row)
        self.q_hint = QLabel(); self.q_hint.setObjectName("muted")
        v.addWidget(self.q_hint)

        v.addWidget(self._label("Save as"))
        row2 = QHBoxLayout(); row2.setSpacing(6)
        folder = settings.value("export_dir", os.path.expanduser("~/Videos") if os.path.isdir(os.path.expanduser("~/Videos")) else os.path.expanduser("~"))
        safe = "".join(ch for ch in project.name if ch not in '/\\:*?"<>|').strip() or "video"
        self.path = QLineEdit(os.path.join(folder, f"{safe}.mp4"))
        browse = QPushButton("Browse…"); browse.clicked.connect(self._browse)
        row2.addWidget(self.path, 1); row2.addWidget(browse)
        v.addLayout(row2)

        self.summary = QLabel()
        self.summary.setStyleSheet(f"background: {theme.CARD}; border-radius: 8px; padding: 10px 12px;")
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(self.summary)

        bb = QDialogButtonBox()
        self.ok = bb.addButton("Export", QDialogButtonBox.ButtonRole.AcceptRole)
        self.ok.setObjectName("primary")
        bb.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        bb.accepted.connect(self._accept); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._update()

    def _label(self, text: str) -> QLabel:
        lbl = QLabel(text); lbl.setObjectName("muted"); return lbl

    def _set_quality(self, key: str) -> None:
        self.quality = key
        self._update()

    def chosen_size(self) -> tuple[int, int]:
        key = self.fmt.currentData()
        for k, _label, w, h in FORMATS:
            if k == key:
                return w, h
        return self.project.width, self.project.height

    def _update(self) -> None:
        w, h = self.chosen_size()
        probe = Project(width=w, height=h)
        mb = estimate_size_mb(probe, self.duration, self.quality)
        self.q_hint.setText(next(t for k, _l, t in QUALITIES if k == self.quality))
        size = f"about {mb:.0f} MB" if mb >= 1 else "under 1 MB"
        self.summary.setText(f"<b>{theme.fmt_time(self.duration, True)}</b> long · {w}×{h} · "
                             f"{self.project.fps:g} fps · MP4 (H.264 + AAC) · <b>{size}</b>"
                             f"<br><span style='color:{theme.MUTED}'>The size is an estimate; busy footage makes bigger files.</span>")

    def _browse(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export video", self.path.text(), "MP4 video (*.mp4)")
        if path:
            if not path.lower().endswith(".mp4"):
                path += ".mp4"
            self.path.setText(path)

    def _accept(self) -> None:
        path = self.path.text().strip()
        if not path:
            return
        if not path.lower().endswith(".mp4"):
            path += ".mp4"
            self.path.setText(path)
        folder = os.path.dirname(path) or "."
        if not os.path.isdir(folder):
            self.summary.setText(f"<span style='color:{theme.DANGER}'>That folder doesn't exist: {folder}</span>")
            return
        if os.path.exists(path):
            from PySide6.QtWidgets import QMessageBox
            if QMessageBox.question(self, "Replace file?", f"{os.path.basename(path)} already exists. Replace it?") \
                    != QMessageBox.StandardButton.Yes:
                return
        self.settings.setValue("export_dir", folder)
        self.settings.setValue("export_quality", self.quality)
        self.accept()

    @property
    def output_path(self) -> str:
        return self.path.text().strip()
