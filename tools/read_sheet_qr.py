"""Print QR metadata from an image or every PDF page without running the pipeline."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from pdf2image import pdfinfo_from_path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pdf_utils import convert_pdf_with_poppler, find_poppler_path
from pipeline.qr_context_stage import QrContextStage


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="OMR image or PDF")
    parser.add_argument("--page", type=int, help="Read only this PDF page (1-based; default: all pages)")
    parser.add_argument("--dpi", type=int, default=200, help="PDF render resolution (default: 200)")
    args = parser.parse_args()
    if not args.file.is_file():
        parser.error("Input file does not exist")
    if (args.page is not None and args.page < 1) or args.dpi < 1:
        parser.error("--page and --dpi must be positive")

    try:
        is_pdf = args.file.suffix.lower() == ".pdf"
        page_count = 1
        if is_pdf:
            found, poppler_path = find_poppler_path()
            if not found:
                parser.error("Poppler is required to read PDF files")
            page_count = int(pdfinfo_from_path(str(args.file), poppler_path=poppler_path)["Pages"])
            if args.page is not None and args.page > page_count:
                parser.error(f"Requested page is outside the PDF page range (1-{page_count})")
        elif args.page is not None:
            parser.error("--page applies only to PDF files")

        pages = [args.page] if args.page is not None else range(1, page_count + 1)
        stage = QrContextStage(None)
        valid_count = 0
        processed_count = 0
        with tempfile.TemporaryDirectory(prefix="omr-qr-print-") as folder:
            for page in pages:
                print(f"\n--- Page {page}/{page_count} ---", flush=True)
                image_path = str(args.file)
                try:
                    if is_pdf:
                        images = convert_pdf_with_poppler(
                            image_path, first_page=page, last_page=page,
                            dpi=args.dpi, fmt="png", output_folder=folder, paths_only=True,
                        )
                        if not images:
                            raise RuntimeError("PDF conversion returned no image")
                        image_path = images[0]
                    result = stage.process(image_path, {"original_image_path": image_path})
                    print(json.dumps(
                        {key: value for key, value in result.items() if key.startswith("qr_")},
                        indent=2, ensure_ascii=False,
                    ), flush=True)
                    valid_count += result["qr_capture_status"] == "valid"
                except Exception as error:
                    print(f"QR test failed on page {page}: {error}", file=sys.stderr, flush=True)
                finally:
                    processed_count += 1
                    # Release each rendered page before reading the next one.
                    if is_pdf and image_path != str(args.file):
                        Path(image_path).unlink(missing_ok=True)

        success_percent = 100 * valid_count / processed_count if processed_count else 0.0
        print(f"\nValid QR captures: {valid_count}/{processed_count} ({success_percent:.2f}%)", flush=True)
        return 0 if valid_count == processed_count else 1
    except Exception as error:
        print(f"QR test failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())