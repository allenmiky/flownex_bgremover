#!/usr/bin/env python3
"""app.py - STAGE 3: Flownex background remover GUI (PySide6).

Single-file desktop app:
  * drag & drop photos (or add a folder)
  * remove the background in a background thread (UI never freezes)
  * progress bar + per-file status
  * before/after preview
  * model choice, alpha matting, output folder, PNG or WebP output
  * Orange & White (light) and Orange & Black (dark) themes matching Flownex logo

Run:
    python app.py

Notes:
  * Everything runs offline after the models are downloaded once.
  * rembg is used as a library only.
"""

from __future__ import annotations

import io
import math
import os
import shutil
import sys
import time
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QPointF, QRect, QRectF, QSettings, QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import (
    QColor, QDesktopServices, QIcon, QPainter, QPainterPath, QPalette, QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QButtonGroup, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

# --- configuration ---------------------------------------------------------

# Friendly name -> model details. The friendly name is all a normal user sees;
# the technical name is only shown when "Show technical model names" is enabled
# in Settings. Sizes are the one-time download, cached in ~/.rembg/models.
MODELS: dict[str, dict] = {
    "Quick": {
        "session": "u2netp",
        "size_mb": 4,
        "speed": "~1-2s per photo",
        "tagline": "Fastest · products, logos & plain backgrounds",
        "info": (
            "The fastest option with the smallest download.\n"
            "Great for simple photos and large batches (e.g. 1,000 products, "
            "documents, logos, or pictures with a clean background)."
        ),
    },
    "Detailed": {
        "session": "u2net",
        "size_mb": 168,
        "speed": "~3-4s per photo",
        "tagline": "Balanced · everyday objects & tricky backgrounds",
        "info": (
            "A larger general-purpose model that keeps finer object edges than "
            "Quick while staying practical for batches.\n"
            "Good default when Quick leaves small bits of background behind."
        ),
    },
    "People": {
        "session": "u2net_human_seg",
        "size_mb": 168,
        "speed": "~3-5s per photo",
        "tagline": "Portraits · people, clothing & group photos",
        "info": (
            "Trained specifically on people, so arms, hands, clothing and the "
            "gap between hair and shoulders are usually cleaner.\n"
            "Best choice for portraits and full-body photos."
        ),
    },
    "Hair & fur": {
        "session": "birefnet-general-lite",
        "size_mb": 214,
        "speed": "~30-50s per photo on CPU",
        "tagline": "Deepest detail · fly-away hair, pet fur & lace",
        "info": (
            "Highest edge precision for difficult subjects: fly-away hair, "
            "pet fur, thin branches, and fine lace.\n"
            "Much slower on CPU, so it is best for important photos rather than "
            "hundreds of simple product shots."
        ),
    },
}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
DEFAULT_OUTPUT = Path.home() / "Pictures" / "flownex_nobg"

# Edge refinement shown as a horizontal bar: label -> (alpha_matting,
# post_process_mask). Background colour spill on soft edges is always removed
# (decontaminate=True), which is the cheapest big win for hair; alpha matting
# does its own unmixing.
REFINEMENTS = {
    "Normal": (False, False),
    "Crisp edges": (False, True),
    "Soft hair (slow)": (True, False),
}
REFINEMENT_DETAILS: dict[str, str] = {
    "Normal": (
        "Fast and balanced edge cleanup. Best for most photos and large "
        "batches."
    ),
    "Crisp edges": (
        "Removes tiny stray background specks around solid subjects while "
        "staying fast."
    ),
    "Soft hair (slow)": (
        "Uses alpha matting for gentle, natural strands around hair and fur. "
        "Takes noticeably longer per photo."
    ),
}

FORMATS: dict[str, str] = {
    "PNG (transparent)": (
        "Lossless quality with full transparency. Works everywhere (editors, "
        "print, marketplaces), with larger file sizes."
    ),
    "WebP (smaller)": (
        "Full transparency with much smaller file sizes (often 50-70% smaller "
        "than PNG). Great for websites and fast sharing."
    ),
}

# Brand-matched themes: Light = Orange & White, Dark = Orange & Black.
THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#f6f7f9",
        "card": "#ffffff",
        "card_border": "#e5e7eb",
        "subtle_bg": "#f3f4f6",
        "text": "#111827",
        "text_secondary": "#374151",
        "text_muted": "#6b7280",
        "input_bg": "#ffffff",
        "input_border": "#d1d5db",
        "input_hover": "#9ca3af",
        "hover_bg": "#f9fafb",
        "pressed_bg": "#f3f4f6",
        "disabled_bg": "#f3f4f6",
        "disabled_text": "#9ca3af",
        "accent": "#f96306",
        "accent_hover": "#ea580c",
        "accent_disabled": "#fdba74",
        "accent_soft": "#fff7ed",
        "accent_border": "#fed7aa",
        "accent_text": "#c2410c",
        "segment_hover": "rgba(255, 255, 255, 0.70)",
        "segment_active_bg": "#ffffff",
        "scroll_handle": "#d1d5db",
        "checker_a": "#f6f8fa",
        "checker_b": "#e2e8f0",
        "badge_ok_bg": "#dcfce7",
        "badge_ok_fg": "#15803d",
        "badge_idle_bg": "#f3f4f6",
        "badge_idle_fg": "#6b7280",
        "danger": "#dc2626",
        "danger_hover": "#b91c1c",
        "danger_soft": "#fef2f2",
        "toggle_off": "#cbd5e1",
        "toggle_off_hover": "#94a3b8",
    },
    "dark": {
        "bg": "#0b0c0f",
        "card": "#14161b",
        "card_border": "#262932",
        "subtle_bg": "#1b1e25",
        "text": "#f8fafc",
        "text_secondary": "#e2e8f0",
        "text_muted": "#94a3b8",
        "input_bg": "#1b1e25",
        "input_border": "#2e333f",
        "input_hover": "#475569",
        "hover_bg": "#222630",
        "pressed_bg": "#282c38",
        "disabled_bg": "#16181f",
        "disabled_text": "#64748b",
        "accent": "#f96306",
        "accent_hover": "#fb7a28",
        "accent_disabled": "#7c2d12",
        "accent_soft": "#2a160b",
        "accent_border": "#9a3412",
        "accent_text": "#fb923c",
        "segment_hover": "#1f2430",
        "segment_active_bg": "#26170e",
        "scroll_handle": "#333846",
        "checker_a": "#1a1d24",
        "checker_b": "#252933",
        "badge_ok_bg": "#052e16",
        "badge_ok_fg": "#4ade80",
        "badge_idle_bg": "#1f2430",
        "badge_idle_fg": "#94a3b8",
        "danger": "#f87171",
        "danger_hover": "#fca5a5",
        "danger_soft": "#2a1215",
        "toggle_off": "#333846",
        "toggle_off_hover": "#475569",
    },
}


# --- helpers ---------------------------------------------------------------

def theme_tokens(dark: bool) -> dict[str, str]:
    return THEMES["dark" if dark else "light"]


def window_icon() -> QIcon:
    """Load the user's Flownex logo from packaging/ or assets/ (source or bundle)."""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS"))
        candidates = [base / "flownex.png", base / "assets" / "flownex_logo_nobg.png"]
    else:
        root = Path(__file__).parent
        candidates = [
            root / "packaging" / "flownex.png",
            root / "assets" / "flownex_logo_nobg.png",
        ]
    for path in candidates:
        if path.exists():
            return QIcon(str(path))
    return QIcon()


def gear_icon(color: str, fill_color: str) -> QIcon:
    """Draw a crisp vector gear icon so it looks sharp on every OS/font."""
    size = 36
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    cx = cy = size / 2.0
    pen = QPen(QColor(color), 2.4)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)

    for i in range(8):
        angle = i * (math.pi / 4.0)
        x1 = cx + math.cos(angle) * 9.5
        y1 = cy + math.sin(angle) * 9.5
        x2 = cx + math.cos(angle) * 13.0
        y2 = cy + math.sin(angle) * 13.0
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    p.setBrush(QColor(fill_color))
    p.drawEllipse(QPointF(cx, cy), 8.2, 8.2)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(cx, cy), 3.4, 3.4)
    p.end()
    return QIcon(pm)


