# 📝 Bignan Mancha OMR Reader

A modern PyQt5 desktop application for processing and analyzing OMR (Optical Mark Recognition) sheets with professional cross-platform build support.

## ✨ Features

- **📁 Folder Analysis** - Get comprehensive statistics about image folders
- **🖼️ Image Preview** - View images with detailed metadata and EXIF data
- **🔍 Scan Mode** - Automatic slideshow through all images (20-second intervals)
- **📊 Format Breakdown** - Detailed analysis of image formats and sizes
- **⬆️ Export Results** - Save analysis reports to text files
- **🎨 Modern UI** - Clean, responsive interface with resizable panels

## 🚀 Quick Start

### Automatic Windows setup (recommended for end users)

Download [run_app.bat](run_app.bat) and double-click it. No Git, Python,
Tesseract, Poppler, or administrator access is required beforehand.

- Requires **x64 Windows 10 version 1803 or later / Windows 11**, Windows
   PowerShell 5.1, the built-in `tar.exe`, internet access, and several GB of
   free disk space. ARM64 and 32-bit Windows are not supported.
- Downloads the public GitHub project at the launcher's **pinned commit**;
   this is a source snapshot, not a Git clone or an automatic pull of the latest branch.
- Installs isolated Python 3.12, Tesseract with English language data, Poppler,
   and the project's Python requirements under `%LOCALAPPDATA%\BignanManchaOMR`.
- Native tools and base Python live in the managed micromamba `environment`;
   all application Python packages are installed in a separate standard `.venv`.
   Every launch uses `.venv\Scripts\python.exe` and verifies that system/user-site
   packages are disabled. No shell activation or system Python is needed.
   Existing installations automatically create the venv on their next launch.
- The current download is unauthenticated, so the repository and pinned commit
   must be public for anyone to install. A private repository requires a different
   authenticated distribution flow or a separately published installer; never
   embed GitHub tokens in the launcher.
- Tests package consistency, real OCR, and PDF conversion before first launch,
   then creates a desktop shortcut.
- Configures PATH for the app automatically and adds its Tesseract/Poppler
   folder to your **user PATH** if missing. It preserves existing entries and
   does not add its Python to the global PATH. Reopen existing terminals to
   see the saved change; no manual PATH editing is needed for the app.
- Subsequent launches reuse the installation. Use `--check` to verify it,
   `--repair` to reinstall/repair it, or `--uninstall` to remove it. Uninstall
   also removes the PATH entry if this launcher added it.

The scanner does not include ML training, dataset generation, or label review.
It uses OpenCV and Tesseract for sheet processing; pandas and openpyxl support
Excel answer keys. No PyTorch installation is required.

First setup downloads Python and native processing tools. Restricted networks,
blocked PowerShell, antivirus policies, or missing Windows updates can still
prevent setup; this is not a guarantee of compatibility with every machine.
The source commit is pinned, but dependency versions are not fully locked.
Launching from a checkout still runs the downloaded snapshot, not local edits.

### Manual / developer setup

1. **Clone the repository**
   ```bash
   git clone <your-repo-url>
   cd pyqt
   ```

2. **Set up virtual environment**
   ```bash
   python -m venv qt_env
   source qt_env/bin/activate  # On Windows: qt_env\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Install system dependencies** (see System Dependencies section below)

5. **Run the application**
   ```bash
   python main.py
   ```
   Or with venv activate:
   ```bash
   source qt_env1/bin/activate && python main.py
   ```

> **Windows end users:** Prefer the automatic setup above. The manual steps
> require separately installed Python, Tesseract, and Poppler.

## 📦 Building Installers

### Quick Build (Current Platform)
```bash
./build.sh
```

### Cross-Platform Builds
```bash
python build_cross_platform.py
```

**Supported Platforms:**
- 🖥️ **Windows** - EXE with NSIS installer
- 🍎 **macOS** - DMG installer
- 🐧 **Linux** - AppImage (planned)

For detailed build instructions, see [docs/BUILD_GUIDE.md](docs/BUILD_GUIDE.md)

## 📁 Project Structure

```
├── main.py                     # Application entry point
├── requirements.txt            # Python dependencies
├── build_cross_platform.py     # Cross-platform build script
├── build_config.py            # Build configuration
├── build.sh                   # Quick build script
├── ui/                        # UI components
│   ├── main_window.py         # Main application window
│   ├── image_panel.py         # Left panel - image list
│   └── results_panel.py       # Right panel - analysis results
└── docs/                      # Documentation files
    ├── BUILD_GUIDE.md         # Detailed build instructions
    ├── WINDOWS_INSTALLER_GUIDE.md
    ├── PIPELINE_TESTING_GUIDE.md
    └── ...                    # Other documentation
