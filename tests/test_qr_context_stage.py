import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np
import qrcode

from pipeline.base_stage import PipelineStage
from pipeline.omr_qr import OmrQrData, OmrQrResult, QrStatus
from pipeline.pipeline_stages import PipelineManager
from pipeline.qr_context_stage import QrContextStage


PAYLOAD = {"v": "OMR2", "s": "TEST-STUDENT", "e": "AVIKSHA26", "r": "NAYA2508", "n": "0159"}


class QrContextStageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, "sheet.png")

    def make_sheet(self, payload):
        qr = qrcode.make(payload).convert("RGB")
        qr = cv2.cvtColor(np.asarray(qr), cv2.COLOR_RGB2BGR)
        image = np.full((2400, 1700, 3), 255, dtype=np.uint8)
        height, width = qr.shape[:2]
        image[20:20 + height, -width - 20:-20] = qr
        self.assertTrue(cv2.imwrite(self.path, image))

    def test_reads_real_header_qr_and_preserves_number(self):
        raw = json.dumps(PAYLOAD)
        self.make_sheet(raw)
        result = QrContextStage(None).process(self.path, {})
        self.assertTrue(result["success"])
        self.assertEqual(result["qr_capture_status"], "valid")
        self.assertEqual(result["qr_raw_payload"], raw)
        self.assertEqual(result["qr_version"], "OMR2")
        self.assertEqual(result["qr_student_code"], "TEST-STUDENT")
        self.assertEqual(result["qr_exam_code"], "AVIKSHA26")
        self.assertEqual(result["qr_exam_roll"], "NAYA2508")
        self.assertEqual(result["qr_exam_number"], "0159")
        self.assertEqual(result["qr_full_exam_roll"], "NAYA2508-0159")
        self.assertNotIn("student_code", result)
        self.assertNotIn("roll_number", result)
        self.assertNotIn("qr_studentID", result)
        self.assertNotIn("qr_exam_roll_number", result)

    def test_absent_qr_is_nonfatal_and_clears_capture_fields(self):
        cv2.imwrite(self.path, np.full((100, 100, 3), 255, dtype=np.uint8))
        context = {"qr_exam_roll": "previous", "qr_exam_number": "previous"}
        result = QrContextStage(None).process(self.path, context)
        context.update(result)
        self.assertTrue(result["success"])
        self.assertEqual(result["qr_capture_status"], "not_detected")
        self.assertIsNone(context["qr_exam_roll"])
        self.assertIsNone(context["qr_exam_number"])

    def test_invalid_payload_is_retained_but_not_mapped(self):
        self.make_sheet("not JSON")
        result = QrContextStage(None).process(self.path, {})
        self.assertTrue(result["success"])
        self.assertEqual(result["qr_capture_status"], "invalid_json")
        self.assertEqual(result["qr_raw_payload"], "not JSON")
        self.assertIsNone(result["qr_exam_number"])

    def test_original_image_is_used_when_current_image_has_no_header(self):
        self.make_sheet(json.dumps(PAYLOAD))
        blank = os.path.join(self.temp.name, "cropped.png")
        cv2.imwrite(blank, np.full((100, 100, 3), 255, dtype=np.uint8))
        result = QrContextStage(None).process(blank, {"original_image_path": self.path})
        self.assertEqual(result["qr_capture_status"], "valid")
        self.assertTrue(result["qr_capture_source"].startswith("original:"))

    def test_cached_preflight_avoids_decoding_again(self):
        cached = OmrQrResult(QrStatus.VALID, OmrQrData("S", "E", "R", "0007"), raw_payload="raw")
        with patch("pipeline.qr_context_stage.cv2.imread") as load:
            result = QrContextStage(None).process(self.path, {"qr_result": cached})
        load.assert_not_called()
        self.assertEqual(result["qr_exam_number"], "0007")

    def test_decoder_exception_is_nonfatal(self):
        with patch("pipeline.qr_context_stage.OmrQrReader.read", side_effect=RuntimeError("test")):
            result = QrContextStage(None).process(self.path, {})
        self.assertTrue(result["success"])
        self.assertEqual(result["qr_capture_status"], "detected_unreadable")

    def test_pipeline_merges_metadata_for_the_next_stage(self):
        self.make_sheet(json.dumps(PAYLOAD))

        class InspectContext(PipelineStage):
            def get_stage_name(self):
                return "inspect"

            def get_stage_description(self):
                return "Test context handoff without running lookup or upload"

            def process(self, image_path, context):
                self.processor["seen"] = dict(context)
                return self.create_stage_result(False, error="intentional test stop")

            def handle_pipeline_error(self, image_path, output_folder, result):
                return result

        observed = {}
        with contextlib.redirect_stdout(io.StringIO()):
            manager = PipelineManager(observed)
            self.assertEqual(manager.stages[0].get_stage_name(), "qr_context")
            manager.stages = [QrContextStage(observed), InspectContext(observed)]
            result = manager.process_image(self.path, self.temp.name)
        self.assertEqual(observed["seen"]["qr_exam_number"], "0159")
        self.assertEqual(observed["seen"]["qr_exam_roll"], "NAYA2508")
        self.assertIn("qr_context", observed["seen"]["stage_times"])
        self.assertEqual(result["stages"]["qr_context"]["qr_capture_status"], "valid")


if __name__ == "__main__":
    unittest.main()