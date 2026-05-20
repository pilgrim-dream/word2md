from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from converter.docx_converter import convert_docx
from converter.pdf_converter import convert_pdf


class ConverterThread(QThread):
    finished = pyqtSignal(str)  # markdown text
    error = pyqtSignal(str)     # error message

    def __init__(self, file_path: str, parent=None):
        super().__init__(parent)
        self.file_path = file_path

    def run(self):
        try:
            ext = Path(self.file_path).suffix.lower()
            if ext == ".docx":
                md = convert_docx(self.file_path)
            elif ext == ".pdf":
                md = convert_pdf(self.file_path)
            else:
                self.error.emit(f"Unsupported file format: {ext}")
                return
            self.finished.emit(md)
        except Exception as e:
            self.error.emit(str(e))