```

## 🛠️ Development

### Requirements
- Python 3.9+
- PyQt5
- Pillow (PIL)

### System Dependencies

Some features require additional system-level dependencies:

#### **Tesseract OCR** (for OCR functionality)
- **Windows**: Download from [UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki)
- **macOS**: `brew install tesseract`
- **Linux**: `sudo apt-get install tesseract-ocr`

#### **Poppler** (for PDF processing)
- **Windows**: 
  1. Download from [poppler-windows releases](https://github.com/oschwartz10612/poppler-windows/releases/)
  2. Extract to `C:\Program Files\poppler` or `C:\poppler`
  3. Add the `bin` folder to your system PATH
- **macOS**: `brew install poppler`
- **Linux**: `sudo apt-get install poppler-utils`

### Running in Development
```bash
source qt_env/bin/activate
python main.py
```

### Building for Distribution
See [docs/BUILD_GUIDE.md](docs/BUILD_GUIDE.md) for platform-specific instructions.

## 📋 Usage

1. **Open Folder** - Use File → Open Folder or Ctrl+O
2. **Browse Images** - Click images in the left panel to view details
3. **Scan All** - Use "Scan All Images" for automatic slideshow
4. **Export Results** - Save analysis reports with "Upload Results"

### Single-image command

Run the existing command-line entry point to see QR status, validated identifiers,
and OMR stage results together:

```bash
python test_single_image_pipeline.py path/to/omr-image.jpg
```

QR decoding uses OpenCV and reports `not_detected`, `detected_unreadable`,
`invalid_json`, `invalid_payload`, `unsupported_version`, or `valid`. A QR failure
does not stop OMR processing.

### Sheet QR metadata capture

The default pipeline starts with `QrContextStage` (`qr_context`), which captures
the top-right QR before marker checks. It reuses the existing `OMR2` decoder and
only adds metadata for downstream stages; it does not change OCR roll fields,
student lookup, or API upload behavior.

| Context field | QR content |
| --- | --- |
| `qr_version` | `v`: payload version |
| `qr_student_code` | `s`: student code |
| `qr_exam_code` | `e`: exam code |
| `qr_exam_roll` | `r`: exam roll prefix |
| `qr_exam_number` | `n`: roll number component, preserving leading zeros |
| `qr_full_exam_roll` | Combined prefix and number |
| `qr_raw_payload` | Exact decoded text, including invalid JSON if readable |
| `qr_payload` | Validated metadata dictionary |
| `qr_capture_status`, `qr_capture_source`, `qr_capture_message` | Decode diagnostics |

Capture is non-fatal. Missing or invalid QR codes leave mapped fields as `None`;
existing OCR processing can continue. Fields are returned by the stage and merged
into the per-image pipeline context.

For an offline QR-only test across every PDF page, use
[tools/test_pdf_qr_capture.py](tools/test_pdf_qr_capture.py) with the PDF argument.
Optional `--dpi` defaults to 200; `--report` defaults to
`test_output/qr_capture_report.json`. The report contains per-page payloads and
status counts, so keep it local if it contains student identifiers. No student
API calls are made. The runner exits nonzero if any page lacks a valid capture.

Local validation of [qrtestdata/OMR-2.pdf](qrtestdata/OMR-2.pdf): **54/54 valid QR
captures (100%) at 200 DPI**, about 71 seconds including PDF rendering. This
measures QR decode and schema validation, not independent verification of printed
student details or full OMR/answer-processing accuracy.

## 🎯 UI Layout

- **Left Panel (20%, max 300px)** - Image thumbnails and list
- **Right Panel (80%)** - Analysis results and image preview
- **Two-tab Interface**:
  - **Folder Overview** - Statistics and format breakdown
  - **Image Details** - Large preview and properties

## 📄 License

MIT License - see [LICENSE.txt](LICENSE.txt) for details.

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test thoroughly
5. Submit a pull request

---

Bignan Mancha OMR Reader - Built with ❤️ using PyQt5
