"""Run only QR capture on every PDF page, saving a per-page JSON report.

No OCR, student lookup, answer processing, or API upload is performed.
"""

import argparse
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path
from time import perf_counter

from pdf2image import pdfinfo_from_path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pdf_utils import convert_pdf_with_poppler, find_poppler_path
from pipeline.qr_context_stage import QrContextStage


def run_pdf_qr_capture(pdf_path: Path, report_path: Path, dpi: int = 200) -> dict:
    found, poppler_path = find_poppler_path()
    if not found:
        raise RuntimeError("Poppler is required for this PDF test.")
    page_count = int(pdfinfo_from_path(str(pdf_path), poppler_path=poppler_path)["Pages"])
    stage = QrContextStage(None)
    pages = []
    started = perf_counter()
    with tempfile.TemporaryDirectory(prefix="omr-qr-capture-") as folder:
        for page in range(1, page_count + 1):
            page_started = perf_counter()
            image_path = str(Path(folder) / "page.png")
            # Render one page at a time rather than retaining the whole PDF in RAM.
            images = convert_pdf_with_poppler(
                str(pdf_path), dpi=dpi, first_page=page, last_page=page,
                fmt="png", output_folder=folder, paths_only=True,
            )
            rendered = Path(images[0])
            rendered.replace(image_path)
            context = {"original_image_path": image_path}
            result = stage.run_with_timing(image_path, context)
            context.update(result)
            pages.append({
                "page": page,
                "dpi": dpi,
                "elapsed_seconds": round(perf_counter() - page_started, 3),
                **{key: value for key, value in context.items() if key.startswith("qr_")},
            })
            print(f"Page {page}/{page_count}: {result['qr_capture_status']}", flush=True)
            Path(image_path).unlink()

    counts = Counter(page["qr_capture_status"] for page in pages)
    valid = counts["valid"]
    report = {
        "pdf": str(pdf_path),
        "total_pages": page_count,
        "dpi": dpi,
        "valid_pages": valid,
        "success_percent": round(100 * valid / page_count, 2) if page_count else 0.0,
        "status_counts": dict(counts),
        "failed_pages": [page["page"] for page in pages if page["qr_capture_status"] != "valid"],
        "total_seconds": round(perf_counter() - started, 3),
        "pages": pages,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Valid QR captures: {valid}/{page_count} ({report['success_percent']:.2f}%)")
    print(f"Report: {report_path}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--report", type=Path, default=Path("test_output/qr_capture_report.json"))
    args = parser.parse_args()
    if args.dpi <= 0:
        parser.error("--dpi must be positive")
    report = run_pdf_qr_capture(args.pdf, args.report, args.dpi)
    return 0 if report["valid_pages"] == report["total_pages"] else 1


if __name__ == "__main__":
    raise SystemExit(main())