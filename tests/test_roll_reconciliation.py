import contextlib
import io
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from pipeline.omr_qr import OmrQrData, OmrQrResult, QrStatus
from pipeline.roll_number_extraction_stage import RollNumberExtractionStage


class RollReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.stage = RollNumberExtractionStage(Mock(PYTESSERACT_AVAILABLE=True))
        self.context = {
            'qr_result': OmrQrResult(QrStatus.VALID, OmrQrData('S', 'E', 'NAYA2508', '0159')),
            'qr_exam_roll': 'NAYA2508', 'qr_exam_number': '0159',
            'expected_roll_number_prefix': 'DIFFERENT2608',
        }

    def resolve(self, ocr, choice=None):
        helper = Mock(return_value=choice)
        self.context['_roll_number_reconciliation_helper'] = helper
        result = self.stage._resolve_roll_difference(
            'sheet.png', self.context, ocr, 'OCR text', None, None,
            self.stage._qr_roll_parts(self.context),
        )
        return result, helper

    def test_matching_roll_proceeds_without_dialog_or_prefix_override(self):
        result, helper = self.resolve('naya2508 - 0159')
        helper.assert_not_called()
        self.assertTrue(result['success'])
        self.assertEqual(result['roll_number'], 'NAYA2508-0159')
        self.assertEqual(result['roll_number_source'], 'matched')

    def test_qr_selection_overrides_canonical_roll_and_preserves_ocr(self):
        result, helper = self.resolve('NAYA2508-0199', {'source': 'qr'})
        helper.assert_called_once()
        self.assertEqual(helper.call_args.args[1]['ocr_roll_number'], 'NAYA2508-0199')
        self.assertEqual(result['roll_number'], 'NAYA2508-0159')
        self.assertEqual(result['roll_number_suffix'], '0159')
        self.assertEqual(result['ocr_roll_number'], 'NAYA2508-0199')

    def test_page_selection_is_not_replaced_by_expected_prefix(self):
        result, _ = self.resolve('SURI-II2508-0199', {'source': 'ocr'})
        self.assertTrue(result['success'])
        self.assertEqual(result['roll_number'], 'SURI-II2508-0199')
        self.assertEqual(result['roll_number_prefix'], 'SURI-II2508')
        self.assertEqual(self.context['qr_exam_number'], '0159')

    def test_manual_selection_requires_both_fields_and_preserves_zeros(self):
        result, _ = self.resolve('NAYA2508-0199', {'source': 'manual', 'prefix': 'MANUAL2608', 'number': '0007'})
        self.assertEqual(result['roll_number'], 'MANUAL2608-0007')
        self.assertEqual(result['roll_number_suffix'], '0007')
        for number in ('', '7', '12345', 'abcd', None):
            result, _ = self.resolve(None, {'source': 'manual', 'prefix': 'MANUAL2608', 'number': number})
            self.assertFalse(result['success'])

    def test_cancel_and_missing_helper_stop_sheet(self):
        result, _ = self.resolve('NAYA2508-0199', None)
        self.assertFalse(result['success'])
        del self.context['_roll_number_reconciliation_helper']
        result = self.stage._resolve_roll_difference('sheet.png', self.context, None, '', None, None, ('NAYA2508', '0159'))
        self.assertFalse(result['success'])

    def test_qr_invalid_or_empty_does_not_trigger_reconciliation(self):
        self.context['qr_exam_number'] = ''
        self.assertIsNone(self.stage._qr_roll_parts(self.context))
        self.context['qr_exam_number'] = '0159'
        self.context['qr_result'] = OmrQrResult(QrStatus.INVALID_PAYLOAD)
        self.assertIsNone(self.stage._qr_roll_parts(self.context))

    def test_valid_qr_with_missing_ocr_requires_explicit_choice(self):
        result, helper = self.resolve(None, {'source': 'qr'})
        helper.assert_called_once()
        self.assertTrue(result['success'])
        result, _ = self.resolve(None, {'source': 'ocr'})
        self.assertFalse(result['success'])

    def test_selected_roll_is_used_by_lookup_and_upload(self):
        from pipeline.fetch_student_stage import FetchStudentStage
        from pipeline.api_upload_stage import APIUploadStage
        result, _ = self.resolve('OTHER2508-0199', {'source': 'ocr'})
        self.context.update(result)
        lookup = FetchStudentStage(None)
        upload = APIUploadStage(None)
        response = Mock(status_code=200)
        with contextlib.redirect_stdout(io.StringIO()), \
             patch.object(lookup, '_make_api_call', return_value=(response, 'mock-url', 0)) as fetch, \
             patch.object(lookup, '_handle_success_response', return_value={'success': True}), \
             patch.object(upload, '_upload_to_api', return_value={'success': True}) as send:
            lookup.process('sheet.png', self.context)
            self.context['answer_validation_result'] = {'answers': []}
            upload.process('sheet.png', self.context)
        self.assertEqual(fetch.call_args.args[0], 'OTHER2508-0199')
        self.assertEqual(send.call_args.args[1], 'OTHER2508-0199')

    def test_process_compares_raw_ocr_before_prefix_enforcement(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'sheet.png')
            cv2.imwrite(path, np.full((100, 100, 3), 255, dtype=np.uint8))
            helper = Mock(return_value={'source': 'ocr'})
            self.context['_roll_number_reconciliation_helper'] = helper
            with patch.object(self.stage, '_extract_roll_number_with_markers', return_value=('OTHER2508-0159', 'OTHER2508-0159', None)), \
                 patch.object(self.stage, '_validate_and_enforce_prefix') as enforce, \
                 contextlib.redirect_stdout(io.StringIO()):
                result = self.stage.process(path, self.context)
            enforce.assert_not_called()
            self.assertEqual(result['roll_number'], 'OTHER2508-0159')
            self.assertTrue(os.path.isfile(result['visualization_image_path']))
            self.context.update(result)
            self.assertEqual(self.context['roll_number_prefix'], 'OTHER2508')
            self.assertEqual(self.context['roll_number_suffix'], '0159')


class RollReconciliationDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def make_dialog(self, ocr='NAYA2508-0199'):
        from ui.roll_reconciliation_dialog import RollReconciliationDialog
        return RollReconciliationDialog('', {
            'qr_prefix': 'NAYA2508', 'qr_number': '0159',
            'qr_roll_number': 'NAYA2508-0159', 'ocr_roll_number': ocr,
        })

    def test_checkboxes_are_exclusive_but_both_can_be_unchecked(self):
        dialog = self.make_dialog()
        self.assertTrue(dialog.prefix_input.isEnabled())
        dialog.qr_checkbox.setChecked(True)
        self.assertFalse(dialog.prefix_input.isEnabled())
        dialog.ocr_checkbox.setChecked(True)
        self.assertFalse(dialog.qr_checkbox.isChecked())
        dialog.ocr_checkbox.setChecked(False)
        self.assertTrue(dialog.prefix_input.isEnabled())
        dialog.close()

    def test_neither_checked_requires_valid_manual_entry(self):
        dialog = self.make_dialog()
        with patch('ui.roll_reconciliation_dialog.QMessageBox.warning') as warning:
            dialog._accept()
        warning.assert_called_once()
        self.assertIsNone(dialog.selection)
        dialog.prefix_input.setText('SURI-II2508')
        dialog.number_input.setText('0007')
        dialog._accept()
        self.assertEqual(dialog.selection, {'source': 'manual', 'prefix': 'SURI-II2508', 'number': '0007'})

    def test_qr_and_page_choices(self):
        for source in ('qr', 'ocr'):
            dialog = self.make_dialog()
            getattr(dialog, source + '_checkbox').setChecked(True)
            dialog._accept()
            self.assertEqual(dialog.selection, {'source': source})
        dialog = self.make_dialog(None)
        self.assertFalse(dialog.ocr_checkbox.isEnabled())
        dialog.close()


if __name__ == '__main__':
    unittest.main()