def theme_icon(dark: bool, color: str) -> QIcon:
    """Draw a crisp sun (when dark) or crescent moon (when light)."""
    size = 36
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    cx = cy = size / 2.0

    if dark:
        pen = QPen(QColor(color), 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        for i in range(8):
            angle = i * (math.pi / 4.0)
            p.drawLine(
                QPointF(cx + math.cos(angle) * 9.5, cy + math.sin(angle) * 9.5),
                QPointF(cx + math.cos(angle) * 12.8, cy + math.sin(angle) * 12.8),
            )
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(cx, cy), 5.6, 5.6)
    else:
        path = QPainterPath()
        outer = QPainterPath()
        outer.addEllipse(QPointF(cx - 1.0, cy), 8.5, 8.5)
        cutout = QPainterPath()
        cutout.addEllipse(QPointF(cx + 4.0, cy - 3.2), 7.2, 7.2)
        path = outer.subtracted(cutout)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawPath(path)

    p.end()
    return QIcon(pm)


def unique_path(folder: Path, stem: str, suffix: str) -> Path:
    """photo.png -> photo_nobg.png, photo_nobg (1).png if that exists."""
    candidate = folder / f"{stem}_nobg{suffix}"
    counter = 1
    while candidate.exists():
        candidate = folder / f"{stem}_nobg ({counter}){suffix}"
        counter += 1
    return candidate


# Settings are stored per user (Linux: ~/.config/Flownex, Windows: registry).
SETTINGS = QSettings("Flownex", "Flownex")


def model_cache_root() -> Path:
    """Root folder rembg uses for its cache (REMBG_HOME / U2NET_HOME aware)."""
    xdg = os.environ.get("XDG_DATA_HOME")
    if os.environ.get("U2NET_HOME"):
        return Path(os.environ["U2NET_HOME"]).expanduser()
    default_rembg = Path(xdg) / "rembg" if xdg else Path.home() / ".rembg"
    return Path(os.environ.get("REMBG_HOME") or default_rembg).expanduser()


def models_folder() -> Path:
    """Folder that holds the downloaded model files."""
    return model_cache_root() / "models"


def legacy_model_root() -> Path:
    """Old rembg location (~/.u2net) that some versions still use."""
    xdg = os.environ.get("XDG_DATA_HOME")
    legacy = os.environ.get("U2NET_HOME") or (
        Path(xdg) / ".u2net" if xdg else Path.home() / ".u2net"
    )
    return Path(legacy).expanduser()


def model_is_downloaded(session_name: str) -> bool:
    """True when rembg already has the model file cached on disk."""
    model_dir = models_folder() / session_name
    if model_dir.is_dir() and any(model_dir.glob("*.onnx")):
        return True
    return (legacy_model_root() / f"{session_name}.onnx").is_file()


def delete_model_files(session_name: str) -> bool:
    """Remove a downloaded model. Returns True when something was deleted."""
    removed = False
    model_dir = models_folder() / session_name
    if model_dir.is_dir():
        shutil.rmtree(model_dir)
        removed = True
    legacy_file = legacy_model_root() / f"{session_name}.onnx"
    if legacy_file.is_file():
        legacy_file.unlink()
        removed = True
    return removed


def model_label(key: str, show_technical: bool) -> str:
    """Friendly name, optionally with the rembg model name in brackets."""
    if show_technical:
        return f"{key} ({MODELS[key]['session']})"
    return key


def model_info_text(key: str) -> str:
    """Detailed explanation for the currently selected model."""
    model = MODELS[key]
    cached = model_is_downloaded(model["session"])
    status = (
        "Ready offline (already downloaded on this computer)."
        if cached
        else f"Requires a one-time download of ~{model['size_mb']} MB on first run."
    )
    return (
        f"{key}\n\n"
        f"{model['info']}\n\n"
        f"Speed: {model['speed']}\n"
        f"Download: {status}\n"
        f"Engine model: {model['session']}"
    )


def build_stylesheet(dark: bool, radius: int = 3) -> str:
    """Generate the QSS stylesheet for Orange & White (light) or Orange & Black (dark)."""
    t = theme_tokens(dark)
    r = f"{radius}px"
    return f"""
QWidget {{
    font-size: 13px;
    color: {t["text"]};
}}
QMainWindow, QDialog {{
    background: {t["bg"]};
}}
QMessageBox {{
    background: {t["bg"]};
}}
QMessageBox QLabel {{
    color: {t["text"]};
}}
QScrollArea {{
    background: transparent;
    border: 0;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QFrame#card {{
    background: {t["card"]};
    border: 1px solid {t["card_border"]};
    border-radius: {r};
}}
QFrame#segmented {{
    background: {t["subtle_bg"]};
    border: 1px solid {t["card_border"]};
    border-radius: {r};
}}
QLabel#brand {{
    font-size: 18px;
    font-weight: 700;
    color: {t["text"]};
}}
QLabel#badge {{
    background: {t["accent_soft"]};
    color: {t["accent_text"]};
    border: 1px solid {t["accent_border"]};
    border-radius: {r};
    padding: 1px 8px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#section {{
    font-size: 12px;
    font-weight: 600;
    color: {t["text_secondary"]};
}}
QLabel#hint {{
    color: {t["text_muted"]};
    font-size: 11.5px;
}}
QLabel#status {{
    color: {t["text_muted"]};
    font-size: 12.5px;
}}
QListWidget {{
    background: {t["card"]};
    border: 1px solid {t["card_border"]};
    border-radius: {r};
    padding: 4px;
    outline: 0;
}}
QListWidget::item {{
    padding: 5px 8px;
    border-radius: {r};
    color: {t["text"]};
}}
QListWidget::item:selected {{
    background: {t["accent_soft"]};
    color: {t["accent_text"]};
    font-weight: 600;
}}
QComboBox, QLineEdit {{
    background: {t["input_bg"]};
    border: 1px solid {t["input_border"]};
    border-radius: {r};
    padding: 4px 10px;
    color: {t["text"]};
}}
QComboBox {{
    padding-right: 28px;
}}
QComboBox:hover, QLineEdit:hover {{
    border-color: {t["input_hover"]};
}}
QComboBox:focus, QLineEdit:focus {{
    border-color: {t["accent"]};
}}
QComboBox::drop-down {{
    border: 0;
    width: 26px;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: none;
    width: 0;
    height: 0;
}}
QComboBox QAbstractItemView {{
    background: {t["card"]};
    color: {t["text"]};
    border: 1px solid {t["input_border"]};
    border-radius: {r};
    padding: 4px;
    selection-background-color: {t["accent_soft"]};
    selection-color: {t["accent_text"]};
    outline: 0;
}}
QPushButton {{
    background: {t["input_bg"]};
    border: 1px solid {t["input_border"]};
    border-radius: {r};
    padding: 5px 12px;
    color: {t["text_secondary"]};
    font-weight: 500;
    opacity: 1;
}}
QPushButton:hover {{
    border-color: {t["input_hover"]};
    background: {t["hover_bg"]};
}}
QPushButton:pressed {{
    background: {t["pressed_bg"]};
}}
QPushButton:disabled {{
    color: {t["disabled_text"]};
    background: {t["disabled_bg"]};
    border-color: {t["card_border"]};
    opacity: 1;
}}
QPushButton#primary {{
    background: {t["accent"]};
    border: 1px solid {t["accent"]};
    color: #ffffff;
    font-weight: 600;
    font-size: 13.5px;
    border-radius: {r};
    opacity: 1;
}}
QPushButton#primary:hover {{
    background: {t["accent_hover"]};
    border-color: {t["accent_hover"]};
    opacity: 1;
}}
QPushButton#primary:pressed {{
    background: {t["accent_hover"]};
    opacity: 1;
}}
QPushButton#primary:disabled {{
    background: {t["accent_disabled"]};
    border-color: {t["accent_disabled"]};
    color: #ffffff;
    opacity: 1;
}}
QPushButton#danger {{
    background: transparent;
    border: 0;
    color: {t["danger"]};
    padding: 2px 6px;
    font-size: 12px;
}}
QPushButton#danger:hover {{
    color: {t["danger_hover"]};
    background: {t["danger_soft"]};
}}
QPushButton#segment {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: {r};
    padding: 4px 6px;
    color: {t["text_muted"]};
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#segment:hover {{
    background: {t["segment_hover"]};
    color: {t["text"]};
}}
QPushButton#segment:checked {{
    background: {t["segment_active_bg"]};
    border: 1px solid {t["accent_border"]};
    color: {t["accent_text"]};
    font-weight: 600;
    opacity: 1;
}}
QToolButton#iconBtn {{
    background: {t["card"]};
    border: 1px solid {t["card_border"]};
    border-radius: {r};
}}
QToolButton#iconBtn:hover {{
    background: {t["hover_bg"]};
    border-color: {t["accent_border"]};
}}
QToolButton#info {{
    background: {t["accent_soft"]};
    border: 1px solid {t["accent_border"]};
    border-radius: {r};
    color: {t["accent_text"]};
    font-weight: 700;
    font-size: 12px;
}}
QToolButton#info:hover {{
    background: {t["accent"]};
    border-color: {t["accent"]};
    color: #ffffff;
}}
QProgressBar {{
    background: {t["subtle_bg"]};
    border: 0;
    border-radius: {r};
    height: 7px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background: {t["accent"]};
    border-radius: {r};
}}
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 2px 0;
}}
QScrollBar::handle:vertical {{
    background: {t["scroll_handle"]};
    border-radius: {r};
    min-height: 24px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QFrame#settingsSidebar {{
    background: {t["subtle_bg"]};
    border-right: 1px solid {t["card_border"]};
}}
QFrame#settingsContent {{
    background: {t["card"]};
    border-radius: {r};
}}
QStackedWidget#settingsStack {{
    background: transparent;
}}
"""


