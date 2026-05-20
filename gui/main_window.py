import os
from pathlib import Path

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTextEdit, QProgressBar,
    QFileDialog, QFrame, QStatusBar, QApplication,
    QMessageBox,
)
from PyQt6.QtCore import Qt, QMimeData, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QFont

from .converter_thread import ConverterThread


class DropZone(QFrame):
    fileDropped = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.icon_label = QLabel("⬇")  # ⬇
        self.icon_label.setStyleSheet("font-size: 48px; color: #6c7086;")
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.icon_label)

        self.main_label = QLabel("Drop file here")
        self.main_label.setObjectName("dropLabel")
        self.main_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.main_label)

        self.sub_label = QLabel("Supports .docx and .pdf files")
        self.sub_label.setObjectName("dropSubLabel")
        self.sub_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.sub_label)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("dragOver", True)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragLeaveEvent(self, event):
        self.setProperty("dragOver", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent):
        self.setProperty("dragOver", False)
        self.style().unpolish(self)
        self.style().polish(self)

        for url in event.mimeData().urls():
            path = url.toLocalFile()
            ext = Path(path).suffix.lower()
            if ext in (".docx", ".pdf"):
                self.fileDropped.emit(path)
                return

    def mousePressEvent(self, event):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select File", "",
            "Documents (*.docx *.pdf);;Word Files (*.docx);;PDF Files (*.pdf)"
        )
        if path:
            self.fileDropped.emit(path)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Word2MD — Document to Markdown Converter")
        self.setMinimumSize(900, 700)
        self.resize(960, 760)

        self.current_file: str | None = None
        self.markdown_result: str | None = None
        self.thread: ConverterThread | None = None

        self._setup_ui()
        self._load_stylesheet()

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(16)

        # ---- Drop zone ----
        self.drop_zone = DropZone()
        self.drop_zone.fileDropped.connect(self.on_file_selected)
        root.addWidget(self.drop_zone)

        # ---- File info bar ----
        self.file_info = QFrame()
        self.file_info.setObjectName("fileInfoFrame")
        info_layout = QHBoxLayout(self.file_info)
        info_layout.setContentsMargins(16, 10, 16, 10)

        self.file_name_label = QLabel("No file selected")
        self.file_name_label.setObjectName("fileNameLabel")
        info_layout.addWidget(self.file_name_label)

        self.file_meta_label = QLabel("")
        self.file_meta_label.setObjectName("fileMetaLabel")
        info_layout.addWidget(self.file_meta_label)

        info_layout.addStretch()

        self.select_btn = QPushButton("Select File")
        self.select_btn.setObjectName("selectBtn")
        self.select_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.select_btn.clicked.connect(self.drop_zone.mousePressEvent)
        info_layout.addWidget(self.select_btn)

        self.file_info.setVisible(False)
        root.addWidget(self.file_info)

        # ---- Action buttons ----
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        self.convert_btn = QPushButton("Convert")
        self.convert_btn.setObjectName("convertBtn")
        self.convert_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.convert_btn.setEnabled(False)
        self.convert_btn.clicked.connect(self.on_convert)
        btn_row.addWidget(self.convert_btn)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # indeterminate
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedHeight(6)
        btn_row.addWidget(self.progress_bar)

        btn_row.addStretch()

        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setObjectName("copyBtn")
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.setEnabled(False)
        self.copy_btn.clicked.connect(self.on_copy)
        btn_row.addWidget(self.copy_btn)

        self.save_btn = QPushButton("Save Markdown")
        self.save_btn.setObjectName("saveBtn")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self.on_save)
        btn_row.addWidget(self.save_btn)

        root.addLayout(btn_row)

        # ---- Preview ----
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("Converted Markdown will appear here...")
        root.addWidget(self.preview, stretch=1)

        # ---- Status bar ----
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready — drop a .docx or .pdf file to begin")

    def _load_stylesheet(self):
        qss_path = Path(__file__).parent / "styles.qss"
        if qss_path.exists():
            self.setStyleSheet(qss_path.read_text(encoding="utf-8"))

    def on_file_selected(self, path: str):
        self.current_file = path
        file_path = Path(path)
        size_kb = file_path.stat().st_size / 1024
        ext = file_path.suffix.upper().lstrip(".")

        self.file_name_label.setText(file_path.name)
        self.file_meta_label.setText(f"{ext}  |  {size_kb:.1f} KB")
        self.file_info.setVisible(True)
        self.drop_zone.setVisible(False)
        self.convert_btn.setEnabled(True)
        self.preview.clear()
        self.status_bar.showMessage(f"Selected: {file_path.name} — Click Convert to proceed")

    def on_convert(self):
        if not self.current_file:
            return

        self.convert_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.status_bar.showMessage("Converting...")

        self.thread = ConverterThread(self.current_file)
        self.thread.finished.connect(self._on_conversion_done)
        self.thread.error.connect(self._on_conversion_error)
        self.thread.start()

    def _on_conversion_done(self, md_text: str):
        self.markdown_result = md_text
        self.preview.setPlainText(md_text)
        self.progress_bar.setVisible(False)
        self.convert_btn.setEnabled(True)
        self.copy_btn.setEnabled(True)
        self.save_btn.setEnabled(True)

        lines = md_text.count("\n") + 1
        chars = len(md_text)
        self.status_bar.showMessage(
            f"Conversion complete — {lines} lines, {chars:,} characters"
        )

    def _on_conversion_error(self, error_msg: str):
        self.progress_bar.setVisible(False)
        self.convert_btn.setEnabled(True)
        self.status_bar.showMessage(f"Error: {error_msg}")

        QMessageBox.critical(
            self, "Conversion Error",
            f"Failed to convert the file.\n\n{error_msg}"
        )

    def on_copy(self):
        if self.markdown_result:
            QApplication.clipboard().setText(self.markdown_result)
            self.status_bar.showMessage("Markdown copied to clipboard")

    def on_save(self):
        if not self.markdown_result:
            return

        default_name = ""
        if self.current_file:
            default_name = Path(self.current_file).stem + ".md"

        path, _ = QFileDialog.getSaveFileName(
            self, "Save Markdown", default_name,
            "Markdown Files (*.md);;All Files (*)"
        )
        if path:
            Path(path).write_text(self.markdown_result, encoding="utf-8")
            self.status_bar.showMessage(f"Saved to {path}")

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            ext = Path(path).suffix.lower()
            if ext in (".docx", ".pdf"):
                self.on_file_selected(path)
                return
