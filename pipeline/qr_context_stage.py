"""Capture sheet QR metadata without changing OCR, lookup, or upload fields."""

import os
from typing import Any, Dict

import cv2

from .base_stage import PipelineStage
from .omr_qr import OmrQrReader, OmrQrResult, QrStatus


class QrContextStage(PipelineStage):
    """Non-fatal stage exposing the printed QR fields for later processing.

    OMR2 keys map as follows: v -> qr_version, s -> qr_student_code,
    e -> qr_exam_code, r -> qr_exam_roll, n -> qr_exam_number.
    In particular, qr_exam_number is the number component (with leading zeros),
    not the legacy qr_exam_roll_number field containing the combined roll.
    PipelineManager merges the returned values into its per-image context.
    """

    def get_stage_name(self) -> str:
        return "qr_context"

    def get_stage_description(self) -> str:
        return "Capture top-right sheet QR metadata in context"

    def process(self, image_path: str, context: Dict[str, Any]) -> Dict[str, Any]:
        qr_result = context.get("qr_result")
        # Reuse the manager's original-image preflight if it already decoded
        # this sheet. Standalone use and failed preflight still read the image.
        if not isinstance(qr_result, OmrQrResult) or not qr_result.is_valid:
            try:
                def images():
                    seen = set()
                    for source, path in (
                        ("original", context.get("original_image_path")),
                        ("current", image_path),
                        ("perspective_corrected", context.get("perspective_corrected_image_path")),
                        ("corrected", context.get("corrected_image_path")),
                    ):
                        if not path:
                            continue
                        normalized = os.path.abspath(path)
                        if normalized in seen:
                            continue
                        seen.add(normalized)
                        image = cv2.imread(path)
                        if image is not None:
                            yield source, image

                qr_result = OmrQrReader().read(images())
            except Exception as error:
                qr_result = OmrQrResult(
                    QrStatus.DETECTED_UNREADABLE,
                    message=f"QR capture failed: {type(error).__name__}",
                )

        data = qr_result.data if qr_result.is_valid else None
        print(f"[{self.__class__.__name__}] QR status: {qr_result.status.value}")
        return self.create_stage_result(
            success=True,
            qr_capture_status=qr_result.status.value,
            qr_capture_source=qr_result.source,
            qr_capture_message=qr_result.message,
            qr_raw_payload=qr_result.raw_payload,
            qr_payload=data.as_dict() if data else None,
            qr_version=data.version if data else None,
            qr_student_code=data.student_code if data else None,
            qr_exam_code=data.exam_code if data else None,
            qr_exam_roll=data.exam_roll if data else None,
            qr_exam_number=data.exam_roll_number if data else None,
            qr_full_exam_roll=data.full_exam_roll_number if data else None,
        )