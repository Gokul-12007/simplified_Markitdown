from __future__ import annotations

import io
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz
import pytesseract
from PIL import Image
from markitdown import MarkItDown
from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QUrl


SUPPORTED_EXTENSIONS = {
    ".pdf", ".docx", ".xlsx", ".xls", ".pptx", ".html", ".htm", ".csv",
    ".json", ".xml", ".txt", ".md", ".epub", ".jpg", ".jpeg", ".png",
    ".gif", ".bmp", ".tif", ".tiff", ".wav", ".mp3", ".zip",
}
OCR_FALLBACK_MINIMUM = 40


def configure_tesseract() -> None:
    """Prefer the OCR binary bundled beside the packaged executable."""
    configured = os.environ.get("TESSERACT_CMD")
    bundled = Path(sys.executable).resolve().parent / "tesseract" / "tesseract.exe"
    installed = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR" / "tesseract.exe"
    if configured:
        pytesseract.pytesseract.tesseract_cmd = configured
    elif getattr(sys, "frozen", False) and bundled.is_file():
        pytesseract.pytesseract.tesseract_cmd = str(bundled)
    elif installed.is_file():
        pytesseract.pytesseract.tesseract_cmd = str(installed)


@dataclass
class Job:
    source: Path
    status: str = "Ready"
    detail: str = ""

    @property
    def output(self) -> Path:
        return self.source.with_suffix(".md")


