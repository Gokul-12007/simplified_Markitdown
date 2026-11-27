# simplified_Markitdown
Offline, local-first document-to-Markdown converter powered by MarkItDown and Tesseract OCR—keeping files private while avoiding cloud AI costs.

A private Windows app that converts supported documents to Markdown. Files remain on the computer. It uses Microsoft MarkItDown for standard files and local Tesseract OCR only for PDFs that do not contain extractable text.

## Download

For normal use, download **`MarkItDownDesktop-win64.zip`** from the repository's [Releases](../../releases) page, extract it, and double-click `MarkItDownDesktop.exe`. The release bundle includes Python dependencies and Tesseract; no separate Python or OCR installation is required.

## Use the app

1. Start the application.
2. Drag files into the drop zone, or click **Add files** and choose them from Windows Explorer.
3. Review the queue. Unsupported documents are reported immediately and are not added.
4. Click **Convert to Markdown**.
5. If an output already exists, choose whether to replace it.
6. Converted files are saved beside their sources with an `.md` extension. Select a file row and click **Open output folder** to open its destination. Hover over a completed status to see the exact saved path.

### OCR and handwriting notice

Text-based PDFs use fast local text extraction. Image-only/scanned PDFs fall back to local Tesseract OCR; other supported document formats use MarkItDown. Handwritten text, low-quality scans, unusual fonts, tables, and complex layouts may be recognized incorrectly. Always review OCR-generated Markdown before relying on it. OCR is considerably slower than direct text extraction because each scanned page must be rendered and recognized.

## Install for development

### Prerequisites

- Windows 10/11
- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- [Tesseract OCR for Windows](https://github.com/UB-Mannheim/tesseract/wiki), added to the system `PATH`

### Run

```powershell
uv sync
uv run markitdown-desktop
```

If `uv` is unavailable, create a virtual environment and install the project with `pip install -e .`.

### Start it every day

After the first-time setup, double-click **`Start MarkItDown.bat`** in this project folder. It starts the app without opening a terminal window.

If Windows displays a security prompt, confirm that the file is located in this project folder and choose **Run**. If the launcher says the app is not set up yet, complete the development installation steps above first.

## Debugging

### Tesseract is not found

Install Tesseract, then close and reopen PowerShell/the app so `PATH` refreshes. Verify it with:

```powershell
tesseract --version
```

If it is installed in a non-standard location, set `pytesseract.pytesseract.tesseract_cmd` in `src/markitdown_desktop/app.py` to the full `tesseract.exe` path before building.

### A document fails to convert

- Confirm the file opens normally in its source application.
- Ensure the file is not password-protected.
- Try a copy in a local folder with a short path.
- For a scan, ensure Tesseract is installed and review the OCR output; recognition quality depends on the source scan.
- Hover over the failed status in the queue to see the captured error detail.

### High memory usage

The app processes one document at a time; scanned PDF OCR renders one page at a time. Close other memory-intensive software and use a lower-resolution source scan if conversion fails. Do not run multiple app instances for large documents.

## Create a distributable build

Run:

```powershell
.\build.ps1
```

Build with the Tesseract folder you intend to ship:

```powershell
.\build.ps1 -TesseractHome 'C:\Program Files\Tesseract-OCR'
```

The release folder is placed under `dist\MarkItDownDesktop`; distribute the entire folder in an installer, including its `tesseract` subfolder. End users do not need Python or a separate Tesseract install. Verify Tesseract's Apache-2.0 license notice and the licenses of any bundled language-data files before public release.

## Release checklist

- Test DOCX, XLSX, PPTX, text PDF, scanned PDF, and unsupported inputs.
- Test an existing `.md` output and decline/approve overwriting it.
- Test a target Windows machine without Python installed.
- Code-sign the installer/executable before public distribution.

## Git

The repository ignores local virtual environments, generated Python files, build output, logs, and local environment configuration. Before your first commit, review the pending files with `git status` and commit only the application source, launcher, build script, README, and project configuration.
