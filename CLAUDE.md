# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

word2md — converts Word (.docx) and PDF files to Markdown. Images are extracted and embedded as Base64 data URIs. Desktop GUI built with Python + PyQt6, packaged via PyInstaller as a portable executable.

## Commands

```bash
pip install -r requirements.txt    # Install dependencies
python main.py                     # Run the GUI
python build.py                    # Install deps + PyInstaller build
pyinstaller word2md.spec --clean   # Manual PyInstaller build
```

## Architecture

```
main.py                          # Entry point, QApplication init
converter/
  image_handler.py               # Image extraction + Base64 encoding
  docx_converter.py              # .docx → Markdown (headings, tables, images, formatting)
  pdf_converter.py               # .pdf → Markdown (font-size heading detection, text blocks)
gui/
  main_window.py                 # PyQt6 main window, drop zone, preview pane, buttons
  converter_thread.py            # QThread for non-blocking conversion
  styles.qss                     # Catppuccin Mocha themed Qt stylesheet
```

**Flow**: User drops/selects file → `ConverterThread` spawns in background → dispatches to `convert_docx()` or `convert_pdf()` → returns Markdown string → displayed in preview `QTextEdit`.

**Image handling**: Images are extracted from the docx zip or PDF stream, converted to PNG via Pillow, Base64-encoded, and embedded as `![image](data:image/png;base64,...)` in the Markdown output.

**PDF structure detection**: Collects all font sizes across the document, computes the mode as body size, then classifies lines as headings (≥1.15× body size) or body text. Bold+larger text → h3, ≥1.4× → h2.

## Dependencies

PyQt6, python-docx, PyMuPDF, Pillow, pyinstaller (see requirements.txt)