def apply_theme(app: QApplication, dark: bool, radius: int = 3) -> None:
    """Apply Fusion + explicit light/dark QPalette + Orange theme stylesheet."""
    t = theme_tokens(dark)
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(t["bg"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(t["card"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(t["subtle_bg"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(t["card"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(t["input_bg"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.BrightText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(t["accent"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(t["disabled_text"]))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(t["disabled_text"]))
    app.setPalette(pal)
    app.setStyleSheet(build_stylesheet(dark, radius))


# --- custom modern widgets -------------------------------------------------

class ComboBox(QComboBox):
    """QComboBox with a crisp painted chevron arrow that never disappears."""

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fg = self.palette().color(
            QPalette.ColorRole.Text if self.isEnabled() else QPalette.ColorRole.PlaceholderText
        )
        pen = QPen(fg, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        cx = self.width() - 15
        cy = self.height() / 2.0
        path = QPainterPath()
        path.moveTo(cx - 4.0, cy - 1.8)
        path.lineTo(cx, cy + 2.4)
        path.lineTo(cx + 4.0, cy - 1.8)
        painter.drawPath(path)


class QueueList(QListWidget):
    """QListWidget with a compact default sizeHint so cards stay visible."""

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(256, 62)


class ToggleSwitch(QAbstractButton):
    """Modern pill toggle switch for Settings."""

    def __init__(self, checked: bool = False, dark: bool = False,
                 parent: QWidget | None = None, square: bool = False) -> None:
        super().__init__(parent)
        self._dark = dark
        self._square = square   # follows the "Border radius" setting
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(44, 24)

    def paintEvent(self, event) -> None:  # noqa: N802
        t = theme_tokens(self._dark)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self.isChecked():
            track = QColor(t["accent_hover"] if self.underMouse() else t["accent"])
        else:
            track = QColor(t["toggle_off_hover"] if self.underMouse() else t["toggle_off"])

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        track_radius = 0 if self._square else 12
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()),
                          track_radius, track_radius)

        knob_x = self.width() - 21 if self.isChecked() else 3
        p.setBrush(QColor("#ffffff"))
        if self._square:
            p.drawRect(QRectF(knob_x, 3, 18, 18))
        else:
            p.drawEllipse(QRectF(knob_x, 3, 18, 18))


class DownloadDialog(QDialog):
    """Friendly first-use dialog shown before a model is downloaded.

    Stays open while the model downloads so the user sees progress.
    """

    download_started = Signal()

    def __init__(self, parent: QWidget, model_key: str,
                 meta: dict, dark_mode: bool) -> None:
        super().__init__(parent)
        self.setWindowTitle("Download model")
        self.setMinimumWidth(430)
        self.setModal(True)
        t = theme_tokens(dark_mode)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        title = QLabel(f"\u201c{model_key}\u201d needs a one-time download")
        title.setObjectName("brand")
        title.setWordWrap(True)
        layout.addWidget(title)

        tagline = QLabel(meta["tagline"])
        tagline.setWordWrap(True)
        tagline.setStyleSheet(f"color: {t['text_secondary']}; font-weight: 600;")
        layout.addWidget(tagline)

        self.detail = QLabel(
            f"About {meta['size_mb']} MB \u00b7 saved on this computer.\n"
            "After that the app works fully offline \u2014 no photo ever "
            "leaves your device."
        )
        self.detail.setWordWrap(True)
        self.detail.setObjectName("hint")
        layout.addWidget(self.detail)

        # Progress (shown only while downloading)
        self.status = QLabel("Downloading model\u2026")
        self.status.setObjectName("hint")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.hide()
        layout.addWidget(self.status)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)   # indeterminate
        self.progress.hide()
        layout.addWidget(self.progress)

        self.buttons = QDialogButtonBox()
        self.cancel_btn = self.buttons.addButton(
            "Cancel", QDialogButtonBox.ButtonRole.RejectRole
        )
        self.download_btn = self.buttons.addButton(
            "Download", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.download_btn.setObjectName("primary")
        self.download_btn.setDefault(True)
        for button in self.buttons.buttons():
            button.setMinimumHeight(34)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.buttons.rejected.connect(self.reject)
        self.download_btn.clicked.connect(self._on_download_clicked)
        layout.addWidget(self.buttons)

        self._downloading = False

    def _on_download_clicked(self) -> None:
        self._downloading = True
        self.download_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.buttons.hide()
        self.detail.hide()
        self.status.show()
        self.progress.show()
        self.download_started.emit()

    def finish_download(self, ok: bool) -> None:
        """Called when the worker has finished (model downloaded or failed)."""
        self._downloading = False
        self.accept() if ok else self.reject()


def process_image(session, source: Path, out_dir: Path, fmt: str,
                  alpha_matting: bool, post_process_mask: bool = False) -> Path:
    """Remove the background from one photo and save it. Returns output path."""
    from rembg import remove

    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = ".webp" if fmt == "WebP" else ".png"
    target = unique_path(out_dir, source.stem, suffix)

    png_bytes = remove(
        source.read_bytes(),
        session=session,
        alpha_matting=alpha_matting,
        post_process_mask=post_process_mask,
        # Remove the background colour that bleeds into soft edges (blue/green
        # fringes on hair). Cheap (~1-2 s) and works with every model.
        decontaminate=True,
    )

    if suffix == ".png":
        target.write_bytes(png_bytes)           # already a transparent PNG
    else:
        # rembg returns PNG; convert to WebP with alpha preserved.
        with Image.open(io.BytesIO(png_bytes)) as img:
            img.convert("RGBA").save(target, "WEBP", quality=95, method=4)
    return target


# --- worker thread ---------------------------------------------------------

class Worker(QThread):
    """Runs rembg in a separate thread so the window stays responsive."""

    progress = Signal(int, int, str)   # done, total, current file name
    model_loaded = Signal()
    saved = Signal(str, str)           # input path, output path
    problem = Signal(str)              # non-fatal error message
    done = Signal(int, int)            # succeeded, failed

    def __init__(self, files: list[Path], model: str, out_dir: Path,
                 fmt: str, alpha_matting: bool,
                 post_process_mask: bool = False) -> None:
        super().__init__()
        self.files = files
        self.model = model
        self.out_dir = out_dir
        self.fmt = fmt
        self.alpha_matting = alpha_matting
        self.post_process_mask = post_process_mask

    def run(self) -> None:
        ok = failed = 0
        try:
            # Import here so app start-up is fast.
            import pooch
            import requests
            from rembg import new_session

            # rembg delegates model downloads to pooch. Pooch's default
            # requests timeout is 30 seconds, which is too short for large
            # release assets or a temporarily slow GitHub connection.
            original_downloader_init = pooch.HTTPDownloader.__init__

            def downloader_with_longer_timeout(
                downloader, progressbar=False, chunk_size=1024, **kwargs
            ):
                kwargs.setdefault("timeout", (30, 300))
                original_downloader_init(
                    downloader, progressbar, chunk_size, **kwargs
                )

            pooch.HTTPDownloader.__init__ = downloader_with_longer_timeout

            self.progress.emit(0, len(self.files), f"Loading model {self.model}...")
            session = None
            for attempt in range(1, 4):
                try:
                    session = new_session(self.model)
                    break
                except requests.exceptions.RequestException as exc:
                    if attempt == 3:
                        raise RuntimeError(
                            "The model download could not complete after 3 "
                            "attempts. Check your connection and try again."
                        ) from exc
                    self.progress.emit(
                        0, len(self.files),
                        f"Download stalled; retrying ({attempt + 1}/3)...",
                    )
                    time.sleep(attempt * 2)

            # Signal as soon as the model is ready. Image processing can take
            # much longer, and the download dialog should not wait for it.
            self.model_loaded.emit()

            for index, path in enumerate(self.files, start=1):
                if self.isInterruptionRequested():
                    break
                self.progress.emit(index - 1, len(self.files), path.name)
                try:
                    out = process_image(session, path, self.out_dir, self.fmt,
                                        self.alpha_matting, self.post_process_mask)
                    self.saved.emit(str(path), str(out))
                    ok += 1
                except Exception as exc:  # one bad photo must not kill the batch
                    failed += 1
                    self.problem.emit(f"{path.name}: {exc}")
                self.progress.emit(index, len(self.files), path.name)
        except Exception as exc:  # model failed to load (e.g. no internet)
            self.problem.emit(f"Could not load model: {exc}")
            self.done.emit(ok, failed + 1)
            return

        self.done.emit(ok, failed)


# --- preview widget: before/after slider -------------------------------------

class CompareView(QWidget):
    """Single image area split by a draggable divider: left = Before, right = After."""

    def __init__(self, dark: bool = False, radius: int = 3) -> None:
        super().__init__()
        self._dark = dark
        self._radius = radius
        self._before: QPixmap | None = None
        self._after: QPixmap | None = None
        self._handle_frac: float | None = None   # 0.0 = all before, 1.0 = all after, None = hidden
        self._hover_handle = False
        self._dragging = False
        self._user_dragged = False
        self.setMinimumSize(220, 260)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.set_dark_mode(dark)

    def set_dark_mode(self, dark: bool, radius: int | None = None) -> None:
        self._dark = dark
        if radius is not None:
            self._radius = radius
        t = theme_tokens(dark)
        self.setStyleSheet(
            f"border: 1px solid {t['card_border']}; border-radius: {self._radius}px;"
            f"background: {t['card']};"
        )
        self.update()

    def set_before(self, path: str | None) -> None:
        self._before = QPixmap(path) if path else None
        self._handle_frac = None   # slider hidden until an After result exists
        self.update()

    def set_after(self, path: str | None) -> None:
        self._after = QPixmap(path) if path else None
        if self._after is not None and not self._after.isNull() and self._handle_frac is None:
            self._handle_frac = 0.5
        elif self._after is None:
            self._handle_frac = None
        self.update()

    # --- geometry helpers ---------------------------------------------------

    def _image_rect(self) -> QRect:
        """Rect where the image is drawn (centered, aspect-ratio kept)."""
        avail = self.contentsRect().adjusted(1, 1, -1, -1)
        source = self._after or self._before
        if source is None or source.isNull():
            return avail
        size = source.size()
        size.scale(avail.size(), Qt.AspectRatioMode.KeepAspectRatio)
        x = avail.left() + (avail.width() - size.width()) // 2
        y = avail.top() + (avail.height() - size.height()) // 2
        return QRect(x, y, size.width(), size.height())

    def _draw_tag(self, p: QPainter, text: str, x: int, y: int,
                  align_right: bool = False) -> None:
        """Small pill drawn on top of the image corner."""
        metrics = p.fontMetrics()
        w = metrics.horizontalAdvance(text) + 20
        h = metrics.height() + 8
        bx = x - w if align_right else x
        radius = min(self._radius, h // 2) if self._radius > 0 else 0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 125))
        p.drawRoundedRect(bx, y, w, h, radius, radius)
        p.setPen(QColor("#ffffff"))
        p.drawText(bx, y, w, h, Qt.AlignmentFlag.AlignCenter, text)

    def _frac_to_pixel(self, frac: float, img_rect: QRect) -> int:
        return img_rect.left() + int(frac * img_rect.width())

    def _pixel_to_frac(self, x: int, img_rect: QRect) -> float:
        if img_rect.width() <= 0:
            return 0.5
        return max(0.0, min(1.0, (x - img_rect.left()) / img_rect.width()))

    # --- painting ----------------------------------------------------------

    def _draw_checkerboard(self, p: QPainter, rect: QRect) -> None:
        t = theme_tokens(self._dark)
        cell = 14
        p.fillRect(rect, QColor(t["checker_a"]))
        for y in range(rect.top(), rect.bottom(), cell):
            for x in range(rect.left(), rect.right(), cell):
                if ((x - rect.left()) // cell + (y - rect.top()) // cell) % 2:
                    p.fillRect(x, y, cell, cell, QColor(t["checker_b"]))

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = theme_tokens(self._dark)

        cr = self.contentsRect()
        p.fillRect(cr, QColor(t["card"]))

        img_rect = self._image_rect()
        handle_frac = self._handle_frac if self._handle_frac is not None else 0.5
        handle_x = self._frac_to_pixel(handle_frac, img_rect)

        # Draw Before (full width when no slider; left of handle when slider active)
        if self._before is not None and not self._before.isNull():
            p.save()
            if self._handle_frac is None:
                p.setClipRect(img_rect)
            else:
                p.setClipRect(img_rect.left(), img_rect.top(),
                              max(handle_x - img_rect.left(), 0), img_rect.height())
            scaled = self._before.scaled(
                img_rect.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            sx = img_rect.left() + (img_rect.width() - scaled.width()) // 2
            sy = img_rect.top() + (img_rect.height() - scaled.height()) // 2
            p.drawPixmap(sx, sy, scaled)
            p.restore()

        # Draw After (right of handle) with checkerboard under transparency.
        # The clip is essential: without it the whole after image is painted
        # over the before half and the result looks like a ghost.
        if self._after is not None and not self._after.isNull():
            p.save()
            right_w = max(img_rect.right() - handle_x, 0)
            clip = QRect(handle_x, img_rect.top(), right_w, img_rect.height())
            p.setClipRect(clip)
            self._draw_checkerboard(p, clip)
            scaled = self._after.scaled(
                img_rect.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            sx = img_rect.left() + (img_rect.width() - scaled.width()) // 2
            sy = img_rect.top() + (img_rect.height() - scaled.height()) // 2
            p.drawPixmap(sx, sy, scaled)
            p.restore()

        # Tags on the image corners (not on the window edge)
        tag_font = p.font()
        tag_font.setPointSize(10)
        tag_font.setBold(True)
        p.setFont(tag_font)
        if self._before is not None and not self._before.isNull():
            self._draw_tag(p, "Before", img_rect.left() + 10, img_rect.top() + 10)
        if self._after is not None and not self._after.isNull():
            self._draw_tag(p, "After", img_rect.right() - 10,
                           img_rect.top() + 10, align_right=True)
        elif self._before is None or self._before.isNull():
            p.setPen(QColor(t["text_muted"]))
            p.drawText(img_rect, Qt.AlignmentFlag.AlignCenter,
                       "Select a photo to preview")

        # Divider line + handle
        if self._handle_frac is not None:
            line_color = QColor(t["accent_hover"] if self._hover_handle else t["accent"])
            p.setPen(QPen(line_color, 2))
            p.drawLine(handle_x, img_rect.top(), handle_x, img_rect.bottom())
            r = 8
            p.setBrush(QColor("#ffffff"))
            p.setPen(QPen(line_color, 1))
            if self._radius == 0:
                p.drawRect(handle_x - r, img_rect.center().y() - r, r * 2, r * 2)
            else:
                p.drawEllipse(handle_x - r, img_rect.center().y() - r, r * 2, r * 2)

            # One-time hint so first-time users know the line is draggable.
            if not self._user_dragged:
                hint = "Drag the line to compare"
                metrics = p.fontMetrics()
                w = metrics.horizontalAdvance(hint) + 18
                h = metrics.height() + 8
                x = img_rect.center().x() - w // 2
                y = img_rect.bottom() - h - 14
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(0, 0, 0, 130))
                hint_radius = min(self._radius, h // 2) if self._radius > 0 else 0
                p.drawRoundedRect(x, y, w, h, hint_radius, hint_radius)
                p.setPen(QColor("#ffffff"))
                p.drawText(x, y, w, h, Qt.AlignmentFlag.AlignCenter, hint)

        p.end()

    # --- mouse interaction -------------------------------------------------

    def _handle_at(self, x: int, img_rect: QRect) -> bool:
        if self._handle_frac is None:
            return False
        handle_x = self._frac_to_pixel(self._handle_frac, img_rect)
        return abs(x - handle_x) <= 12

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        img_rect = self._image_rect()
        # While the button is held, the divider follows the mouse.
        if self._dragging and self._handle_frac is not None:
            self._handle_frac = self._pixel_to_frac(int(event.position().x()), img_rect)
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            self.update()
            return
        over = self._handle_at(int(event.position().x()), img_rect)
        if over != self._hover_handle:
            self._hover_handle = over
            self.setCursor(Qt.CursorShape.SizeHorCursor if over else Qt.CursorShape.ArrowCursor)
            self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self._handle_frac is None:      # no result yet: nothing to compare
            return
        img_rect = self._image_rect()
        self._dragging = True
        self._user_dragged = True
        self.setFocus()
        self._handle_frac = self._pixel_to_frac(int(event.position().x()), img_rect)
        self._hover_handle = True
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._dragging = False
        img_rect = self._image_rect()
        self._hover_handle = self._handle_at(int(event.position().x()), img_rect)
        self.setCursor(Qt.CursorShape.SizeHorCursor if self._hover_handle else Qt.CursorShape.ArrowCursor)
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if self._handle_frac is not None:
            self._handle_frac = 0.5     # back to the middle
            self.update()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        """Arrow keys nudge the divider for users who cannot drag easily."""
        if self._handle_frac is None:
            super().keyPressEvent(event)
            return
        step = 0.02
        if event.key() == Qt.Key.Key_Left:
            self._handle_frac = max(0.0, self._handle_frac - step)
        elif event.key() == Qt.Key.Key_Right:
            self._handle_frac = min(1.0, self._handle_frac + step)
        elif event.key() == Qt.Key.Key_Home:
            self._handle_frac = 0.0
        elif event.key() == Qt.Key.Key_End:
            self._handle_frac = 1.0
        else:
            super().keyPressEvent(event)
            return
        self._user_dragged = True
        self.update()


# --- settings window -------------------------------------------------------

class SettingsDialog(QDialog):
    """Settings with an Ant Design-style sidebar: categories on the left, content on the right."""

    def __init__(self, parent: QWidget, show_technical: bool, dark_mode: bool,
                 border_radius: int = 3) -> None:
        super().__init__(parent)
        self.setWindowTitle("Flownex Settings")
        self.resize(760, 520)
        self.setMinimumSize(700, 460)
        self._show_technical = show_technical
        self._dark_mode = dark_mode
        self._border_radius = border_radius
        t = theme_tokens(dark_mode)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---------- left category sidebar ----------
        sidebar = QFrame()
        sidebar.setObjectName("settingsSidebar")
        sidebar.setFixedWidth(210)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 16, 0, 16)
        sidebar_layout.setSpacing(0)

        self.cat_buttons: dict[str, QPushButton] = {}
        categories = [
            ("Appearance", "Theme, colors & layout"),
            ("Models", "Offline model cache"),
        ]

        for name, desc in categories:
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setFixedHeight(36)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                f"QPushButton {{ background: transparent; border: none; "
                f"border-radius: 0; text-align: left; padding: 10px 18px; "
                f"color: {t['text_muted']}; font-weight: 500; font-size: 13px; }}"
                f"QPushButton:checked {{ background: {t['accent_soft']}; "
                f"color: {t['accent_text']}; font-weight: 600; }}"
                f"QPushButton:hover:!checked {{ background: {t['hover_bg']}; }}"
            )
            btn.clicked.connect(lambda _=False, n=name: self._switch_cat(n))
            self.cat_buttons[name] = btn
            sidebar_layout.addWidget(btn)
            desc_lbl = QLabel(desc)
            desc_lbl.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px; padding: 0 18px 8px 18px;")
            sidebar_layout.addWidget(desc_lbl)

        sidebar_layout.addStretch(1)
        root.addWidget(sidebar)

        # ---------- right content area ----------
        content = QFrame()
        content.setObjectName("settingsContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        self.content_stack = QStackedWidget()
        self.content_stack.setObjectName("settingsStack")
        content_layout.addWidget(self.content_stack)
        root.addWidget(content, stretch=1)

        # ---------- category pages ----------
        self._appearance_page()
        self._models_page(t)

        # Default: Appearance selected
        self._switch_cat("Appearance")

    # ---------- appearance page ----------
    def _appearance_page(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        def card() -> QFrame:
            c = QFrame()
            c.setObjectName("card")
            c.setLayout(QVBoxLayout())
            c.layout().setContentsMargins(16, 14, 16, 14)
            c.layout().setSpacing(10)
            layout.addWidget(c)
            return c

        # Dark mode
        dark_card = card()
        dark_row = QHBoxLayout()
        dark_col = QVBoxLayout()
        dark_col.setSpacing(3)
        dark_title = QLabel("Dark mode (Orange & Black)")
        dark_title.setStyleSheet(f"font-weight: 600; color: {theme_tokens(self._dark_mode)['text']};")
        dark_desc = QLabel(
            "Off: crisp Orange & White light theme. On: Orange & Black dark theme."
        )
        dark_desc.setWordWrap(True)
        dark_desc.setObjectName("hint")
        dark_col.addWidget(dark_title)
        dark_col.addWidget(dark_desc)
        dark_row.addLayout(dark_col, stretch=1)
        self.dark_toggle = ToggleSwitch(self._dark_mode, dark=self._dark_mode,
                                        square=self._border_radius == 0)
        dark_row.addWidget(self.dark_toggle, alignment=Qt.AlignmentFlag.AlignTop)
        dark_card.layout().addLayout(dark_row)

        # Border radius
        radius_card = card()
        radius_row = QHBoxLayout()
        radius_col = QVBoxLayout()
        radius_col.setSpacing(3)
        radius_title = QLabel("Border radius")
        radius_title.setStyleSheet(f"font-weight: 600; color: {theme_tokens(self._dark_mode)['text']};")
        radius_desc = QLabel(
            "On: rounded corners (3px). Off: sharp square corners (0px)."
        )
        radius_desc.setWordWrap(True)
        radius_desc.setObjectName("hint")
        radius_col.addWidget(radius_title)
        radius_col.addWidget(radius_desc)
        radius_row.addLayout(radius_col, stretch=1)
        self.radius_toggle = ToggleSwitch(self._border_radius > 0, dark=self._dark_mode,
                                          square=self._border_radius == 0)
        radius_row.addWidget(self.radius_toggle, alignment=Qt.AlignmentFlag.AlignTop)
        radius_card.layout().addLayout(radius_row)

        # Technical names
        tech_card = card()
        tech_row = QHBoxLayout()
        tech_col = QVBoxLayout()
        tech_col.setSpacing(3)
        tech_title = QLabel("Show technical model names")
        tech_title.setStyleSheet(f"font-weight: 600; color: {theme_tokens(self._dark_mode)['text']};")
        tech_desc = QLabel(
            "Reveal the underlying rembg engine names (u2netp, u2net, "
            "u2net_human_seg, birefnet-general-lite) in the Model list."
        )
        tech_desc.setWordWrap(True)
        tech_desc.setObjectName("hint")
        tech_col.addWidget(tech_title)
        tech_col.addWidget(tech_desc)
        tech_row.addLayout(tech_col, stretch=1)
        self.tech_toggle = ToggleSwitch(self._show_technical, dark=self._dark_mode,
                                        square=self._border_radius == 0)
        tech_row.addWidget(self.tech_toggle, alignment=Qt.AlignmentFlag.AlignTop)
        tech_card.layout().addLayout(tech_row)

        layout.addStretch(1)
        self.content_stack.addWidget(page)

    # ---------- models page ----------
    def _models_page(self, t: dict) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        heading = QLabel("Offline model status")
        heading.setObjectName("section")
        heading.setStyleSheet(f"font-weight: 600; font-size: 15px; color: {t['text']};")
        layout.addWidget(heading)

        self.models_box = QVBoxLayout()
        self.models_box.setSpacing(8)
        layout.addLayout(self.models_box)
        self._populate_models()

        open_button = QPushButton("Open model folder")
        open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        open_button.setToolTip("Show the downloaded model files on this computer")
        open_button.clicked.connect(self._open_model_folder)
        layout.addWidget(open_button)

        note = QLabel(
            "Each model downloads once on first use and stays on this "
            "computer. No photo ever leaves your device."
        )
        note.setWordWrap(True)
        note.setObjectName("hint")
        layout.addWidget(note)
        layout.addStretch(1)
        self.content_stack.addWidget(page)

    # ---------- category switching ----------
    def _switch_cat(self, name: str) -> None:
        for cat_name, btn in self.cat_buttons.items():
            btn.setChecked(cat_name == name)
        index = {"Appearance": 0, "Models": 1}[name]
        self.content_stack.setCurrentIndex(index)

    # ---------- model cache helpers ----------
    def _populate_models(self) -> None:
        """Rebuild one row per model; called again after a delete."""
        while self.models_box.count():
            item = self.models_box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

        t = theme_tokens(self._dark_mode)
        pill_radius = f"{self._border_radius}px"
        for key, meta in MODELS.items():
            cached = model_is_downloaded(meta["session"])

            row_widget = QWidget()
            row_widget.setMinimumHeight(28)
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)

            name_lbl = QLabel(f"{key} ({meta['session']})")
            name_lbl.setStyleSheet(f"font-size: 12px; color: {t['text_secondary']};")
            row.addWidget(name_lbl)
            row.addStretch(1)

            pill = QLabel("Ready offline" if cached else f"{meta['size_mb']} MB download")
            pill.setStyleSheet(
                f"background: {t['badge_ok_bg']}; color: {t['badge_ok_fg']}; "
                f"border-radius: {pill_radius}; padding: 2px 8px; "
                "font-size: 11px; font-weight: 600;"
                if cached else
                f"background: {t['badge_idle_bg']}; color: {t['badge_idle_fg']}; "
                f"border-radius: {pill_radius}; padding: 2px 8px; "
                "font-size: 11px; font-weight: 500;"
            )
            row.addWidget(pill)

            if cached:
                delete_btn = QPushButton("Delete")
                delete_btn.setObjectName("danger")
                delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                delete_btn.setToolTip(f"Remove {key} from this computer")
                delete_btn.clicked.connect(
                    lambda _checked=False, k=key, s=meta["session"]:
                    self._delete_model(k, s)
                )
                row.addWidget(delete_btn)

            self.models_box.addWidget(row_widget)

    def _delete_model(self, key: str, session: str) -> None:
        size = MODELS[key]["size_mb"]
        answer = QMessageBox.question(
            self,
            "Delete model",
            f"Delete \u201c{key}\u201d from this computer?\n\n"
            f"It will be downloaded again (~{size} MB) the next time you "
            "use it.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            removed = delete_model_files(session)
        except OSError as exc:
            QMessageBox.warning(
                self,
                "Could not delete model",
                f"{exc}\n\nIf a batch is running, stop it and try again.",
            )
            return
        if not removed:
            QMessageBox.information(
                self, "Already gone",
                "That model is not downloaded on this computer.",
            )
        self._populate_models()

    def _open_model_folder(self) -> None:
        folder = models_folder()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # ---------- accessors ----------
    def show_technical(self) -> bool:
        return self.tech_toggle.isChecked()

    def dark_mode(self) -> bool:
        return self.dark_toggle.isChecked()

    def border_radius(self) -> int:
        return 3 if self.radius_toggle.isChecked() else 0


# --- main window -----------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Flownex Background Remover")
        self.resize(1160, 720)
        self.setMinimumSize(860, 580)
        self.setAcceptDrops(True)

        self.files: list[Path] = []
        self.outputs: dict[str, str] = {}   # input path -> last output path
        self.worker: Worker | None = None
        self._problems: list[str] = []      # per-file errors of the last run
        self._cancel_requested = False
        self.dark_mode = SETTINGS.value("dark_mode", False, type=bool)
        self.border_radius = SETTINGS.value("border_radius", 3, type=int)

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(16)

        root.addWidget(self._build_left_panel())
        root.addWidget(self._build_preview_panel(), stretch=1)
        self.setCentralWidget(central)

        self._apply_theme()
        self._update_buttons()

    # --- UI construction ---------------------------------------------------

    def _build_left_panel(self) -> QWidget:
        panel = QWidget()
        outer = QVBoxLayout(panel)
        outer.setSpacing(6)
        outer.setContentsMargins(0, 0, 0, 0)

        # --- pinned header: logo + name + theme + settings ---------------
        header = QHBoxLayout()
        header.setSpacing(8)
        logo = window_icon()
        if not logo.isNull():
            logo_lbl = QLabel()
            logo_lbl.setPixmap(logo.pixmap(28, 28))
            header.addWidget(logo_lbl)
        brand = QLabel("Flownex")
        brand.setObjectName("brand")
        header.addWidget(brand)
        badge = QLabel("Offline")
        badge.setObjectName("badge")
        header.addWidget(badge)
        header.addStretch(1)

        self.theme_button = QToolButton()
        self.theme_button.setObjectName("iconBtn")
        self.theme_button.setIconSize(QSize(18, 18))
        self.theme_button.setFixedSize(32, 32)
        self.theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_button.clicked.connect(self.toggle_theme)
        header.addWidget(self.theme_button)

        self.settings_button = QToolButton()
        self.settings_button.setObjectName("iconBtn")
        self.settings_button.setIconSize(QSize(18, 18))
        self.settings_button.setFixedSize(32, 32)
        self.settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_button.setToolTip("Settings")
        self.settings_button.clicked.connect(self.open_settings)
        header.addWidget(self.settings_button)
        outer.addLayout(header)

        # --- scrollable middle (fits without scroll at >=700px, safe below) -
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 2, 0)
        layout.setSpacing(6)

        self.drop_hint = QLabel(
            "Drag & drop photos or folders here · 100% offline"
        )
        self.drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.drop_hint)

        self.file_list = QueueList()
        self.file_list.setMinimumHeight(58)
        self.file_list.currentRowChanged.connect(self._show_selected_preview)
        layout.addWidget(self.file_list, stretch=1)

        row = QHBoxLayout()
        row.setSpacing(6)
        add_files = QPushButton("Add images...")
        add_files.setFixedHeight(30)
        add_files.setCursor(Qt.CursorShape.PointingHandCursor)
        add_files.clicked.connect(self.choose_files)
        add_folder = QPushButton("Add folder...")
        add_folder.setFixedHeight(30)
        add_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        add_folder.clicked.connect(self.choose_folder)
        clear_btn = QPushButton("Clear")
        clear_btn.setFixedHeight(30)
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.clicked.connect(self.clear_queue)
        row.addWidget(add_files)
        row.addWidget(add_folder)
        row.addWidget(clear_btn)
        layout.addLayout(row)

        # --- options card: model + edge refinement -----------------------
        self.options_card = QFrame()
        self.options_card.setObjectName("card")
        self.options_card.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
        )
        options = QVBoxLayout(self.options_card)
        options.setContentsMargins(12, 9, 12, 10)
        options.setSpacing(5)

        model_head = QHBoxLayout()
        model_head.addWidget(self._section("Model"))
        model_head.addStretch(1)
        model_head.addWidget(self._info_button(self.show_model_info, "Selected model info"))
        options.addLayout(model_head)

        self.model_box = ComboBox()
        self.model_box.setFixedHeight(32)
        self.model_box.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_box.setToolTip(
            "Choose a model for your photos. Click the i button for full details."
        )
        self.model_box.currentIndexChanged.connect(self._update_model_hint)
        options.addWidget(self.model_box)

        self.model_hint = QLabel("")
        self.model_hint.setObjectName("hint")
        options.addWidget(self.model_hint)

        refine_head = QHBoxLayout()
        refine_head.addWidget(self._section("Edge refinement"))
        refine_head.addStretch(1)
        refine_head.addWidget(
            self._info_button(self.show_refinement_info, "Edge refinement info")
        )
        options.addLayout(refine_head)

        refine_tray = QFrame()
        refine_tray.setObjectName("segmented")
        tray_layout = QHBoxLayout(refine_tray)
        tray_layout.setContentsMargins(3, 3, 3, 3)
        tray_layout.setSpacing(4)

        self.refine_group = QButtonGroup(self)
        self.refine_group.setExclusive(True)
        for index, label in enumerate(REFINEMENTS):
            button = QPushButton(label)
            button.setObjectName("segment")
            button.setCheckable(True)
            button.setFixedHeight(28)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(REFINEMENT_DETAILS[label])
            if index == 0:
                button.setChecked(True)
            self.refine_group.addButton(button, index)
            tray_layout.addWidget(button)
        options.addWidget(refine_tray)

        layout.addWidget(self.options_card)

        # --- output card -------------------------------------------------
        output_card = QFrame()
        output_card.setObjectName("card")
        output_card.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
        )
        output = QVBoxLayout(output_card)
        output.setContentsMargins(12, 9, 12, 10)
        output.setSpacing(5)

        format_head = QHBoxLayout()
        format_head.addWidget(self._section("Save as"))
        format_head.addStretch(1)
        format_head.addWidget(self._info_button(self.show_format_info, "Output format info"))
        output.addLayout(format_head)

        self.format_box = ComboBox()
        self.format_box.setFixedHeight(32)
        self.format_box.setCursor(Qt.CursorShape.PointingHandCursor)
        self.format_box.addItems(list(FORMATS.keys()))
        output.addWidget(self.format_box)

        output.addWidget(self._section("Save to"))
        folder_row = QHBoxLayout()
        folder_row.setSpacing(6)
        self.output_edit = QLineEdit(str(DEFAULT_OUTPUT))
        self.output_edit.setFixedHeight(32)
        browse = QPushButton("Browse...")
        browse.setFixedHeight(32)
        browse.setCursor(Qt.CursorShape.PointingHandCursor)
        browse.clicked.connect(self.choose_output_dir)
        folder_row.addWidget(self.output_edit, stretch=1)
        folder_row.addWidget(browse)
        output.addLayout(folder_row)

        layout.addWidget(output_card)

        scroll.setWidget(body)
        outer.addWidget(scroll, stretch=1)

        # --- pinned bottom: progress + actions ---------------------------
        self.progress = QProgressBar()
        self.progress.setValue(0)
        outer.addWidget(self.progress)

        self.status = QLabel("Ready")
        self.status.setObjectName("status")
        outer.addWidget(self.status)

        button_row = QHBoxLayout()
        button_row.setSpacing(8)
        self.run_button = QPushButton("Remove background")
        self.run_button.setObjectName("primary")
        self.run_button.setFixedHeight(42)
        self.run_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.run_button.clicked.connect(self.start_processing)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setFixedHeight(42)
        self.cancel_button.setEnabled(False)
        self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_button.clicked.connect(self.cancel_processing)
        button_row.addWidget(self.run_button, stretch=2)
        button_row.addWidget(self.cancel_button, stretch=1)
        outer.addLayout(button_row)

        self.open_button = QPushButton("Open output folder")
        self.open_button.setFixedHeight(34)
        self.open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_button.clicked.connect(self.open_output_folder)
        outer.addWidget(self.open_button)

        # Fill the model list only now that the widgets exist.
        self.show_technical = SETTINGS.value("show_technical", False, type=bool)
        self._refresh_model_items()

        return panel

    # --- theme & small UI helpers ------------------------------------------

    def _apply_theme(self) -> None:
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, self.dark_mode, self.border_radius)
        t = theme_tokens(self.dark_mode)
        self.settings_button.setIcon(gear_icon(t["text_secondary"], t["card"]))
        self.theme_button.setIcon(theme_icon(self.dark_mode, t["accent"] if self.dark_mode else t["text_secondary"]))
        self.theme_button.setToolTip(
            "Switch to Light mode (Orange & White)"
            if self.dark_mode else
            "Switch to Dark mode (Orange & Black)"
        )
        self._set_drop_highlight(False)
        self.compare.set_dark_mode(self.dark_mode, self.border_radius)

    def toggle_theme(self) -> None:
        self.dark_mode = not self.dark_mode
        SETTINGS.setValue("dark_mode", self.dark_mode)
        self._apply_theme()

    def _section(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("section")
        return label

    def _info_button(self, handler, tooltip: str = "More information") -> QToolButton:
        """Round i button; it always explains the control it sits next to."""
        button = QToolButton()
        button.setObjectName("info")
        button.setText("i")
        button.setFixedSize(22, 22)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tooltip)
        button.clicked.connect(handler)
        return button

    def _set_drop_highlight(self, active: bool) -> None:
        t = theme_tokens(self.dark_mode)
        r = self.border_radius
        if active:
            self.drop_hint.setStyleSheet(
                f"border: 2px dashed {t['accent']}; border-radius: {r}px;"
                f"padding: 8px 10px; color: {t['accent_text']}; "
                f"background: {t['accent_soft']}; font-size: 12px; font-weight: 500;"
            )
        else:
            self.drop_hint.setStyleSheet(
                f"border: 2px dashed {t['input_border']}; border-radius: {r}px;"
                f"padding: 8px 10px; color: {t['text_muted']}; "
                f"background: {t['card']}; font-size: 12px;"
            )

    # --- model list & info popups ------------------------------------------

    def _refresh_model_items(self) -> None:
        """(Re)fill the model list; keeps the user's choice when possible."""
        current = self.model_box.currentData() or SETTINGS.value("model", "Quick")
        self.model_box.blockSignals(True)
        self.model_box.clear()
        for key in MODELS:
            self.model_box.addItem(model_label(key, self.show_technical), key)
            position = self.model_box.count() - 1
            self.model_box.setItemData(
                position,
                f"{key}: {MODELS[key]['tagline']}\n"
                f"Download {MODELS[key]['size_mb']} MB · {MODELS[key]['speed']}",
                Qt.ItemDataRole.ToolTipRole,
            )
        index = self.model_box.findData(current)
        self.model_box.setCurrentIndex(index if index >= 0 else 0)
        self.model_box.blockSignals(False)
        self._update_model_hint()

    def _selected_model(self) -> str:
        return self.model_box.currentData() or "Quick"

    def _update_model_hint(self) -> None:
        key = self._selected_model()
        meta = MODELS[key]
        cached = model_is_downloaded(meta["session"])
        prefix = "Ready offline" if cached else f"First run downloads ~{meta['size_mb']} MB"
        self.model_hint.setText(f"{prefix} · {meta['tagline']}")

    def show_model_info(self) -> None:
        key = self._selected_model()
        QMessageBox.information(self, f"{key} — Model info", model_info_text(key))

    def show_refinement_info(self) -> None:
        button = self.refine_group.checkedButton()
        current = button.text() if button is not None else "Normal"
        lines = [
            f"Currently selected: {current}\n{REFINEMENT_DETAILS[current]}\n",
            "All options:",
        ]
        for label, desc in REFINEMENT_DETAILS.items():
            lines.append(f"• {label}: {desc}")
        lines.append(
            "\nBackground colour spill on soft edges is always cleaned "
            "automatically so blue/green fringes around hair are removed."
        )
        QMessageBox.information(self, "Edge refinement", "\n".join(lines))

    def show_format_info(self) -> None:
        current = self.format_box.currentText()
        lines = [
            f"Currently selected: {current}\n{FORMATS[current]}\n",
            "Available formats:",
        ]
        for label, desc in FORMATS.items():
            lines.append(f"• {label}: {desc}")
        QMessageBox.information(self, "Save format", "\n".join(lines))

    # --- settings ----------------------------------------------------------

    def open_settings(self) -> None:
        dialog = SettingsDialog(self, self.show_technical, self.dark_mode,
                                self.border_radius)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.show_technical = dialog.show_technical()
            SETTINGS.setValue("show_technical", self.show_technical)
            self._refresh_model_items()

            new_dark = dialog.dark_mode()
            if new_dark != self.dark_mode:
                self.dark_mode = new_dark
                SETTINGS.setValue("dark_mode", self.dark_mode)

            new_radius = dialog.border_radius()
            if new_radius != self.border_radius:
                self.border_radius = new_radius
                SETTINGS.setValue("border_radius", self.border_radius)

            self._apply_theme()

    def _build_preview_panel(self) -> QWidget:
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setSpacing(12)
        layout.setContentsMargins(0, 0, 0, 0)

        self.compare = CompareView(dark=self.dark_mode, radius=self.border_radius)
        layout.addWidget(self.compare, stretch=1)

        return panel

    # --- queue handling ----------------------------------------------------

    def add_paths(self, paths: list[Path]) -> None:
        for path in paths:
            if path.is_dir():
                self.add_paths(sorted(path.iterdir()))
                continue
            if path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            if path.resolve() in (p.resolve() for p in self.files):
                continue
            self.files.append(path)
            self.file_list.addItem(path.name)

        if self.file_list.currentRow() < 0 and self.file_list.count():
            self.file_list.setCurrentRow(0)
        self.status.setText(f"{len(self.files)} image(s) queued")
        self._update_buttons()

    def choose_files(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(
            self, "Choose photos", str(Path.home()),
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if names:
            self.add_paths([Path(n) for n in names])

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder of photos",
                                                  str(Path.home()))
        if folder:
            self.add_paths([Path(folder)])

    def choose_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Choose output folder", str(Path(self.output_edit.text()).parent)
        )
        if folder:
            self.output_edit.setText(folder)

    def clear_queue(self) -> None:
        self.files.clear()
        self.outputs.clear()
        self.file_list.clear()
        self.compare.set_before(None)
        self.compare.set_after(None)
        self.progress.setValue(0)
        self.status.setText("Ready")
        self._update_buttons()

    def _update_buttons(self) -> None:
        busy = self.worker is not None and self.worker.isRunning()
        self.run_button.setEnabled(bool(self.files) and not busy)
        self.cancel_button.setEnabled(busy)
        # Do not let the user change model/quality mid-batch.
        self.options_card.setEnabled(not busy)

    # --- preview -----------------------------------------------------------

    def _show_selected_preview(self) -> None:
        row = self.file_list.currentRow()
        if row < 0 or row >= len(self.files):
            self.compare.set_before(None)
            self.compare.set_after(None)
            return
        source = self.files[row]
        self.compare.set_before(str(source))

        out = self.outputs.get(str(source))
        self.compare.set_after(out)

    # --- processing --------------------------------------------------------

    def _refinement(self) -> tuple[bool, bool]:
        """(alpha_matting, post_process_mask) for the checked segment button."""
        button = self.refine_group.checkedButton()
        label = button.text() if button is not None else "Normal"
        return REFINEMENTS.get(label, (False, False))

    def start_processing(self) -> None:
        if not self.files or (self.worker and self.worker.isRunning()):
            return

        model_key = self._selected_model()
        model = MODELS[model_key]

        SETTINGS.setValue("model", model_key)

        out_dir = Path(self.output_edit.text()).expanduser()
        fmt = "WebP" if self.format_box.currentText().startswith("WebP") else "PNG"
        alpha, clean = self._refinement()

        self._problems = []
        self._cancel_requested = False

        self.progress.setMaximum(len(self.files))
        self.progress.setValue(0)
        self.status.setText("Starting...")
        self.run_button.setEnabled(False)
        self.cancel_button.setEnabled(True)

        # If model not downloaded, show download dialog first; it stays open
        # while the model downloads so the user sees progress.
        if not model_is_downloaded(model["session"]):
            self._download_dialog = DownloadDialog(
                self, model_key, model, self.dark_mode
            )
            self._download_dialog.download_started.connect(
                lambda: self._start_worker(model, out_dir, fmt, alpha, clean)
            )
            self._download_dialog.show()
            return

        self._start_worker(model, out_dir, fmt, alpha, clean)

    def _start_worker(self, model, out_dir, fmt, alpha, clean) -> None:
        self.worker = Worker(
            files=list(self.files),
            model=model["session"],
            out_dir=out_dir,
            fmt=fmt,
            alpha_matting=alpha,
            post_process_mask=clean,
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.saved.connect(self._on_saved)
        self.worker.problem.connect(self._on_problem)
        self.worker.done.connect(self._on_done)
        self.worker.finished.connect(self._update_buttons)
        # Close the download dialog once the worker finishes (model downloaded).
        if getattr(self, "_download_dialog", None) is not None:
            dialog = self._download_dialog
            self.worker.model_loaded.connect(
                lambda dialog=dialog: self._on_model_loaded(dialog)
            )
        self.worker.start()

    def _on_model_loaded(self, dialog: DownloadDialog) -> None:
        dialog.finish_download(True)
        if self._download_dialog is dialog:
            self._download_dialog = None
        model_name = self._selected_model()
        self.status.setText(f"{model_name} model downloaded and ready")

    def cancel_processing(self) -> None:
        """Stop after the image that is currently being processed."""
        if self.worker and self.worker.isRunning():
            self._cancel_requested = True
            self.worker.requestInterruption()
            self.cancel_button.setEnabled(False)
            self.status.setText("Stopping after the current image...")

    def open_output_folder(self) -> None:
        folder = Path(self.output_edit.text()).expanduser()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _on_progress(self, done: int, total: int, name: str) -> None:
        self.progress.setMaximum(total)
        self.progress.setValue(done)
        self.status.setText(f"Working: {name}")

    def _on_saved(self, source: str, output: str) -> None:
        self.outputs[source] = output
        if 0 <= int(self.file_list.currentRow()) < len(self.files):
            current = str(self.files[self.file_list.currentRow()])
            if current == source:
                self._show_selected_preview()

    def _on_problem(self, message: str) -> None:
        self._problems.append(message)
        self.status.setText(f"Warning: {message.splitlines()[0][:80]}")

    def _on_done(self, ok: int, failed: int) -> None:
        # A failed model load never emits model_loaded. Close its dialog before
        # showing the worker's error details.
        if self._download_dialog is not None:
            self._download_dialog.finish_download(False)
            self._download_dialog = None

        self.progress.setValue(self.progress.maximum())
        self.cancel_button.setEnabled(False)
        self._update_model_hint()

        if self._cancel_requested:
            self.status.setText(f"Cancelled: {ok} image(s) saved")
        elif failed:
            self.status.setText(f"Finished: {ok} saved, {failed} failed")

            # Show which files failed, with the full error under "Details".
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("Finished with errors")
            box.setText(f"{ok} image(s) saved, {failed} failed.")
            preview = "\n".join("- " + p.splitlines()[0] for p in self._problems[:5])
            box.setInformativeText("Failed files:\n" + preview)
            box.setDetailedText("\n\n".join(self._problems))
            box.exec()
        else:
            self.status.setText(f"Finished: {ok} image(s) saved")

        self.worker = None
        self._show_selected_preview()
        self._update_buttons()

    # --- drag & drop -------------------------------------------------------

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            self._set_drop_highlight(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self._set_drop_highlight(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        self._set_drop_highlight(False)
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls()
                 if u.isLocalFile()]
        self.add_paths(paths)
        event.acceptProposedAction()

    # --- shutdown ----------------------------------------------------------

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.worker and self.worker.isRunning():
            answer = QMessageBox.question(
                self, "Still working",
                "A batch is still running. Stop and quit?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.worker.requestInterruption()
            self.worker.wait(3000)
        event.accept()


def _ensure_std_streams() -> None:
    """Give libraries a valid stdout/stderr in windowed builds.

    A PyInstaller windowed app on Windows has sys.stdout and sys.stderr set to
    None. Model download helpers (tqdm/pooch) write progress there and would
    crash with "'NoneType' object has no attribute 'write'".
    """
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(
                sys,
                name,
                open(os.devnull, "w", encoding="utf-8", errors="ignore"),
            )


def _smoke_report(message: str) -> None:
    """Report a smoke-test result even when the build has no console.

    Set FLOWNEX_SMOKE_REPORT to also write a file that CI can read.
    """
    report = os.environ.get("FLOWNEX_SMOKE_REPORT")
    if report:
        try:
            Path(report).write_text(message + "\n", encoding="utf-8")
        except OSError:
            pass
    try:
        print(message, file=sys.stdout or sys.stderr)
    except Exception:
        pass


def run_smoke_test() -> int:
    """Headless self-check used to verify the packaged build.

    It loads a model and removes the background from a tiny generated image,
    so a broken bundle (for example missing package metadata) is caught
    without opening the window.
    """
    try:
        from rembg import new_session, remove

        source = io.BytesIO()
        Image.new("RGB", (64, 64), (220, 30, 30)).save(source, "PNG")
        result = remove(source.getvalue(), session=new_session("u2netp"))
        if not result:
            raise RuntimeError("background removal returned no data")
        _smoke_report("SMOKE OK")
        return 0
    except Exception as exc:  # noqa: BLE001 - we want the reason reported
        _smoke_report(f"SMOKE FAILED: {exc}")
        return 1


def main() -> int:
    _ensure_std_streams()
    if "--smoke-test" in sys.argv:
        return run_smoke_test()
    app = QApplication(sys.argv)
    app.setApplicationName("Flownex Background Remover")
    apply_theme(app, SETTINGS.value("dark_mode", False, type=bool))
    app.setWindowIcon(window_icon())
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
