#!/usr/bin/env python3
"""app.py - STAGE 3: Flownex background remover GUI (PySide6).

Single-file desktop app:
  * drag & drop photos (or add a folder)
  * remove the background in a background thread (UI never freezes)
  * progress bar + per-file status
  * before/after preview
  * model choice, alpha matting, output folder, PNG or WebP output

Run:
    python app.py

Notes:
  * Everything runs offline after the models are downloaded once.
  * rembg is used as a library only.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
    QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

# --- configuration ---------------------------------------------------------

# Label shown in the dropdown -> rembg model name
# Sizes are the one-time model download, cached in ~/.rembg/models afterwards.
MODELS = {
    "Fast — 4 MB": "u2netp",
    "High quality — 168 MB": "u2net",
    "People — 168 MB": "u2net_human_seg",
    "Best hair (slow) — 214 MB": "birefnet-general-lite",
}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
DEFAULT_OUTPUT = Path.home() / "Pictures" / "flownex_nobg"

# UI label -> (alpha_matting, post_process_mask)
# Background colour spill on soft edges is always removed (decontaminate=True),
# which is the cheapest big win for hair; alpha matting does its own unmixing.
REFINEMENTS = {
    "Standard (fast)": (False, False),
    "Sharpen edges (fast)": (False, True),
    "Alpha matting (slow)": (True, False),
}


# --- helpers ---------------------------------------------------------------

def window_icon() -> QIcon:
    """Icon file from the repo (source) or from the PyInstaller bundle."""
    if getattr(sys, "frozen", False):
        path = Path(getattr(sys, "_MEIPASS")) / "flownex.png"
    else:
        path = Path(__file__).parent / "packaging" / "flownex.png"
    return QIcon(str(path)) if path.exists() else QIcon()


def unique_path(folder: Path, stem: str, suffix: str) -> Path:
    """photo.png -> photo_nobg.png, photo_nobg (1).png if that exists."""
    candidate = folder / f"{stem}_nobg{suffix}"
    counter = 1
    while candidate.exists():
        candidate = folder / f"{stem}_nobg ({counter}){suffix}"
        counter += 1
    return candidate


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
            from rembg import new_session

            self.progress.emit(0, len(self.files), f"Loading model {self.model}...")
            session = new_session(self.model)  # first use downloads the model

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


# --- preview widget --------------------------------------------------------

class PreviewLabel(QLabel):
    """Shows an image scaled to fit, optionally on a transparency checkerboard."""

    def __init__(self, placeholder: str, checker: bool = False) -> None:
        super().__init__(placeholder)
        self.checker = checker
        self._source: QPixmap | None = None
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(220, 260)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet("color:#888; background:#fafafa;")

    def set_image(self, path: str | None) -> None:
        if path is None:
            self._source = None
            self.setPixmap(QPixmap())
            self.setText("No image")
            return
        self._source = QPixmap(path)
        self.setText("")
        self._render()

    def _render(self) -> None:
        if self._source is None or self._source.isNull():
            return
        target = self.contentsRect().size()
        scaled = self._source.scaled(
            target, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        if not self.checker:
            self.setPixmap(scaled)
            return

        # Draw a checkerboard under the transparent parts.
        canvas = QPixmap(scaled.size())
        painter = QPainter(canvas)
        cell = 14
        painter.fillRect(canvas.rect(), QColor(245, 245, 245))
        for y in range(0, canvas.height(), cell):
            for x in range(0, canvas.width(), cell):
                if (x // cell + y // cell) % 2:
                    painter.fillRect(x, y, cell, cell, QColor(215, 215, 215))
        painter.drawPixmap(0, 0, scaled)
        painter.end()
        self.setPixmap(canvas)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        self._render()


# --- main window -----------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Flownex Background Remover")
        self.resize(1150, 720)
        self.setAcceptDrops(True)

        self.files: list[Path] = []
        self.outputs: dict[str, str] = {}   # input path -> last output path
        self.worker: Worker | None = None
        self._problems: list[str] = []      # per-file errors of the last run
        self._cancel_requested = False

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(16)

        root.addWidget(self._build_left_panel())
        root.addWidget(self._build_preview_panel(), stretch=1)
        self.setCentralWidget(central)

        self._update_buttons()

    # --- UI construction ---------------------------------------------------

    def _build_left_panel(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(380)
        layout = QVBoxLayout(panel)
        layout.setSpacing(10)

        hint = QLabel("Drag & drop photos here\n(or use the buttons below)")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet(
            "border:2px dashed #b0b0b0; border-radius:8px;"
            "padding:18px; color:#666;"
        )
        layout.addWidget(hint)

        self.file_list = QListWidget()
        self.file_list.currentRowChanged.connect(self._show_selected_preview)
        layout.addWidget(self.file_list, stretch=1)

        row = QHBoxLayout()
        add_files = QPushButton("Add images...")
        add_files.clicked.connect(self.choose_files)
        add_folder = QPushButton("Add folder...")
        add_folder.clicked.connect(self.choose_folder)
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self.clear_queue)
        row.addWidget(add_files)
        row.addWidget(add_folder)
        row.addWidget(clear_btn)
        layout.addLayout(row)

        # --- options ---
        layout.addWidget(QLabel("Model"))
        self.model_box = QComboBox()
        self.model_box.addItems(MODELS.keys())
        self.model_box.setToolTip(
            "Downloaded once on first use, then works fully offline.\n"
            "Fast = u2netp (4 MB)\n"
            "High quality = u2net (168 MB)\n"
            "People = u2net_human_seg (168 MB)\n"
            "Best hair = birefnet-general-lite (214 MB)\n"
            "On old CPUs 'Best hair' can take ~30-60 s per photo."
        )
        layout.addWidget(self.model_box)

        layout.addWidget(QLabel("Edge refinement"))
        self.refine_box = QComboBox()
        self.refine_box.addItems(REFINEMENTS.keys())
        self.refine_box.setToolTip(
            "Background colour is always cleaned off the edges (stops the blue/green\n"
            "fringe around hair).\n"
            "Sharpen edges: removes small mask specks too (fast).\n"
            "Alpha matting: softest hair/fur edges, much slower on big photos."
        )
        layout.addWidget(self.refine_box)

        layout.addWidget(QLabel("Output format"))
        self.format_box = QComboBox()
        self.format_box.addItems(["PNG (transparent)", "WebP (smaller)"])
        layout.addWidget(self.format_box)

        layout.addWidget(QLabel("Output folder"))
        folder_row = QHBoxLayout()
        self.output_edit = QLineEdit(str(DEFAULT_OUTPUT))
        browse = QPushButton("Browse...")
        browse.clicked.connect(self.choose_output_dir)
        folder_row.addWidget(self.output_edit)
        folder_row.addWidget(browse)
        layout.addLayout(folder_row)

        self.progress = QProgressBar()
        self.progress.setValue(0)
        layout.addWidget(self.progress)

        self.status = QLabel("Ready")
        layout.addWidget(self.status)

        button_row = QHBoxLayout()
        self.run_button = QPushButton("Remove background")
        self.run_button.setMinimumHeight(42)
        self.run_button.clicked.connect(self.start_processing)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setMinimumHeight(42)
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_processing)
        button_row.addWidget(self.run_button, stretch=2)
        button_row.addWidget(self.cancel_button, stretch=1)
        layout.addLayout(button_row)

        self.open_button = QPushButton("Open output folder")
        self.open_button.clicked.connect(self.open_output_folder)
        layout.addWidget(self.open_button)

        return panel

    def _build_preview_panel(self) -> QWidget:
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setSpacing(10)

        before_box = QVBoxLayout()
        before_box.addWidget(QLabel("Before"))
        self.before = PreviewLabel("Select a photo to preview")
        before_box.addWidget(self.before)
        layout.addLayout(before_box)

        after_box = QVBoxLayout()
        after_box.addWidget(QLabel("After"))
        self.after = PreviewLabel("Result appears here", checker=True)
        after_box.addWidget(self.after)
        layout.addLayout(after_box)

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
        self.before.set_image(None)
        self.after.set_image(None)
        self.progress.setValue(0)
        self.status.setText("Ready")
        self._update_buttons()

    def _update_buttons(self) -> None:
        busy = self.worker is not None and self.worker.isRunning()
        self.run_button.setEnabled(bool(self.files) and not busy)
        self.cancel_button.setEnabled(busy)

    # --- preview -----------------------------------------------------------

    def _show_selected_preview(self) -> None:
        row = self.file_list.currentRow()
        if row < 0 or row >= len(self.files):
            return
        source = str(self.files[row])
        self.before.set_image(source)
        self.after.set_image(self.outputs.get(source))

    # --- processing --------------------------------------------------------

    def start_processing(self) -> None:
        if not self.files or (self.worker and self.worker.isRunning()):
            return

        out_dir = Path(self.output_edit.text()).expanduser()
        fmt = "WebP" if self.format_box.currentText().startswith("WebP") else "PNG"
        alpha, clean = REFINEMENTS[self.refine_box.currentText()]

        self._problems = []
        self._cancel_requested = False

        self.progress.setMaximum(len(self.files))
        self.progress.setValue(0)
        self.status.setText("Starting...")
        self.run_button.setEnabled(False)
        self.cancel_button.setEnabled(True)

        self.worker = Worker(
            files=list(self.files),
            model=MODELS[self.model_box.currentText()],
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
        self.worker.start()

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
        if int(self.file_list.currentRow()) < len(self.files):
            current = str(self.files[self.file_list.currentRow()])
            if current == source:
                self.after.set_image(output)

    def _on_problem(self, message: str) -> None:
        self._problems.append(message)
        self.status.setText(f"Warning: {message.splitlines()[0][:80]}")

    def _on_done(self, ok: int, failed: int) -> None:
        self.progress.setValue(self.progress.maximum())
        self.cancel_button.setEnabled(False)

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
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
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


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Flownex Background Remover")
    app.setWindowIcon(window_icon())
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