def is_supported(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS


def ocr_pdf(path: Path) -> str:
    """OCR one page at a time to keep peak memory bounded."""
    try:
        pytesseract.get_tesseract_version()
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError(
            "Tesseract OCR is not installed or cannot be found. Install it, then restart the app."
        ) from exc

    pages: list[str] = []
    with fitz.open(path) as document:
        for number, page in enumerate(document, start=1):
            pixmap = page.get_pixmap(matrix=fitz.Matrix(300 / 72, 300 / 72), alpha=False)
            image_bytes = pixmap.tobytes("png")
            with Image.open(io.BytesIO(image_bytes)) as image:
                text = pytesseract.image_to_string(image).strip()
            pages.append(f"## Page {number}\n\n{text or '[No text recognized]'}")
            del pixmap, image_bytes
    return "\n\n".join(pages) + "\n"


def extract_text_pdf(path: Path) -> str:
    """Fast local text extraction for normal PDFs.

    MarkItDown's PDF converter performs expensive table analysis on every page.
    PyMuPDF preserves the readable text needed for Markdown substantially faster.
    """
    pages: list[str] = []
    with fitz.open(path) as document:
        for page in document:
            text = page.get_text("text").strip()
            if text:
                pages.append(text)
    return "\n\n".join(pages) + "\n"


class ConvertWorker(QObject):
    started = Signal(int, str)
    finished = Signal(int, bool, str)
    complete = Signal()

    def __init__(self, jobs: list[Job]) -> None:
        super().__init__()
        self.jobs = jobs

    def run(self) -> None:
        converter: MarkItDown | None = None
        for index, job in enumerate(self.jobs):
            try:
                if job.source.suffix.lower() == ".pdf":
                    self.started.emit(index, "Extracting PDF text")
                    markdown = extract_text_pdf(job.source)
                    if len(markdown.strip()) < OCR_FALLBACK_MINIMUM:
                        self.started.emit(index, "Running local OCR")
                        markdown = ocr_pdf(job.source)
                        detail = "OCR conversion complete — review recognized text."
                    else:
                        detail = "Fast local PDF conversion complete"
                else:
                    self.started.emit(index, "Converting")
                    if converter is None:
                        converter = MarkItDown()
                    markdown = converter.convert_local(str(job.source)).text_content
                    detail = "Converted"
                job.output.write_text(markdown, encoding="utf-8")
                self.finished.emit(index, True, f"{detail}\nSaved to: {job.output}")
            except Exception as exc:  # Keep batch processing after an individual failure.
                self.finished.emit(index, False, f"{exc}\n{traceback.format_exc(limit=1)}")
        self.complete.emit()


class DropArea(QFrame):
    files_dropped = Signal(list)

    def __init__(self) -> None:
        super().__init__()
        self.setAcceptDrops(True)
        self.setObjectName("dropArea")
        layout = QVBoxLayout(self)
        title = QLabel("Drop documents here")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 18px; font-weight: 600;")
        layout.addWidget(title)
        subtitle = QLabel("or use Add files to choose documents")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)

    def dragEnterEvent(self, event):  # type: ignore[no-untyped-def]
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):  # type: ignore[no-untyped-def]
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        self.files_dropped.emit(paths)
        event.acceptProposedAction()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.jobs: list[Job] = []
        self.active_jobs: list[Job] = []
        self.thread: QThread | None = None
        self.worker: ConvertWorker | None = None
        self.setWindowTitle("MarkItDown Desktop")
        self.resize(900, 600)

        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setSpacing(12)

        heading = QLabel("Convert documents to Markdown")
        heading.setStyleSheet("font-size: 24px; font-weight: 700;")
        layout.addWidget(heading)
        layout.addWidget(QLabel("Files stay on this computer. Scanned PDFs use local Tesseract OCR."))

        self.drop_area = DropArea()
        self.drop_area.setMinimumHeight(120)
        self.drop_area.files_dropped.connect(self.add_paths)
        layout.addWidget(self.drop_area)

        controls = QHBoxLayout()
        self.add_button = QPushButton("Add files")
        self.add_button.clicked.connect(self.choose_files)
        self.remove_button = QPushButton("Remove selected")
        self.remove_button.clicked.connect(self.remove_selected)
        self.clear_button = QPushButton("Clear all")
        self.clear_button.clicked.connect(self.clear_jobs)
        controls.addWidget(self.add_button)
        controls.addWidget(self.remove_button)
        controls.addWidget(self.clear_button)
        controls.addStretch()
        layout.addLayout(controls)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["File", "Type", "Output", "Status"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.table)

        self.notice = QLabel("")
        self.notice.setWordWrap(True)
        self.notice.setStyleSheet("color: #9a6700;")
        layout.addWidget(self.notice)

        bottom = QHBoxLayout()
        self.convert_button = QPushButton("Convert to Markdown")
        self.convert_button.setDefault(True)
        self.convert_button.clicked.connect(self.convert)
        self.open_folder_button = QPushButton("Open output folder")
        self.open_folder_button.clicked.connect(self.open_output_folder)
        bottom.addWidget(self.convert_button)
        bottom.addWidget(self.open_folder_button)
        bottom.addStretch()
        layout.addLayout(bottom)
        self.setCentralWidget(root)
        self.setStyleSheet("#dropArea { border: 2px dashed #5b8def; border-radius: 10px; background: #f6f8ff; }")

    def choose_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Add files", "", "Documents (*.*)")
        self.add_paths([Path(path) for path in paths])

    def add_paths(self, paths: list[Path]) -> None:
        unsupported: list[str] = []
        existing = {job.source.resolve() for job in self.jobs}
        for path in paths:
            try:
                resolved = path.resolve()
            except OSError:
                unsupported.append(path.name)
                continue
            if resolved in existing:
                continue
            if not is_supported(resolved):
                unsupported.append(path.name)
                continue
            self.jobs.append(Job(resolved))
            existing.add(resolved)
        if unsupported:
            self.notice.setText(
                "Unsupported files were not added: " + ", ".join(unsupported) +
                ". MarkItDown cannot convert these file types in this release."
            )
        self.refresh_table()

    def refresh_table(self) -> None:
        self.table.setRowCount(len(self.jobs))
        for row, job in enumerate(self.jobs):
            values = [job.source.name, job.source.suffix.upper().lstrip("."), str(job.output), job.status]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(job.detail or value)
                self.table.setItem(row, column, item)

    def remove_selected(self) -> None:
        for row in sorted({item.row() for item in self.table.selectedItems()}, reverse=True):
            del self.jobs[row]
        self.refresh_table()

    def clear_jobs(self) -> None:
        self.jobs.clear()
        self.notice.clear()
        self.refresh_table()

    def convert(self) -> None:
        ready = [job for job in self.jobs if job.status == "Ready"]
        if not ready:
            QMessageBox.information(self, "No files ready", "Add supported files before converting.")
            return
        overwritten = [job for job in ready if job.output.exists()]
        if overwritten:
            answer = QMessageBox.question(
                self, "Replace existing Markdown?",
                f"{len(overwritten)} output file(s) already exist. Replace them?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                for job in overwritten:
                    job.status = "Skipped — output exists"
                ready = [job for job in ready if job not in overwritten]
                self.refresh_table()
        scanned = [job for job in ready if job.source.suffix.lower() == ".pdf"]
        if scanned:
            answer = QMessageBox.question(
                self, "Handwritten-text notice",
                "PDFs without embedded text will use local OCR. Handwritten text, low-quality scans, "
                "unusual fonts, tables, and complex layouts may contain mistakes. Review generated Markdown.\n\nContinue with OCR?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        if not ready:
            return
        self.active_jobs = ready
        self.set_controls(False)
        self.thread = QThread(self)
        self.worker = ConvertWorker(ready)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.started.connect(self.mark_started)
        self.worker.finished.connect(self.mark_finished)
        self.worker.complete.connect(self.thread.quit)
        self.worker.complete.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.conversion_complete)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def mark_started(self, index: int, status: str) -> None:
        if index < len(self.active_jobs):
            self.active_jobs[index].status = status
        self.refresh_table()

    def mark_finished(self, index: int, ok: bool, detail: str) -> None:
        if index < len(self.active_jobs):
            job = self.active_jobs[index]
            job.status = "Complete" if ok else "Failed"
            job.detail = detail
        self.refresh_table()

    def conversion_complete(self) -> None:
        self.set_controls(True)
        completed = [job for job in self.jobs if job.status == "Complete"]
        failed = [job for job in self.jobs if job.status == "Failed"]
        locations = "\n".join(f"• {job.output}" for job in completed[:5])
        more = f"\n• …and {len(completed) - 5} more" if len(completed) > 5 else ""
        if completed:
            self.notice.setText(
                f"Saved {len(completed)} Markdown file(s). Review OCR output carefully, especially handwritten text."
            )
            QMessageBox.information(
                self,
                "Conversion finished",
                f"Saved {len(completed)} Markdown file(s):\n\n{locations}{more}\n\n"
                "Select a row and click Open output folder to view its destination.",
            )
        if failed:
            failed_names = "\n".join(f"• {job.source.name}: {job.detail.splitlines()[0]}" for job in failed[:5])
            QMessageBox.warning(
                self,
                "Some files were not converted",
                f"{len(failed)} file(s) failed to convert:\n\n{failed_names}\n\n"
                "Hover over a failed status in the table for the full error.",
            )
        self.thread = None
        self.worker = None
        self.active_jobs = []

    def set_controls(self, enabled: bool) -> None:
        for button in (self.add_button, self.remove_button, self.clear_button, self.convert_button):
            button.setEnabled(enabled)

    def open_output_folder(self) -> None:
        selected_rows = {item.row() for item in self.table.selectedItems()}
        job = self.jobs[next(iter(selected_rows))] if selected_rows else (self.jobs[0] if self.jobs else None)
        if job:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(job.output.parent)))


def main() -> None:
    configure_tesseract()
    app = QApplication(sys.argv)
    app.setApplicationName("MarkItDown Desktop")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
