"""Colours and the app-wide style sheet (dark editor look, orange accent)."""
from __future__ import annotations

from PySide6.QtGui import QColor

ACCENT = "#F5731F"
ACCENT_HOVER = "#FF8A3D"
BG = "#121216"
PANEL = "#1A1A20"
CARD = "#23232B"
LINE = "#2E2E38"
TEXT = "#E9E9EF"
MUTED = "#8B8B99"
DANGER = "#F05A6B"

# Clip / track colours (used by the media bin badges and the timeline).
VIDEO_COLOR = QColor("#3B82F6")
IMAGE_COLOR = QColor("#8B5CF6")
AUDIO_COLOR = QColor("#22C55E")
TITLE_COLOR = QColor("#F59E0B")

STYLE = f"""
* {{ font-size: 10pt; }}
QMainWindow, QWidget#root {{ background: {BG}; color: {TEXT}; }}
QWidget {{ color: {TEXT}; }}
QDialog {{ background: {PANEL}; }}
QLabel {{ background: transparent; }}
QFrame#topbar {{ background: {PANEL}; border-bottom: 1px solid {LINE}; }}
QFrame#panel {{ background: {PANEL}; }}
QFrame#monitorFrame {{ background: #0c0c0f; }}
QFrame#timelineBar {{ background: {PANEL}; border-top: 1px solid {LINE}; border-bottom: 1px solid {LINE}; }}
QLabel#section {{ color: {MUTED}; font-size: 8.5pt; font-weight: 700; letter-spacing: 1px; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#timecode {{ font-family: monospace; font-size: 11pt; }}
QPushButton {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 7px; padding: 5px 12px; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:pressed {{ background: #2b2b35; }}
QPushButton:disabled {{ color: #55555f; border-color: #26262e; }}
QPushButton:checked {{ background: #3a2615; border-color: {ACCENT}; color: {ACCENT_HOVER}; }}
QPushButton#primary {{ background: {ACCENT}; border: none; color: #1a0d03; font-weight: 700; padding: 6px 16px; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #4a3424; color: #8a7466; }}
QPushButton#tool {{ background: transparent; border: 1px solid transparent; padding: 4px 8px; }}
QPushButton#tool:hover {{ background: {CARD}; border-color: {LINE}; }}
QPushButton#tool:checked {{ background: #3a2615; border-color: {ACCENT}; }}
QPushButton#danger:hover {{ border-color: {DANGER}; color: {DANGER}; }}
QPushButton#play {{ background: {ACCENT}; border: none; border-radius: 17px; color: #1a0d03;
                    min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px; padding: 0; font-size: 12pt; }}
QPushButton#play:hover {{ background: {ACCENT_HOVER}; }}
QComboBox, QDoubleSpinBox, QSpinBox, QLineEdit, QPlainTextEdit {{
    background: {CARD}; border: 1px solid {LINE}; border-radius: 7px; padding: 4px 8px;
    selection-background-color: {ACCENT}; selection-color: #1a0d03; }}
QComboBox:hover, QDoubleSpinBox:hover, QSpinBox:hover, QLineEdit:hover {{ border-color: #4a4a58; }}
QComboBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {CARD}; border: 1px solid {LINE}; selection-background-color: {ACCENT}; }}
QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{ width: 28px; height: 15px; border-radius: 7px; background: #3a3a46; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; background: #33333e; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: white; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border-radius: 8px; padding: 4px; color: {TEXT}; }}
QListWidget::item:selected {{ background: #3a2615; }}
QListWidget::item:hover:!selected {{ background: #202028; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle {{ background: #3a3a48; border-radius: 5px; min-height: 30px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ background: #2a2a34; border: none; border-radius: 3px; max-height: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
QMenuBar {{ background: {PANEL}; color: {TEXT}; }}
QMenuBar::item:selected {{ background: {CARD}; }}
QMenu {{ background: {CARD}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 14px; border-radius: 5px; }}
QMenu::item:selected {{ background: {ACCENT}; color: #1a0d03; }}
QMenu::item:disabled {{ color: #55555f; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 6px; }}
QStatusBar {{ background: {PANEL}; color: {MUTED}; border-top: 1px solid {LINE}; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid {LINE}; padding: 5px; }}
QSplitter::handle {{ background: {LINE}; }}
QGraphicsView {{ border: none; background: #15151a; }}
"""


def fmt_time(seconds: float, tenths: bool = False) -> str:
    seconds = max(0.0, seconds)
    m, s = divmod(seconds, 60)
    if tenths:
        return f"{int(m)}:{s:04.1f}"
    return f"{int(m)}:{int(s):02d}"
