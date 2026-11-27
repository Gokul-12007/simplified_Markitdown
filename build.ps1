param(
    [Parameter(Mandatory = $true)]
    [string]$TesseractHome
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath (Join-Path $TesseractHome 'tesseract.exe'))) {
    throw "TesseractHome must contain tesseract.exe: $TesseractHome"
}

uv sync --group dev
uv run --group dev pyinstaller --noconfirm --windowed --name MarkItDownDesktop --collect-all markitdown --collect-all fitz src/markitdown_desktop/app.py
Copy-Item -LiteralPath $TesseractHome -Destination 'dist\MarkItDownDesktop\tesseract' -Recurse -Force
Write-Host 'Build complete: dist\MarkItDownDesktop\MarkItDownDesktop.exe'
